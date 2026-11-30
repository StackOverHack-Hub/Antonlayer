"""Build the full hosted interface and its small local-compute gateway."""

import hashlib
import json
import secrets
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".antonlayer" / "cloud"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    packages = OUT / "packages"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(packages),
            "--python-version",
            "3.12",
            "--python-platform",
            "x86_64-manylinux_2_28",
            "--only-binary",
            ":all:",
            "--require-hashes",
            "-r",
            str(ROOT / "deploy/serverless/requirements.txt"),
        ],
        check=True,
    )
    subprocess.run(["npm", "--prefix", str(ROOT / "frontend"), "run", "build"], check=True)
    with zipfile.ZipFile(OUT / "lambda.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in packages.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(packages))
        for name in ("__init__.py", "hosting.py", "cloud.py", "bridge_protocol.py"):
            path = ROOT / "backend" / name
            if path.exists():
                archive.write(path, f"backend/{name}")
    with zipfile.ZipFile(OUT / "site.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in (ROOT / "frontend/dist").rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT / "frontend/dist"))
    private = OUT / "deploy-private.json"
    if not private.exists():
        password = secrets.token_urlsafe(24)
        salt = secrets.token_hex(16)
        access = {
            "username": "researcher",
            "salt": salt,
            "password_hash": hashlib.pbkdf2_hmac(
                "sha256", password.encode(), bytes.fromhex(salt), 600000
            ).hex(),
            "cookie_key": secrets.token_hex(32),
            "origin_token": secrets.token_urlsafe(48),
            "public_origin": "https://pending.invalid",
        }
        private.write_text(
            json.dumps({"access": access, "worker_key": secrets.token_urlsafe(48)}, indent=2)
        )
        private.chmod(0o600)
        login = OUT / "login.json"
        login.write_text(json.dumps({"username": "researcher", "password": password}, indent=2))
        login.chmod(0o600)
    with zipfile.ZipFile(OUT / "aws-upload.zip", "w", compression=zipfile.ZIP_STORED) as archive:
        for name in ("lambda.zip", "site.zip", "deploy-private.json"):
            archive.write(OUT / name, name)
        archive.write(ROOT / "deploy/serverless/deploy.py", "deploy.py")
        archive.write(ROOT / "deploy/serverless/update.py", "update.py")
    (OUT / "aws-upload.zip").chmod(0o600)
    print(f"Upload bundle: {OUT / 'aws-upload.zip'}")
    print("The bundle contains private pairing configuration. Do not publish it.")


if __name__ == "__main__":
    main()
