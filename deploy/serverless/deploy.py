"""Deploy inside the signed-in AWS CloudShell. No local AWS credentials are needed."""

import argparse
import json
import mimetypes
import time
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import boto3
from botocore.exceptions import ClientError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-account", required=True)
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    account = session.client("sts").get_caller_identity()["Account"]
    if account != args.expected_account:
        raise SystemExit("AWS account does not match the reviewed account")
    plan = session.client("freetier", region_name="us-east-1").get_account_plan_state()
    if plan["accountPlanType"] != "FREE" or plan["accountPlanStatus"] != "ACTIVE":
        raise SystemExit(
            "This deployment requires an active Free account. No plan upgrade is permitted."
        )
    name = "antonlayer-hybrid"
    bucket, table_name = f"antonlayer-web-{account}-{args.region}", f"{name}-worker"
    print(
        json.dumps(
            {
                "account": account,
                "region": args.region,
                "account_plan": "FREE",
                "resources": [
                    "S3 static site",
                    "CloudFront HTTPS",
                    "Lambda access gateway",
                    "DynamoDB worker registry (8 read / 2 write units)",
                ],
                "execution": "All bank, model, dataset and research operations run on the local machine",
                "always_on_servers": 0,
                "paid_plan_upgrades": False,
            }
        ),
        flush=True,
    )
    if not args.apply:
        return
    s3, iam, functions = session.client("s3"), session.client("iam"), session.client("lambda")
    dynamo, front = session.client("dynamodb"), session.client("cloudfront")
    private = json.loads(Path("deploy-private.json").read_text())
    access, worker_key = private["access"], private["worker_key"]
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"404", "NoSuchBucket"}:
            raise
        s3.create_bucket(
            Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": args.region}
        )
    s3.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3.put_bucket_encryption(
        Bucket=bucket,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )
    print("Private site bucket ready", flush=True)
    try:
        dynamo.describe_table(TableName=table_name)
    except dynamo.exceptions.ResourceNotFoundException:
        read = write = 0
        for page in dynamo.get_paginator("list_tables").paginate():
            for existing in page["TableNames"]:
                units = dynamo.describe_table(TableName=existing)["Table"].get(
                    "ProvisionedThroughput", {}
                )
                read += units.get("ReadCapacityUnits", 0)
                write += units.get("WriteCapacityUnits", 0)
        if read + 8 > 25 or write + 2 > 25:
            raise SystemExit("The registry would exceed shared free provisioned capacity") from None
        dynamo.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            ProvisionedThroughput={"ReadCapacityUnits": 8, "WriteCapacityUnits": 2},
            Tags=[{"Key": "Project", "Value": "Antonlayer"}],
        )
        dynamo.get_waiter("table_exists").wait(TableName=table_name)
    role_name = f"{name}-gateway"
    try:
        role = iam.get_role(RoleName=role_name)["Role"]
    except iam.exceptions.NoSuchEntityException:
        role = iam.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(
                {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"Service": "lambda.amazonaws.com"},
                            "Action": "sts:AssumeRole",
                        }
                    ],
                }
            ),
        )["Role"]
    iam.put_role_policy(
        RoleName=role_name,
        PolicyName="WorkerRegistryAndLogs",
        PolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": ["dynamodb:GetItem", "dynamodb:PutItem"],
                        "Resource": f"arn:aws:dynamodb:{args.region}:{account}:table/{table_name}",
                        "Condition": {
                            "ForAllValues:StringEquals": {"dynamodb:LeadingKeys": ["primary"]}
                        },
                    },
                    {
                        "Effect": "Allow",
                        "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
                        "Resource": f"arn:aws:logs:{args.region}:{account}:log-group:/aws/lambda/{name}:*",
                    },
                ],
            }
        ),
    )
    logs = session.client("logs")
    try:
        logs.create_log_group(logGroupName=f"/aws/lambda/{name}")
    except logs.exceptions.ResourceAlreadyExistsException:
        pass
    logs.put_retention_policy(logGroupName=f"/aws/lambda/{name}", retentionInDays=3)
    s3.upload_file("lambda.zip", bucket, "private/lambda.zip")
    env = {
        "ANTONLAYER_HOSTED_ACCESS": json.dumps(access),
        "ANTONLAYER_WORKER_KEY": worker_key,
        "ANTONLAYER_WORKER_TABLE": table_name,
    }
    try:
        current = functions.get_function(FunctionName=name)
        saved = current["Configuration"].get("Environment", {}).get("Variables", {})
        if saved.get("ANTONLAYER_WORKER_KEY") != worker_key:
            raise SystemExit(
                "Existing pairing differs. Restore the original private deployment configuration."
            )
        functions.update_function_code(
            FunctionName=name, S3Bucket=bucket, S3Key="private/lambda.zip"
        )
        functions.get_waiter("function_updated_v2").wait(FunctionName=name)
        functions.update_function_configuration(
            FunctionName=name,
            Role=role["Arn"],
            Runtime="python3.12",
            Handler="backend.cloud.handler",
            Timeout=25,
            MemorySize=256,
        )
    except functions.exceptions.ResourceNotFoundException:
        for attempt in range(20):
            try:
                functions.create_function(
                    FunctionName=name,
                    Runtime="python3.12",
                    Role=role["Arn"],
                    Handler="backend.cloud.handler",
                    Code={"S3Bucket": bucket, "S3Key": "private/lambda.zip"},
                    Timeout=25,
                    MemorySize=256,
                    Environment={"Variables": env},
                    Architectures=["x86_64"],
                    Tags={"Project": "Antonlayer"},
                )
                break
            except functions.exceptions.InvalidParameterValueException:
                if attempt == 19:
                    raise
                time.sleep(3)
    functions.get_waiter("function_active_v2").wait(FunctionName=name)
    functions.get_waiter("function_updated_v2").wait(FunctionName=name)
    available = functions.get_account_settings()["AccountLimit"]["UnreservedConcurrentExecutions"]
    reserved = min(5, max(0, available - 10))
    if reserved:
        functions.put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=reserved)
    else:
        print("Using the account's existing shared Lambda concurrency limit", flush=True)
    try:
        endpoint = functions.get_function_url_config(FunctionName=name)["FunctionUrl"]
    except functions.exceptions.ResourceNotFoundException:
        endpoint = functions.create_function_url_config(FunctionName=name, AuthType="AWS_IAM")[
            "FunctionUrl"
        ]

    def oac(label, kind):
        for item in (
            front.list_origin_access_controls().get("OriginAccessControlList", {}).get("Items", [])
        ):
            if item["Name"] == label:
                return item["Id"]
        return front.create_origin_access_control(
            OriginAccessControlConfig={
                "Name": label,
                "Description": "Antonlayer private origin",
                "SigningProtocol": "sigv4",
                "SigningBehavior": "always",
                "OriginAccessControlOriginType": kind,
            }
        )["OriginAccessControl"]["Id"]

    policies = front.list_origin_request_policies(Type="managed")["OriginRequestPolicyList"][
        "Items"
    ]
    viewer_policy = next(
        p["OriginRequestPolicy"]["Id"]
        for p in policies
        if p["OriginRequestPolicy"]["OriginRequestPolicyConfig"]["Name"]
        == "Managed-AllViewerExceptHostHeader"
    )
    policies = front.list_cache_policies(Type="managed")["CachePolicyList"]["Items"]
    no_cache = next(
        p["CachePolicy"]["Id"]
        for p in policies
        if p["CachePolicy"]["CachePolicyConfig"]["Name"] == "Managed-CachingDisabled"
    )
    origins = [
        {
            "Id": "site",
            "DomainName": f"{bucket}.s3.{args.region}.amazonaws.com",
            "OriginPath": "/site",
            "OriginAccessControlId": oac(f"{name}-site", "s3"),
            "S3OriginConfig": {"OriginAccessIdentity": ""},
        },
        {
            "Id": "gateway",
            "DomainName": urlsplit(endpoint).netloc,
            "OriginAccessControlId": oac(f"{name}-api", "lambda"),
            "CustomHeaders": {
                "Quantity": 1,
                "Items": [
                    {"HeaderName": "X-Antonlayer-Origin", "HeaderValue": access["origin_token"]}
                ],
            },
            "CustomOriginConfig": {
                "HTTPPort": 80,
                "HTTPSPort": 443,
                "OriginProtocolPolicy": "https-only",
                "OriginSslProtocols": {"Quantity": 1, "Items": ["TLSv1.2"]},
            },
        },
    ]
    behavior = {
        "TargetOriginId": "gateway",
        "ViewerProtocolPolicy": "https-only",
        "Compress": True,
        "CachePolicyId": no_cache,
        "OriginRequestPolicyId": viewer_policy,
        "AllowedMethods": {
            "Quantity": 7,
            "Items": ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"],
            "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]},
        },
    }
    config = {
        "CallerReference": name,
        "Comment": name,
        "Enabled": True,
        "DefaultRootObject": "index.html",
        "Origins": {"Quantity": 2, "Items": origins},
        "ViewerCertificate": {"CloudFrontDefaultCertificate": True},
        "DefaultCacheBehavior": {
            "TargetOriginId": "site",
            "ViewerProtocolPolicy": "redirect-to-https",
            "Compress": True,
            "MinTTL": 0,
            "DefaultTTL": 300,
            "MaxTTL": 3600,
            "ForwardedValues": {"QueryString": False, "Cookies": {"Forward": "none"}},
        },
        "CacheBehaviors": {
            "Quantity": 9,
            "Items": [
                dict(behavior, PathPattern=p)
                for p in [
                    "/v1/*",
                    "/bridge/*",
                    "/login",
                    "/logout",
                    "/healthz",
                    "/docs",
                    "/redoc",
                    "/openapi.json",
                    "/docs/*",
                ]
            ],
        },
        "PriceClass": "PriceClass_All",
        "HttpVersion": "http2and3",
        "IsIPV6Enabled": True,
    }
    existing = [
        d
        for page in front.get_paginator("list_distributions").paginate()
        for d in page.get("DistributionList", {}).get("Items", [])
        if d.get("Comment") == name
    ]
    if existing:
        distribution = existing[0]
        etag = front.get_distribution_config(Id=distribution["Id"])["ETag"]
        front.update_distribution(Id=distribution["Id"], IfMatch=etag, DistributionConfig=config)
    else:
        distribution = front.create_distribution(DistributionConfig=config)["Distribution"]
    domain, arn = distribution["DomainName"], distribution["ARN"]
    access["public_origin"] = f"https://{domain}"
    env["ANTONLAYER_HOSTED_ACCESS"] = json.dumps(access)
    functions.get_waiter("function_updated_v2").wait(FunctionName=name)
    functions.update_function_configuration(FunctionName=name, Environment={"Variables": env})
    for statement, action, extras in [
        ("CloudFrontUrl", "lambda:InvokeFunctionUrl", {"FunctionUrlAuthType": "AWS_IAM"}),
        ("CloudFrontInvoke", "lambda:InvokeFunction", {"InvokedViaFunctionUrl": True}),
    ]:
        try:
            functions.add_permission(
                FunctionName=name,
                StatementId=statement,
                Action=action,
                Principal="cloudfront.amazonaws.com",
                SourceArn=arn,
                **extras,
            )
        except functions.exceptions.ResourceConflictException:
            pass
    s3.put_bucket_policy(
        Bucket=bucket,
        Policy=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"Service": "cloudfront.amazonaws.com"},
                        "Action": "s3:GetObject",
                        "Resource": f"arn:aws:s3:::{bucket}/site/*",
                        "Condition": {"StringEquals": {"AWS:SourceArn": arn}},
                    }
                ],
            }
        ),
    )
    with zipfile.ZipFile("site.zip") as archive:
        for item in archive.infolist():
            if not item.is_dir():
                s3.put_object(
                    Bucket=bucket,
                    Key=f"site/{item.filename}",
                    Body=archive.read(item),
                    ContentType=mimetypes.guess_type(item.filename)[0]
                    or "application/octet-stream",
                    CacheControl="no-cache"
                    if item.filename == "index.html"
                    else "public,max-age=31536000,immutable",
                )
    output = {
        "url": f"https://{domain}",
        "distribution_id": distribution["Id"],
        "function": name,
        "worker_table": table_name,
        "site_bucket": bucket,
        "account_plan": "FREE",
        "full_functionality": True,
        "compute": "local",
    }
    Path("deployment.json").write_text(json.dumps(output, indent=2))
    print(json.dumps(output, indent=2), flush=True)
    print("Waiting for HTTPS deployment", flush=True)
    front.get_waiter("distribution_deployed").wait(Id=distribution["Id"])
    print("HTTPS deployment ready", flush=True)


if __name__ == "__main__":
    main()
