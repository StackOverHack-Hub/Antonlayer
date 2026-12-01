"""Keep the full local application connected to its hosted interface."""

import argparse
import hashlib
import json
import logging
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import uvicorn

from backend.bridge_protocol import PROTOCOL, encode_request, tunnel_origin
from backend.connector import create_connector

ROOT = Path(__file__).resolve().parent.parent
LOG = logging.getLogger("antonlayer.connector")
SERVICE = "org.antonlayer.connector"


def app_ready(config):
    try:
        with urlopen(f"{config['target_url'].rstrip('/')}/v1/health", timeout=3) as result:
            return json.load(result).get("mock_bank") is True
    except OSError:
        return False


def tunnel_ready(config, origin):
    """Check the public tunnel, not just the local server or process state."""
    value = {
        "protocol": PROTOCOL,
        "issued_at": int(time.time()),
        "nonce": uuid.uuid4().hex,
        "method": "GET",
        "path": "/v1/health",
        "query": "",
        "body": "",
        "content_type": "application/json",
    }
    token, signature = encode_request(value, config["worker_key"])
    try:
        url = f"{tunnel_origin(origin)}/download?{urlencode({'token': token, 'signature': signature})}"
        with urlopen(url, timeout=8) as response:
            health = json.load(response)
            return isinstance(health, dict) and health.get("mock_bank") is True
    except (OSError, ValueError):
        return False


def register(config, origin, *, ready=None):
    payload = json.dumps(
        {
            "origin": origin,
            "label": config.get("label", "Local research workstation"),
            "ready": app_ready(config) if ready is None else ready,
        }
    ).encode()
    request = Request(
        f"{config['cloud_origin']}/bridge/register",
        payload,
        headers={
            "Content-Type": "application/json",
            "X-Antonlayer-Worker-Key": config["worker_key"],
            "X-Amz-Content-Sha256": hashlib.sha256(payload).hexdigest(),
        },
    )
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def install_service(config_path):
    if sys.platform != "darwin":
        raise SystemExit("Use your system's service manager to run this command at login.")
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("uv is required")
    logs = ROOT / ".antonlayer" / "connector"
    logs.mkdir(parents=True, exist_ok=True)
    destination = Path.home() / "Library" / "LaunchAgents" / f"{SERVICE}.plist"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(
        plistlib.dumps(
            {
                "Label": SERVICE,
                "ProgramArguments": [
                    uv,
                    "run",
                    "--locked",
                    "python",
                    "-m",
                    "scripts.local_connector",
                    "--config",
                    str(config_path.resolve()),
                ],
                "WorkingDirectory": str(ROOT),
                "RunAtLoad": True,
                "KeepAlive": True,
                "ThrottleInterval": 15,
                "StandardOutPath": str(logs / "service.log"),
                "StandardErrorPath": str(logs / "service.log"),
                "EnvironmentVariables": {
                    "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
                },
            }
        )
    )
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{SERVICE}"], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", domain, str(destination)], check=True)
    LOG.info("Installed connector service at %s", destination)


def run(config):
    create_connector(config)  # Validate before starting any process or tunnel.
    cloudflared = shutil.which("cloudflared")
    if not cloudflared:
        raise SystemExit("Install the official connector: brew install cloudflared")
    port = int(config.get("connector_port", 8010))
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid connector port")
    stop, children = threading.Event(), []

    def shutdown(*_):
        stop.set()
        for process in children:
            if process.poll() is None:
                process.terminate()
        server.should_exit = True

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    server = uvicorn.Server(
        uvicorn.Config(
            create_connector(config),
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
    )
    api_thread = threading.Thread(target=server.run, daemon=True)
    api_thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not api_thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError("The connector could not bind its loopback port")
        time.sleep(0.05)
    if sys.platform == "darwin" and shutil.which("caffeinate"):
        children.append(subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())]))
    log_dir = ROOT / ".antonlayer" / "connector"
    log_dir.mkdir(parents=True, exist_ok=True)
    local_process = None

    def ensure_app():
        nonlocal local_process
        if app_ready(config) or not config.get("start_app", True):
            return
        if local_process is not None and local_process.poll() is None:
            return
        target = urlsplit(config["target_url"])
        env = {
            **os.environ,
            "ANTONLAYER_DATA_DIR": str(ROOT / ".antonlayer/diversity-v17-bank"),
            "ANTONLAYER_MODEL_BUNDLE": str(
                ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
            ),
        }
        env.pop("ANTONLAYER_HOSTED_CONFIG", None)
        with (log_dir / "local-api.log").open("ab") as output:
            local_process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.main:create_app",
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(target.port or 8008),
                ],
                cwd=ROOT,
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        (log_dir / "local-api.pid").write_text(str(local_process.pid))
        LOG.info("Started the full local application")

    try:
        ensure_app()
        while not stop.is_set():
            process = subprocess.Popen(
                [cloudflared, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children.append(process)
            url_found = threading.Event()
            tunnel = {"origin": None}

            def read_tunnel(current=process, address=tunnel, ready=url_found):
                for line in current.stderr:
                    found = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                    if found:
                        address["origin"] = found.group()
                        ready.set()

            threading.Thread(target=read_tunnel, daemon=True).start()
            deadline = time.monotonic() + 90
            while not stop.is_set() and process.poll() is None and not url_found.wait(1):
                if time.monotonic() > deadline:
                    process.terminate()
                    break
            if tunnel["origin"]:
                LOG.info("Encrypted tunnel established; registering local compute")
                failed_probes = 0
                while not stop.is_set() and process.poll() is None:
                    ensure_app()
                    local_ready = app_ready(config)
                    reachable = local_ready and tunnel_ready(config, tunnel["origin"])
                    failed_probes = failed_probes + 1 if local_ready and not reachable else 0
                    try:
                        register(config, tunnel["origin"], ready=reachable)
                        LOG.info(
                            "Local compute registered (%s)",
                            "ready" if reachable else "unavailable",
                        )
                    except OSError as error:
                        LOG.warning("Cloud registration unavailable: %s", type(error).__name__)
                    if failed_probes >= 3:
                        LOG.warning("Public tunnel is unreachable; renewing its address")
                        process.terminate()
                        break
                    for _ in range(30):
                        if stop.wait(1) or process.poll() is not None:
                            break
            if not stop.is_set():
                LOG.warning("Tunnel reconnecting in five seconds")
                stop.wait(5)
    finally:
        shutdown()
        api_thread.join(timeout=5)
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / ".antonlayer/connector/config.json")
    parser.add_argument("--install-service", action="store_true")
    options = parser.parse_args()
    config = json.loads(options.config.read_text())
    create_connector(config)
    if options.install_service:
        install_service(options.config)
    else:
        run(config)


if __name__ == "__main__":
    main()
