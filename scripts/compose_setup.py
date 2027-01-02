"""Prepare private Compose settings or run a loopback-only, synthetic Commerce rehearsal."""

import argparse
import hashlib
import http.client
import ipaddress
import json
import os
import secrets
import sqlite3
import ssl
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine, hub, json_util, jwks, org_providers
from contextvoyage import organization as org

NAMES = ["orders", "shipping", "warehouse"]
PILOT_ISSUER = "https://issuer.invalid/commerce"
SUBJECT = "commerce-operator"


def port(kind):
    number = int(os.environ.get("CONTEXTVOYAGE_" + kind + "_PORT", "8177" if kind == "QUERY" else "8178"))
    if not 1 <= number <= 65535:
        raise ValueError("Invalid port")
    return number


def origin():
    return f"https://127.0.0.1:{port('QUERY')}"


def put(path, value):
    if not isinstance(value, bytes):
        value = json.dumps(value, indent=2).encode()
    if len(value) > (1 << 20):
        raise ValueError("Configuration exceeds 1 MiB")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(value)


def real_settings(server, args):
    policy = hub.policy_file(args.policy)
    for provider in ("github", "gitlab"):
        if provider in policy:
            key = provider + "-secret"
            path = getattr(args, provider + "_secret")
            if not path or policy[provider].get("secret_file") != "/settings/" + key:
                raise ValueError(f"Supply --{key} and use /settings/{key} in the publisher policy")
            secret = org_providers.private(path, 16384)
            if len(secret.strip()) < 16:
                raise ValueError("Choose a longer webhook secret")
            put(server / key, secret)
    issuer = json.loads(
        org_providers.private(args.issuer_policy, 1 << 20), object_pairs_hook=json_util.unique
    )
    if not issuer["audience"].endswith("/mcp") or issuer["issuer"] == PILOT_ISSUER:
        raise ValueError("Use the real identity provider and HTTPS MCP audience")
    org_providers.origin(issuer["audience"].removesuffix("/mcp"))
    if not issuer["issuer"].startswith("https://") or not ("subjects" in issuer or "groups" in issuer):
        raise ValueError("Provide an HTTPS issuer and explicit subject or group grants")
    issuer["jwks"] = {"keys": jwks.select(json.dumps(issuer["jwks"]))}
    put(server / "issuer.json", issuer)
    put(server / "policy.json", policy)
    put(
        server / "organization.json",
        dict(name=org.label(args.name), administrators=[org.identifier(args.administrator, org.ACTOR)]),
    )


def pilot(root, server):
    import jwt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from scripts import organization_demo

    def new_key(path):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        put(
            path,
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ),
        )
        return key

    # Distinct keys for HTTPS, the synthetic issuer and each synthetic publisher.
    tls = new_key(server / "tls.key")
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "ContextVoyage loopback pilot")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(tls.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False
        )
        .sign(tls, hashes.SHA256())
    )
    put(server / "tls.crt", cert.public_bytes(serialization.Encoding.PEM))
    key = new_key(root / "pilot.pem")
    jwk = dict(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), kid="pilot")
    put(
        server / "issuer.json",
        dict(
            issuer=PILOT_ISSUER,
            audience=origin() + "/mcp",
            subjects={SUBJECT: NAMES, "limited": ["orders"]},
            jwks=dict(keys=[jwk]),
        ),
    )
    actor = hashlib.sha256(json.dumps([PILOT_ISSUER, SUBJECT]).encode()).hexdigest()
    put(server / "organization.json", dict(name="Commerce", administrators=[actor]))
    put(
        server / "inventory.json",
        dict(
            teams=[dict(id="shop/" + n, name=n.title()) for n in NAMES],
            repositories=[dict(name=n, primary="shop/" + n) for n in NAMES],
        ),
    )
    keys = {}
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        sample = Path(tmp).resolve()
        organization_demo.create(sample)
        engine.index(db, sample / "shop", True)
        for repo in NAMES:
            private = sample / (repo + ".pem")
            keys[repo] = dict(public_key=hub.keygen(private), repositories=[repo])
            payload = hub.export(db, sample / "shop", repo)
            put(root / (repo + ".bundle"), hub.seal(payload, repo, hub.private_key(private)))
    put(server / "policy.json", dict(keys=keys))
    renew(root)


def token(root, subject, *, topics=False):
    import jwt

    policy = json.loads(org_providers.private(root / "server" / "issuer.json", 1 << 20))
    if policy["issuer"] != PILOT_ISSUER or policy["audience"] != origin() + "/mcp":
        raise ValueError("Use the original Commerce pilot directory and query port")
    issued = int(time.time())
    claims = dict(
        iss=PILOT_ISSUER,
        sub=subject,
        aud=policy["audience"],
        iat=issued,
        exp=issued + 900,
        scope="contextvoyage:read contextvoyage:topics"
        if topics
        else "contextvoyage:read contextvoyage:admin contextvoyage:review",
        client_id="pilot",
        jti=secrets.token_hex(16),
    )
    return jwt.encode(
        claims,
        org_providers.private(root / "pilot.pem", 16384),
        algorithm="RS256",
        headers={"kid": "pilot", "typ": "at+jwt"},
    )


def renew(root):
    value = token(root, SUBJECT)
    with TemporaryDirectory(dir=root) as temp:
        file = Path(temp) / "token"
        put(file, value.encode())
        os.replace(file, root / "token")


def setup(args):
    root = args.directory.resolve()
    if root.exists() or args.directory.is_symlink():
        raise ValueError("Choose a new configuration directory")
    if any((p / ".git").exists() for p in root.parents):
        raise ValueError("Keep credentials outside source control")
    with TemporaryDirectory(dir=root.parent) as tmp:
        staging = Path(tmp) / "config"
        staging.mkdir(mode=0o700)
        server = staging / "server"
        server.mkdir(mode=0o700)
        for name in ("app", "admin"):
            put(server / name, secrets.token_hex(32).encode())
        if args.command == "pilot":
            pilot(staging, server)
        else:
            real_settings(server, args)
        root.mkdir(mode=0o700)
        staging.rename(root)


def check(root):
    """Follow only the pinned local endpoint. Never forward a pilot token on redirects."""
    tls = ssl.create_default_context(cafile=str(root / "server" / "tls.crt"))

    def call(subject, *, directory=False):
        with closing(http.client.HTTPSConnection("127.0.0.1", port("QUERY"), context=tls, timeout=5)) as conn:
            body = json.dumps(
                dict(
                    jsonrpc="2.0",
                    id=1,
                    method="tools/call",
                    params=dict(name="dependency_map", arguments=dict(level="team")),
                )
            )
            headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
            if subject:
                headers["Authorization"] = "Bearer " + token(root, subject)
            if directory:
                headers["Origin"] = origin()
                body = json.dumps(dict(jsonrpc="2.0", id=1, method="directory", params={}))
            conn.request("POST", "/organization/api" if directory else "/mcp", body, headers)
            response = conn.getresponse()
            if not subject and response.status == 401:
                return None
            if not subject or response.status != 200:
                raise ValueError(f"Unexpected gateway status {response.status}")
            document = json.loads(response.read())
            if directory:
                return document
            result = document["result"]
            if result.get("isError"):
                raise ValueError("Team dependency map unavailable")
            return json.loads(result["content"][0]["text"])

    call(None)
    deadline = time.monotonic() + 60
    while True:
        answer = call(SUBJECT)
        if answer["total"] == 2 and all(n in str(answer["items"]) for n in NAMES):
            break
        if time.monotonic() > deadline:
            raise ValueError("Expected both Commerce links. Check publication and sync")
        time.sleep(1)
    partial = call("limited")
    if partial["total"] or any(n in str(partial) for n in NAMES[1:]):
        raise ValueError("Unexpected cross-team visibility")
    full = call(SUBJECT, directory=True)
    limited = call("limited", directory=True)
    if (
        not full["admin"]
        or full["counts"]["indexed"] != len(NAMES)
        or limited["admin"]
        or [row["name"] for row in limited["repositories"]] != ["orders"]
    ):
        raise ValueError("Unexpected organization access or publication inventory")
    print("Verified both Commerce dependencies, directory access, a restricted read and anonymous denial.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("configure", "pilot", "publish", "check", "token"):
        cmd = commands.add_parser(name)
        cmd.add_argument("directory", type=Path)
        if name == "configure":
            cmd.add_argument("--name", required=True)
            cmd.add_argument("--administrator", required=True)
            cmd.add_argument("--policy", required=True, type=Path)
            cmd.add_argument("--issuer-policy", required=True, type=Path)
            cmd.add_argument("--github-secret", type=Path)
            cmd.add_argument("--gitlab-secret", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command in ("configure", "pilot"):
            setup(args)
            print("Created private server settings. Keep the directory and backups outside Git.")
        elif args.command == "token":
            renew(args.directory)
            print("Replaced the 15-minute Commerce token in the private token file.")
        elif args.command == "publish":
            for repo in NAMES:
                data = org_providers.private(args.directory / (repo + ".bundle"), hub.MAX_BUNDLE)
                answer = hub.push(f"http://127.0.0.1:{port('INGEST')}/v1/bundles", data)
                if answer.get("status") not in ("published", "unchanged"):
                    raise ValueError("Unexpected pilot publication status")
            print("Published the three signed Commerce bundles.")
        else:
            check(args.directory)
    except ImportError:
        parser.error("Install contextvoyage[identity] for Compose setup")
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
