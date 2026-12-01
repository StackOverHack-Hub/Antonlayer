"""Hosted workspace sessions with optional public demo entry."""

import asyncio
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from starlette.datastructures import Headers
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse

COOKIE = "antonlayer_access"
SESSION_SECONDS = 12 * 60 * 60
PASSWORD_ROUNDS = 600_000


@dataclass(frozen=True)
class HostedConfig:
    username: str
    salt: str
    password_hash: str
    cookie_key: str
    origin_token: str
    public_origin: str
    demo_login: bool = False

    @property
    def access_mode(self):
        return "demo" if self.demo_login else "private"

    @classmethod
    def load(cls, path: Path):
        config = cls(**json.loads(path.read_text()))
        origin = urlsplit(config.public_origin)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username
            or origin.path
            or origin.query
            or origin.fragment
            or config.public_origin.endswith("/")
            or not config.username
            or type(config.demo_login) is not bool
            or len(config.origin_token) < 32
            or len(bytes.fromhex(config.salt)) < 16
            or len(bytes.fromhex(config.cookie_key)) < 32
            or len(bytes.fromhex(config.password_hash)) != 32
        ):
            raise ValueError("Invalid hosted access configuration")
        return config

    def password_matches(self, username, password):
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(self.salt), PASSWORD_ROUNDS
        ).hex()
        return hmac.compare_digest(username.encode(), self.username.encode()) & hmac.compare_digest(
            candidate, self.password_hash
        )

    def issue_cookie(self):
        payload = f"{int(time.time()) + SESSION_SECONDS}:{self.access_mode}:{secrets.token_hex(16)}"
        signature = hmac.digest(bytes.fromhex(self.cookie_key), payload.encode(), "sha256").hex()
        return f"{payload}.{signature}"

    def valid_cookie(self, value):
        try:
            payload, signature = value.rsplit(".", 1)
            expiry, mode, nonce = payload.split(":", 2)
            expected = hmac.digest(bytes.fromhex(self.cookie_key), payload.encode(), "sha256").hex()
            return (
                len(nonce) == 32
                and mode == self.access_mode
                and int(time.time()) < int(expiry) <= int(time.time()) + SESSION_SECONDS
                and hmac.compare_digest(signature, expected)
            )
        except (ValueError, AttributeError):
            return False


LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in · Antonlayer</title>
<style>*{box-sizing:border-box}body{margin:0;min-height:100dvh;display:grid;place-items:center;
background:#101413;color:#edf0eb;font:14px system-ui,sans-serif;padding:24px}main{width:100%;
max-width:390px}header{font-size:22px;letter-spacing:-.04em;margin-bottom:48px}header span{color:#b3ceaa}
h1{font-size:28px;font-weight:500;letter-spacing:-.04em;margin:0 0 12px}p{color:#b0b9b1;line-height:1.6}
form{display:grid;gap:20px;margin-top:32px}label{display:grid;gap:8px;font-size:12px}input{width:100%;
border:1px solid #414e45;border-radius:8px;background:#181d1b;padding:13px;color:inherit;font:inherit}
input:focus-visible,button:focus-visible{outline:2px solid #b3ceaa;outline-offset:3px}button{padding:13px;
border:0;border-radius:8px;background:#b3ceaa;color:#17251a;font:500 14px system-ui;cursor:pointer}
.error{color:#f2746b;font-size:12px;margin:0}.note{margin-top:32px;font-size:11px;color:#929e94}
</style></head><body><main><header>antonlayer<span>.</span></header><h1>Sign in to your workspace.</h1>
<p>Review payments and research in a private environment.</p><form method="post" action="/login">
<label>Username<input name="username" autocomplete="username" required maxlength="100"></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required
maxlength="256"></label>ERROR_PLACEHOLDER<button type="submit">Sign in</button></form>
<p class="note">Mock bank · All funds are fictional.</p></main>
<script>
const form=document.querySelector('form');
form.addEventListener('submit',async(event)=>{
 event.preventDefault(); const button=form.querySelector('button'); button.disabled=true;
 let error=form.querySelector('[role=alert]');
 if(!error){error=document.createElement('p');error.className='error';error.setAttribute('role','alert');button.before(error);}
 try{
  const body=new URLSearchParams(new FormData(form)).toString();
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body));
  const hash=Array.from(new Uint8Array(bytes),value=>value.toString(16).padStart(2,'0')).join('');
  const response=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded','X-Amz-Content-Sha256':hash},body});
  if(response.ok){location.assign('/#/overview');return;}
  error.textContent=response.status===429?'Too many attempts. Wait five minutes.':'Check your sign-in details.';
 }catch{error.textContent='Unable to reach the workspace. Try again.';}
 button.disabled=false;
});
</script></body></html>"""

DEMO_LOGIN_PAGE = (
    LOGIN_PAGE.replace("Sign in · Antonlayer", "Demo login · Antonlayer")
    .replace("Sign in to your workspace.", "Explore the Antonlayer demo.")
    .replace(
        "Review payments and research in a private environment.",
        "Explore payments, agent trust, and the full research workbench. No account needed.",
    )
    .replace(
        '<label>Username<input name="username" autocomplete="username" required maxlength="100"></label>\n'
        '<label>Password<input name="password" type="password" autocomplete="current-password" required\n'
        'maxlength="256"></label>',
        '<input type="hidden" name="mode" value="demo">',
    )
    .replace('type="submit">Sign in</button>', 'type="submit">Enter demo</button>')
    .replace("Check your sign-in details.", "Unable to start the demo. Try again.")
    .replace(
        "Mock bank · All funds are fictional.", "Shared demo workspace · All funds are fictional."
    )
)


class HostedAccessMiddleware:
    def __init__(self, app, config: HostedConfig):
        self.app, self.config = app, config
        self.failures = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if not hmac.compare_digest(
            headers.get("x-antonlayer-origin", "").encode(), self.config.origin_token.encode()
        ):
            return await JSONResponse({"detail": "Origin access denied."}, 403)(
                scope, receive, send
            )
        if headers.get("host") != urlsplit(self.config.public_origin).netloc:
            return await JSONResponse({"detail": "Host not allowed."}, 403)(scope, receive, send)
        if scope["method"] not in {"GET", "HEAD", "OPTIONS"} and headers.get("origin") != (
            self.config.public_origin
        ):
            return await JSONResponse({"detail": "Use the workspace origin."}, 403)(
                scope, receive, send
            )

        async def protected_send(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"same-origin"),
                        (b"strict-transport-security", b"max-age=31536000"),
                        (b"x-content-type-options", b"nosniff"),
                    ]
                )
            await send(message)

        path = scope["path"]
        if path == "/healthz" and scope["method"] == "GET":
            return await JSONResponse({"status": "ok"})(scope, receive, protected_send)
        if path == "/login":
            response = await self.login(scope, receive, headers)
            return await response(scope, receive, protected_send)
        if path == "/logout" and scope["method"] == "POST":
            response = JSONResponse({"signed_out": True})
            response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
            return await response(scope, receive, protected_send)
        cookies = SimpleCookie()
        try:
            cookies.load(headers.get("cookie", ""))
            valid = COOKIE in cookies and self.config.valid_cookie(cookies[COOKIE].value)
        except CookieError:
            valid = False
        if not valid:
            response = (
                JSONResponse(
                    {
                        "detail": "Enter the demo."
                        if self.config.demo_login
                        else "Sign in to the workspace."
                    },
                    401,
                )
                if path.startswith("/v1/")
                else RedirectResponse("/login", 303)
            )
            return await response(scope, receive, protected_send)
        scope.setdefault("state", {}).update(
            hosted_authenticated=True,
            hosted_public_origin=self.config.public_origin,
            hosted_access_mode=self.config.access_mode,
        )
        await self.app(scope, receive, protected_send)

    async def login(self, scope, receive, headers):
        page = DEMO_LOGIN_PAGE if self.config.demo_login else LOGIN_PAGE
        if scope["method"] == "GET":
            return HTMLResponse(page.replace("ERROR_PLACEHOLDER", ""))
        if scope["method"] != "POST":
            return JSONResponse({"detail": "Method not allowed."}, 405)
        ip = headers.get("x-forwarded-for", "unknown").split(",")[-1].strip()
        attempts = self.failures[ip]
        while attempts and attempts[0] < time.monotonic() - 300:
            attempts.popleft()
        if len(attempts) >= 10:
            return JSONResponse({"detail": "Too many attempts. Wait five minutes."}, 429)
        body = b""
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return JSONResponse({"detail": "Request disconnected."}, 400)
            body += message.get("body", b"")
            if len(body) > 4096:
                return JSONResponse({"detail": "Login form is too large."}, 413)
            if not message.get("more_body", False):
                break
        try:
            fields = parse_qs(body.decode(), max_num_fields=4)
            username, password = fields.get("username", [""])[0], fields.get("password", [""])[0]
        except (UnicodeError, ValueError):
            return JSONResponse({"detail": "Invalid login form."}, 400)
        attempts.append(time.monotonic())
        accepted = (
            fields.get("mode") == ["demo"]
            if self.config.demo_login
            else await asyncio.to_thread(self.config.password_matches, username, password)
        )
        if not accepted:
            error = (
                "Select Enter demo to start a session."
                if self.config.demo_login
                else "Check your sign-in details."
            )
            return HTMLResponse(
                page.replace("ERROR_PLACEHOLDER", f'<p class="error" role="alert">{error}</p>'),
                401,
            )
        attempts.clear()
        response = RedirectResponse("/#/overview", 303)
        response.set_cookie(
            COOKIE,
            self.config.issue_cookie(),
            max_age=SESSION_SECONDS,
            secure=True,
            httponly=True,
            samesite="strict",
        )
        return response
