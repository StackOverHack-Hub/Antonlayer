# Hosted interface with local compute

The AWS interface uses the full local application. It does not use a reduced dataset or a separate demo bank. Collection, local LLM inference, model training, evaluation, model activation, session storage, and exports stay on the workstation.

The deployed workspace is [Antonlayer](https://d1atd4q4cbwpmf.cloudfront.net). Access mode is selected at deployment. Private sign-in details are in `.antonlayer/cloud/login.json` on the paired workstation. The macOS login service is installed on that machine.

```mermaid
flowchart LR
  Browser[Hosted interface] --> CDN[AWS CloudFront]
  CDN --> Site[Private S3 site]
  CDN --> Gate[Authenticated Lambda gateway]
  Gate --> Tunnel[Encrypted outbound tunnel]
  Tunnel --> Connector[Signed local connector]
  Connector --> App[Full local application]
  App --> Local[Ollama, datasets, models and jobs]
```

The gateway stores only the worker address and connection status in DynamoDB. It has no permission to read the workstation filesystem. Each forwarded request has a signature, expiry, and nonce. The connector accepts only application API paths on its configured loopback target. It rejects replayed requests and arbitrary target URLs.

Read tickets stream traces, plots, and complete exports from the workstation. They avoid the buffered Lambda response limit. The original application body limits and frozen dataset contracts still apply. Participant task links use the hosted origin.

## Connect the workstation

1. Keep Python, uv, Node.js, and Ollama installed as described in the main README.
2. Install the official tunnel client with `brew install cloudflared`.
3. Save the private pairing configuration in `.antonlayer/connector/config.json`.
4. Run the connector:

```sh
uv run --locked python -m scripts.local_connector
```

The connector starts the local application on port 8008 if needed. It uses the existing v17 bank directory and the active v13 model. It listens on loopback port 8010. It does not open a router port. A new tunnel address is registered automatically after reconnection. Each heartbeat checks the signed public tunnel route. A local process alone does not count as a working connection. Three failed public probes renew the tunnel address while the local app and research jobs keep running.

On macOS, install the login service with:

```sh
uv run --locked python -m scripts.local_connector --install-service
```

The service keeps the machine awake while the connector runs. Its logs are in `.antonlayer/connector/`. Stop the service with:

```sh
launchctl bootout gui/$(id -u)/org.antonlayer.connector
```

Stopping the connector closes remote access. It does not stop the local application or its running research jobs.

The hosted **Local compute** control shows the worker status. Keep the workstation connected and awake during use. When it is offline, the interface reports this state. It does not send the work to a cloud training service.

## Deploy on AWS

Build the package from the repository root:

```sh
uv run python deploy/serverless/build.py
```

Run the generated package in the signed-in AWS CloudShell. First review the plan. Then apply it to the account shown in the console:

```sh
python deploy.py --expected-account ACCOUNT_ID
python deploy.py --expected-account ACCOUNT_ID --apply
```

For later code and site updates, rebuild and upload the new bundle. Extract it beside the existing `deployment.json` file. Run:

```sh
python update.py --expected-account ACCOUNT_ID --apply
```

This retains the infrastructure and pairing configuration. It updates the gateway and site assets. Browser requests and worker registration include the body hash required by the protected AWS function URL.

### Demo entry

Enable the public demo entry with the same update package:

```sh
python update.py --expected-account ACCOUNT_ID --demo-login --apply
```

Visitors select **Enter demo** without an account or password. The shared demo keeps the full application, including local research jobs, datasets, models, and exports. Anyone with the workspace link can enter. Use fictional data. The local connector still requires its private worker key and signed requests.

**Exit demo** clears the browser session. Cookies are signed, expire after 12 hours, and are restricted to the current access mode. Switching back to private access invalidates demo cookies:

```sh
python update.py --expected-account ACCOUNT_ID --private-login --apply
```

Updates without either access flag retain the current mode. Private access is the default for new configurations.

The deployment uses S3, CloudFront, a small Lambda gateway, and a provisioned DynamoDB registry. It creates no always-on server. The script requires an active AWS Free account and checks the shared DynamoDB free capacity before it creates the table. It does not upgrade the account plan. Free allowances and account credits are time and usage limited; this is not a guarantee of perpetual free hosting.

Keep deployment keys, pairing files, and sign-in details in the ignored `.antonlayer/` directory. Never commit them. The Lambda role can access only its worker registry and its own log streams. CloudFront can read only the public site prefix in the private S3 bucket. The function URL requires AWS IAM authentication and grants invocation only to its CloudFront distribution.

Cloudflare Quick Tunnels use temporary addresses and support at most 200 simultaneous requests. The connector handles address changes. The application uses polling for job logs and does not require Server-Sent Events. Quick Tunnels have no availability guarantee. See the [Cloudflare limits](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) and [AWS Free Tier terms](https://aws.amazon.com/free/).

## Verify a release

```sh
uv run pytest -q
uv run ruff check backend dataset generators training evaluation tests scripts deploy
npm --prefix frontend run build
```

The connector tests cover authenticated dispatch, local bank execution, local job submission, hosted participant links, offline status, replay rejection, unsafe targets, expired tickets, and exports larger than Lambda's buffered response limit. Also check the hosted interface against the running workstation after deployment.
