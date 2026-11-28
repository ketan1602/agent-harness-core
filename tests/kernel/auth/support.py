"""Real local HTTP servers on 127.0.0.1 for the auth tests: an OAuth token endpoint that
implements client-credentials and token-exchange and records what it received, plus a minimal
chat endpoint that records the Authorization header."""

from __future__ import annotations

import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote_plus

CLIENT_ID, CLIENT_SECRET = "agent-client", "S3cr3t-Client-Value-9Z"
EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"


class Recorded:
    def __init__(self, method, path, headers, form):
        self.method, self.path, self.headers, self.form = method, path, headers, form

    def client_credentials(self):
        """(id, secret) from the Basic header or the form body, whichever was used."""
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            raw = base64.b64decode(auth[6:]).decode()
            cid, _, secret = raw.partition(":")
            return unquote_plus(cid), unquote_plus(secret)
        return self.form.get("client_id"), self.form.get("client_secret")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.app.handle(self, "GET", {})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
        self.server.app.handle(self, "POST", form)


class TokenServer:
    """Behaviour knobs (set per test): expires_in, delay, forced (status, body), token_type,
    omit (fields dropped from a success reply), discovery_forced, issuer_override, discovery_token_endpoint."""

    def __init__(self):
        self.requests: list[Recorded] = []
        self.lock = threading.Lock()
        self.issued = 0
        self.expires_in, self.delay, self.forced = 300, 0.0, None
        self.token_type, self.omit = "Bearer", ()
        self.issuer_override, self.discovery_token_endpoint = None, None
        self.discovery_forced = None
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.app = self
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )

    @property
    def base(self):
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    @property
    def token_url(self):
        return self.base + "/oauth/token"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def token_requests(self):
        return [r for r in self.requests if r.path == "/oauth/token"]

    def handle(self, h, method, form):
        with self.lock:
            self.requests.append(Recorded(method, h.path, dict(h.headers), form))
        if self.delay:
            time.sleep(self.delay)
        if method == "GET" and h.path.endswith("/.well-known/openid-configuration"):
            if self.discovery_forced:
                return h._send(*self.discovery_forced)
            return h._send(200, self._discovery(h.path))
        if self.forced:
            return h._send(self.forced[0], self.forced[1])
        creds = self.requests[-1].client_credentials()
        if creds != (CLIENT_ID, CLIENT_SECRET):
            return h._send(401, {"error": "invalid_client", "echo": creds[1]})
        self._issue(h, form)

    def _discovery(self, path):
        prefix = path[: -len("/.well-known/openid-configuration")]
        issuer = self.issuer_override or self.base + prefix
        endpoint = self.discovery_token_endpoint or self.token_url
        return {"issuer": issuer, "token_endpoint": endpoint}

    def _issue(self, h, form):
        grant = form.get("grant_type")
        if grant == "client_credentials":
            subject = ""
        elif grant == EXCHANGE and form.get("subject_token"):
            subject = "-for-" + form["subject_token"]
        else:
            return h._send(400, {"error": "unsupported_grant_type"})
        with self.lock:
            self.issued += 1
            n = self.issued
        body = {
            "access_token": f"at-{n}{subject}",
            "token_type": self.token_type,
            "expires_in": self.expires_in,
        }
        for name in self.omit:
            body.pop(name, None)
        h._send(200, body)
