"""A loopback OpenID Connect provider, so test-server.py can run a loreserver that demands tokens.

It signs real ES256 tokens with a key made for the run, publishes the public half, and answers the
device, refresh, client and revocation requests Lore makes. Nobody has to approve a login: `script`
says how each one ends, in order.
"""

import base64
import http.server
import json
from pathlib import Path
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse

HOST = "127.0.0.1"
OPENSSL = "/usr/bin/openssl"
AUDIENCE = "lore-tests"
CLIENT = ("build-bot", "correct horse")


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def raw_signature(der):
    """The 64 bytes a JWT wants, from the DER SEQUENCE of two INTEGERs that openssl writes."""
    at, out = 2, b""
    for _ in range(2):
        size = der[at + 1]
        out += der[at + 2:at + 2 + size].lstrip(b"\0").rjust(32, b"\0")
        at += 2 + size
    return out


class Provider(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, directory):
        super().__init__((HOST, 0), Handler)
        self.issuer = f"http://{HOST}:{self.server_address[1]}"
        self.key = Path(directory) / "key.pem"
        self.key.touch(mode=0o600)
        subprocess.run([OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", self.key],
                       check=True, capture_output=True)
        public = subprocess.run([OPENSSL, "ec", "-in", self.key, "-pubout", "-outform", "DER"],
                                check=True, capture_output=True).stdout[-64:]
        self.jwk = {"kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "kid": "test",
                    "x": b64(public[:32]), "y": b64(public[32:])}
        self.script = []
        self.logins = {}
        self.refresh = {}
        self.revoked = set()
        self.grants = []
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def server_bind(self):
        # HTTPServer would look up the host's name here, which can take seconds.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def token(self, subject, name=None, lifetime=3600):
        now = int(time.time())
        claims = {"iss": self.issuer, "sub": subject, "aud": [AUDIENCE], "iat": now - 60, "exp": now + lifetime,
                  "name": name or subject.capitalize(), "root_domains": [HOST]}
        head = {"alg": "ES256", "typ": "JWT", "kid": "test"}
        body = ".".join(b64(json.dumps(part).encode()) for part in (head, claims))
        der = subprocess.run([OPENSSL, "dgst", "-sha256", "-sign", self.key], input=body.encode(),
                             check=True, capture_output=True).stdout
        return f"{body}.{b64(raw_signature(der))}"

    def grant(self, subject, lifetime, refresh):
        reply = {"access_token": self.token(subject, lifetime=lifetime), "token_type": "Bearer", "expires_in": max(lifetime, 0)}
        if refresh:
            reply["refresh_token"] = f"refresh-{subject}-{secrets.token_urlsafe(8)}"
            self.refresh[reply["refresh_token"]] = subject
        return 200, reply

    def answer(self, path, form):
        if path == "/device":
            code = secrets.token_urlsafe(16)
            self.logins[code] = dict(self.script.pop(0), polls=0)
            return 200, {"device_code": code, "user_code": "ABCD-EFGH", "verification_uri": f"{self.issuer}/activate",
                         "expires_in": 60, "interval": 1}
        if path == "/revoke":
            self.revoked.add(form.get("token", ""))
            return 200, {}
        if path != "/token":
            return 404, {"error": "not_found"}
        kind = form.get("grant_type", "")
        self.grants.append(kind)
        if kind == "refresh_token":
            subject = self.refresh.pop(form.get("refresh_token"), None)
            return self.grant(subject, 3600, True) if subject else (400, {"error": "invalid_grant"})
        if kind == "client_credentials":
            if (form.get("client_id"), form.get("client_secret")) != CLIENT:
                return 401, {"error": "invalid_client"}
            return self.grant(CLIENT[0], 3600, False)
        login = self.logins.get(form.get("device_code"))
        if login is None:
            return 400, {"error": "invalid_grant"}
        login["polls"] += 1
        if login["polls"] == 1:
            return 400, {"error": "authorization_pending"}
        if "error" in login:
            return 400, {"error": login["error"]}
        return self.grant(login["subject"], login.get("lifetime", 3600), True)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        issuer = self.server.issuer
        if self.path == "/jwks.json":
            self.reply(200, {"keys": [self.server.jwk]})
        elif self.path == "/.well-known/openid-configuration":
            self.reply(200, {"issuer": issuer, "jwks_uri": f"{issuer}/jwks.json",
                             "device_authorization_endpoint": f"{issuer}/device", "token_endpoint": f"{issuer}/token",
                             "revocation_endpoint": f"{issuer}/revoke"})
        else:
            self.reply(404, {"error": "not_found"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        form = dict(urllib.parse.parse_qsl(body))
        basic = self.headers.get("Authorization", "")
        if basic.startswith("Basic "):
            user, _, password = base64.b64decode(basic[6:]).decode().partition(":")
            form.update(client_id=urllib.parse.unquote_plus(user), client_secret=urllib.parse.unquote_plus(password))
        with self.server.lock:
            self.reply(*self.server.answer(self.path, form))

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        # Requests carry tokens, so log no more than the path.
        sys.stderr.write(f"provider {self.command} {self.path}\n")
