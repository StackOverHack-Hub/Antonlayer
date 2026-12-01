# Hybrid deployment verification

Verified on 30 November 2026 against [the hosted workspace](https://d1atd4q4cbwpmf.cloudfront.net).

The hosted interface uses the full local application. The active model is `trained-bfcce08848c524b3` from v13. Hosting did not change the model or payment policy. The v17 candidate remains unpromoted.

| Check | Observed result |
| --- | --- |
| Private access | Browser sign-in succeeded. API requests require authentication. |
| API documentation | The hosted Swagger interface loaded the full API and created a local demo session with HTTP 201 through its Execute control. |
| Logout | Sign-out returned the browser to the private sign-in page. Signing in again restored access. |
| Local compute | The gateway reported `local_connector`, online, and full functionality. |
| Model discovery | The hosted API returned the three installed local Ollama models. |
| Research inventory | All 232 collections, 19 frozen releases, and 19 evaluated runs were visible. |
| Demo fixtures | Human, legitimate-agent, and malicious-agent requests completed through the hosted API. |
| Payment workflow | A browser payment was scored, confirmed, and completed. Its receipt and fictional balance were stored in the local bank. |
| Local research job | Hosted submission started local benchmark job `job-a6d43e33e8534046949779351d9f516a`. Local PID 47893 completed it successfully. |
| Export | The complete v17 ZIP streamed from the workstation: 1,528,266 bytes and 15 files. ZIP integrity passed. |
| Disconnect | The interface showed offline status. The local application stayed available. |
| Reconnect | A new tunnel registered automatically. The interface recovered with the same session and the draft amount of INR 3,141.59. |
| Automated checks | The full suite passed: 168 tests. Ruff checks and the frontend production build passed. |

The 100-call benchmark measured local handler latency. Its median was 0.803 ms and its 95th percentile was 19.282 ms. These figures exclude network transport. They do not measure hosted browser latency or model accuracy. The benchmark includes ten requests with the maximum 2,000-event history.

Connector tests also streamed a 7.7 MB payload without truncation. This is separate from the smaller live v17 export.

The workstation must remain awake and connected. The login service starts the connector and local application when needed. Tunnel availability, local workload, and network speed can affect response times. A cold inventory scan can take longer while it reads the full research archive. Polling waits for the previous inventory request to finish.

AWS is on an active Free account. The deployment creates no always-on cloud server and makes no account-plan upgrade. Account credits, the Free account term, and service allowances still limit the free hosting period.

## Public demo activation

Verified on 1 December 2026. The hosted entry now uses **Enter demo** without username or password fields. **Exit demo** clears the browser session. Public access was enabled after the owner's explicit confirmation. The signed worker connector and payment authority checks remain in use.

| Check | Observed result |
| --- | --- |
| Demo entry and exit | Browser and API checks passed. A fresh visitor must enter the demo. Exit restores HTTP 401 for API requests. |
| Full application | The live interface showed collection runners, datasets, experiments, and jobs. No capability was removed. |
| Local compute | The public route was healthy. The active model remained v13, `trained-bfcce08848c524b3`. Three local Ollama models were available. |
| Payment scenarios | Human and legitimate-agent fixtures required step-up. The malicious-agent fixture was blocked. These are integration checks, not actor-accuracy results. |
| Research job | Hosted job `job-a0ed5a8470a84922ae50596f999d029f` completed on local PID 60980. Its name is `public-demo-connectivity-1796109200`. |
| Full archive | 232 collections, 19 frozen releases, 19 evaluated runs, and 18 model bundles remained available. |
| Export | The complete v17 export streamed from the workstation: 1,528,266 bytes and 15 files. ZIP integrity passed. |
| Automated checks | All 188 tests passed. Ruff checks and the frontend production build passed. |

The live check found an expired temporary tunnel address whose process was still running. The connector now probes its signed public route before it reports ready. Three failed probes renew the tunnel address. The local app and research jobs continue during renewal.

The first benchmark job from the login service failed because its PATH did not include the macOS `sysctl` command. The service configuration now includes the standard system paths. The benchmark uses the absolute system command path and retains measured results if optional CPU metadata is unavailable. The later hosted benchmark completed successfully. Failed job records remain in the local job history.

This release changes demo access and connection reliability. It does not retrain the models, change payment policy, or establish genuine human validation.
