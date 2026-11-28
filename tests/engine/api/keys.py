"""Test key pairs, token minting and a JWKS server bound to 127.0.0.1 (nothing leaves the host)."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISS, AUD = "https://issuer.example.test", "engine-api"
KID = "test-key-1"
KEY, OTHER = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))


def mint(key=KEY, kid=KID, **over) -> str:
    """A signed RS256 token; pass `claim=None` to drop a claim."""
    claims = {"iss": ISS, "aud": AUD, "sub": "svc-orchestrator", "exp": time.time() + 300}
    claims = {k: v for k, v in (claims | over).items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


def bearer(**kw) -> dict:
    return {"Authorization": f"Bearer {mint(**kw)}"}


def jwks_document() -> bytes:
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
    return json.dumps({"keys": [{**jwk, "kid": KID, "use": "sig", "alg": "RS256"}]}).encode()


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits += 1
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(jwks_document())

    def log_message(self, *args):  # silence the default stderr access log
        pass


class JwksServer:
    """Serves the JWKS of KEY at `url` on an ephemeral 127.0.0.1 port until `stop()`."""

    def __init__(self) -> None:
        self._server = HTTPServer(("127.0.0.1", 0), _Handler)
        self._server.hits = 0
        self.url = f"http://127.0.0.1:{self._server.server_port}/jwks.json"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def hits(self) -> int:
        return self._server.hits

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
