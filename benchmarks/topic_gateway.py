"""Loopback-only gateway for the disposable live comparison rehearsal."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import ssl
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing, contextmanager
from http.client import HTTPSConnection
from threading import Lock

from contextvoyage import live_topics
from scripts import compose_setup as pilot

ACCESS = {
    "broad": ["orders", "shipping", "warehouse"],
    "pair": ["orders", "shipping"],
    "single": ["orders"],
    "other": ["shipping"],
    "ordinary": ["orders"],
    "partial": ["orders/tests"],
    "reviewer": ["orders"],
}
SAFE_ERROR = {"error": "Review unavailable"}
ACTION = "topic_snapshot"


def actor(subject):
    return hashlib.sha256(json.dumps([pilot.PILOT_ISSUER, subject]).encode()).hexdigest()


def replace(path, value):
    spare = path.with_suffix(".pending")
    pilot.put(spare, value)
    os.replace(spare, path)


def token(key, origin, who, kid="pilot"):
    import jwt

    now = int(time.time())
    scope = "contextvoyage:read"
    if who == "reviewer":
        scope += " contextvoyage:review"
    elif who != "ordinary":
        scope += " contextvoyage:topics"
    return jwt.encode(
        dict(
            iss=pilot.PILOT_ISSUER,
            sub=who,
            aud=origin + "/mcp",
            scope=scope,
            iat=now,
            exp=now + 600,
            jti="synthetic-" + who,
            client_id="rehearsal",
        ),
        key,
        algorithm="RS256",
        headers={"typ": "at+jwt", "kid": kid},
    )


class Node:
    """Exactly one gateway subprocess per independent, temporary state directory."""

    def __init__(self, root):
        root.mkdir()
        self.root = root
        settings = self.settings = root / "server"
        settings.mkdir()
        pilot.pilot(root, settings)
        self.key = (root / "pilot.pem").read_bytes()
        self.ca = settings / "tls.crt"
        self.tls = ssl.create_default_context(cafile=self.ca)
        self.federation = settings / "issuer.json"
        self.issuer = json.loads(self.federation.read_text())
        self.issuer["subjects"] = ACCESS.copy()
        self.graph = root / "replica.sqlite"
        self.state = root / "registry.sqlite"
        self.audit = root / "audit.jsonl"
        self.lock = Lock()
        self.expected = Counter()
        self.withheld = 0

    @contextmanager
    def serve(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.origin = f"https://127.0.0.1:{self.port}"
        self.issuer["audience"] = self.origin + "/mcp"
        replace(self.federation, self.issuer)
        self.tokens = {name: token(self.key, self.origin, name) for name in ACCESS}
        args = [
            sys.executable,
            "-m",
            "contextvoyage.http_gateway",
            "--db",
            self.graph,
            "--review-state",
            self.state,
            "--origin",
            self.origin,
            "--issuer",
            pilot.PILOT_ISSUER,
            "--federation",
            self.federation,
            "--audit",
            self.audit,
            "--port",
            str(self.port),
            "--tls-directory",
            self.settings,
            "--host",
            "127.0.0.1",
            "--review-topics",
            "--token-grants-only",
        ]
        with (self.root / "server.log").open("xb") as log:
            proc = subprocess.Popen(args, stdout=log, stderr=log)
            try:
                for _ in range(150):
                    if proc.poll() is not None:
                        raise RuntimeError("Test gateway exited before serving")
                    try:
                        with closing(self.connect()) as session:
                            session.connect()
                        break
                    except ConnectionRefusedError:
                        time.sleep(0.05)
                else:
                    raise TimeoutError("Loopback server startup")
                yield self
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

    def connect(self):
        return HTTPSConnection("127.0.0.1", self.port, timeout=5, context=self.tls)

    def expect(self, who, status, *, action=ACTION, verified=True, count=1):
        with self.lock:
            if status == 503:
                self.withheld += count
                return
            result = {200: "ok", 400: "error", 403: "denied"}[status]
            self.expected[actor(who) if verified else None, action, result] += count

    def call(self, who, status, *, body=live_topics.REQUEST, verified=True):
        start = time.perf_counter()
        with closing(self.connect()) as session:
            session.request(
                "POST",
                "/review/api",
                body,
                headers={
                    "Content-Type": "application/json",
                    "Origin": self.origin,
                    "Authorization": "Bearer " + self.tokens[who],
                },
            )
            response = session.getresponse()
            data = json.loads(response.read())
            elapsed = (time.perf_counter() - start) * 1000
            assert response.status == status, (who, status, response.status)
            assert response.getheader("cache-control") == "no-store"
        self.expect(who, status, action=json.loads(body)["method"], verified=verified)
        if status == 200:
            assert all(k not in json.dumps(data) for k in set(pilot.NAMES) - set(ACCESS[who]))
            assert "local.private" not in json.dumps(data)
        else:
            assert data == SAFE_ERROR
        return data, elapsed

    def rotation(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa

        before = self.issuer["jwks"]["keys"]
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.issuer["jwks"]["keys"] = [
            dict(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), kid="second")
        ]
        replace(self.federation, self.issuer)
        self.call("broad", 403, verified=False)
        previous = self.tokens["broad"]
        self.tokens["broad"] = token(key, self.origin, "broad", "second")
        self.call("broad", 200)
        self.issuer["jwks"]["keys"] = before
        replace(self.federation, self.issuer)
        self.tokens["broad"] = previous

    def check_audit(self):
        text = self.audit.read_text()
        assert "private-name" not in text and "local.private" not in text
        assert not any(token in text for token in self.tokens.values())
        rows = list(map(json.loads, text.splitlines()))
        assert all(row["transport"] == "review" for row in rows)
        found = Counter((row.get("caller_id"), row["action"], row["outcome"]) for row in rows)
        assert found == self.expected, (found - self.expected, self.expected - found)
        return dict(
            decisions=len(rows) + self.withheld,
            logged=len(rows),
            withheld_without_log=self.withheld,
            outcomes=dict(Counter(row["outcome"] for row in rows)),
            methods=dict(Counter(row["action"] for row in rows)),
            matched=True,
        )
