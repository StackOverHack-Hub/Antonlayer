"""Update application code and assets without changing the hosted infrastructure."""

import argparse
import json
import mimetypes
import time
import zipfile
from pathlib import Path

import boto3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-account", required=True)
    parser.add_argument("--apply", action="store_true")
    access_options = parser.add_mutually_exclusive_group()
    access_options.add_argument("--demo-login", action="store_true")
    access_options.add_argument("--private-login", action="store_true")
    options = parser.parse_args()
    session = boto3.Session(region_name="ap-southeast-2")
    if session.client("sts").get_caller_identity()["Account"] != options.expected_account:
        raise SystemExit("Unexpected AWS account")
    plan = session.client("freetier", region_name="us-east-1").get_account_plan_state()
    if plan["accountPlanType"] != "FREE" or plan["accountPlanStatus"] != "ACTIVE":
        raise SystemExit("An active Free account is required")
    deployment = json.loads(Path("deployment.json").read_text())
    private = json.loads(Path("deploy-private.json").read_text())
    functions = session.client("lambda")
    current = functions.get_function_configuration(FunctionName=deployment["function"])
    if current["Environment"]["Variables"]["ANTONLAYER_WORKER_KEY"] != private["worker_key"]:
        raise SystemExit("Pairing configuration does not match")
    print("Update gateway code and site assets; retain pairing and infrastructure", flush=True)
    mode_change = True if options.demo_login else False if options.private_login else None
    if mode_change is not None:
        print(
            "Enable public one-click demo entry with full application access"
            if mode_change
            else "Require private workspace credentials",
            flush=True,
        )
    if not options.apply:
        return
    s3 = session.client("s3")
    bucket = deployment["site_bucket"]
    s3.upload_file("lambda.zip", bucket, "private/lambda.zip")
    functions.get_waiter("function_updated_v2").wait(FunctionName=deployment["function"])
    functions.update_function_code(
        FunctionName=deployment["function"], S3Bucket=bucket, S3Key="private/lambda.zip"
    )
    functions.get_waiter("function_updated_v2").wait(FunctionName=deployment["function"])
    if mode_change is not None:
        variables = dict(current["Environment"]["Variables"])
        access = json.loads(variables["ANTONLAYER_HOSTED_ACCESS"])
        access["demo_login"] = mode_change
        variables["ANTONLAYER_HOSTED_ACCESS"] = json.dumps(access)
        functions.update_function_configuration(
            FunctionName=deployment["function"], Environment={"Variables": variables}
        )
        functions.get_waiter("function_updated_v2").wait(FunctionName=deployment["function"])
        private["access"]["demo_login"] = mode_change
        private_path = Path("deploy-private.json")
        private_path.write_text(json.dumps(private, indent=2))
        private_path.chmod(0o600)
    with zipfile.ZipFile("site.zip") as archive:
        for item in sorted(archive.infolist(), key=lambda item: item.filename == "index.html"):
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
    session.client("cloudfront").create_invalidation(
        DistributionId=deployment["distribution_id"],
        InvalidationBatch={
            "Paths": {"Quantity": 2, "Items": ["/", "/index.html"]},
            "CallerReference": str(time.time_ns()),
        },
    )
    print("Gateway and site updated", flush=True)


if __name__ == "__main__":
    main()
