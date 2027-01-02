"""Private Docker Compose entry points. One offline installer and unprivileged service launchers."""

import json
import os
import re
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from contextvoyage import governance, json_util, organization

UID = 10001
STATE = Path("/state/private")
SETTINGS = Path("/settings")


def install(path, data, *, postgres=False):
    # PostgreSQL runs under the image's own UID. Only its private volume is mounted there.
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
        if postgres:
            os.fchmod(stream.fileno(), 0o444)
        else:
            os.fchown(stream.fileno(), UID, UID)
    os.replace(stream.name, path)


def read(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > (1 << 20):
        raise ValueError("Expected private server configuration files up to 1 MiB")
    return path.read_bytes()


def settings():
    # Only this non-networked container runs as root. No host path is writable.
    source = Path("/input")
    credentials = {name: read(source / name) for name in ("admin", "app")}
    for name, password in credentials.items():
        current = Path("/database") / name
        if not re.fullmatch(b"[a-f0-9]{64}", password):
            raise ValueError("Expected generated PostgreSQL credentials")
        if current.exists() and current.read_bytes() != password:
            raise ValueError("Use the original database credentials or a new Compose project")
    for directory in (Path("/store"), Path("/publishers"), Path("/query"), STATE.parent):
        os.chown(directory, UID, UID)
        directory.chmod(0o700)
    for name, password in credentials.items():
        install(Path("/database") / name, password, postgres=True)
        if name == "app":
            install(
                Path("/store/url"),
                b"postgresql://contextvoyage:" + password + b"@postgres:5432/contextvoyage",
            )
    for destination, required, optional in (
        (Path("/publishers"), ["policy.json"], ["github-secret", "gitlab-secret"]),
        (Path("/query"), ["issuer.json", "organization.json"], ["tls.crt", "tls.key", "inventory.json"]),
    ):
        for name in required + optional:
            path = source / name
            if name in optional and not path.exists():
                (destination / name).unlink(missing_ok=True)
            else:
                install(destination / name, read(path))


def flag(name):
    value = os.environ.get(name, "false")
    if value not in ("true", "false"):
        raise ValueError(f"Choose true or false for {name}")
    return value == "true"


def launch(*args):
    os.execv(sys.executable, [sys.executable, "-m", *map(str, args)])


def sync():
    interval = int(os.environ["SYNC_SECONDS"])
    if interval < 1:
        raise ValueError("Use a positive number of seconds between synchronizations")
    STATE.mkdir(mode=0o700, exist_ok=True)
    launch(
        "contextvoyage.hub",
        "sync",
        "--db",
        STATE / "graph.sqlite",
        "--interval",
        interval,
        *(["--source"] if flag("INCLUDE_SOURCE") else []),
    )


def document(name):
    return json.loads((SETTINGS / name).read_bytes(), object_pairs_hook=json_util.unique)


def gateway():
    portal = flag("REVIEW_PORTAL")
    evidence = flag("REVIEW_EVIDENCE")
    if evidence and not portal:
        raise ValueError("Enable REVIEW_PORTAL with a registered release before REVIEW_EVIDENCE")
    topics = flag("REVIEW_TOPICS")
    if topics and not portal:
        raise ValueError("Enable REVIEW_PORTAL with a registered release before REVIEW_TOPICS")
    policy = document("issuer.json")
    if not policy["audience"].endswith("/mcp"):
        raise ValueError("The issuer audience must be the public HTTPS MCP resource")
    state = STATE / "organization.sqlite"
    if not flag("EXISTING_ONLY") and not state.exists():
        with organization.store(state, create=True, write=True) as db:
            organization.mutate(db, "configure", document("organization.json"))
            if (SETTINGS / "inventory.json").exists():
                inventory = document("inventory.json")
                for name in ("teams", "repositories"):
                    organization.mutate(db, name, {name: inventory[name]})
    with organization.store(state) as db:
        if not organization.settings(db)[1]:
            raise ValueError("Organization setup incomplete")
    extra = []
    if portal:
        reviews = STATE / "reviews.sqlite"
        with governance.store(reviews) as db:
            governance.current(db)
        extra.extend(["--review-state", reviews])
        if evidence:
            extra.append("--review-evidence")
        if topics:
            extra.append("--review-topics")
    if (SETTINGS / "tls.crt").exists() or (SETTINGS / "tls.key").exists():
        extra.extend(["--tls-directory", SETTINGS])
    launch(
        "contextvoyage.http_gateway",
        "--host",
        "0.0.0.0",
        "--token-grants-only",
        "--db",
        STATE / "graph.sqlite",
        "--organization",
        state,
        "--audit",
        STATE / "requests.audit.jsonl",
        "--federation",
        SETTINGS / "issuer.json",
        "--origin",
        policy["audience"].removesuffix("/mcp"),
        "--issuer",
        policy["issuer"],
        *extra,
    )


if __name__ == "__main__":
    os.umask(0o077)
    {"settings": settings, "sync": sync, "gateway": gateway}[sys.argv[1]]()
