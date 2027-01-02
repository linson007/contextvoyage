"""Rehearse signed publication, scoped gateway reads and recovery on the local Commerce fixture.

The fixture intercepts the publisher transport and validates signatures in process.
Uses temporary SQLite copies or a disposable local PostgreSQL container.
No operator database, supplied key or remote publisher.
"""

import argparse
import json
import os
import secrets
import sqlite3
import subprocess
from contextlib import closing, contextmanager
from time import monotonic, sleep
from unittest.mock import patch

from benchmarks.benchmark_team import credentials
from contextvoyage import enterprise, gateway, hub, transfer
from tests.test_enterprise_transfer import Hybrid


def backup(source, target):
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(source)) as old, closing(sqlite3.connect(target)) as new:
        old.backup(new)
        assert new.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


@contextmanager
def store_backup(case, postgres):
    """Create a separate recovery target, never writing to an existing service."""
    if not postgres:
        archive = case.home / "archive.sqlite"
        recovered = case.home / "recovered.sqlite"
        yield lambda: backup(case.server, archive), lambda: backup(archive, recovered), recovered
        return

    password = secrets.token_hex(24)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--pull=never",
            "--rm",
            "--detach",
            "-e",
            "POSTGRES_PASSWORD",
            "-p",
            "127.0.0.1::5432",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "postgres:16-alpine",
        ],
        env=dict(os.environ, POSTGRES_PASSWORD=password),
        text=True,
        timeout=60,
    ).strip()
    try:
        mapping = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True).strip()
        host, port = mapping.rsplit(":", 1)
        if host != "127.0.0.1" or not port.isdecimal():
            raise RuntimeError("Expected a single loopback mapping")
        execute = ["docker", "exec", "-i", container]
        for _ in range(30):
            if not subprocess.run(
                execute + ["pg_isready", "-h", host, "-U", "postgres", "-q"],
                timeout=10,
            ).returncode:
                break
            sleep(1)
        else:
            raise RuntimeError("Temporary PostgreSQL did not start")
        server = f"postgresql://postgres:{password}@{host}:{port}"
        case.server = server + "/postgres"
        archive = None

        def dump():
            nonlocal archive
            archive = subprocess.check_output(
                execute + ["pg_dump", "-U", "postgres", "-Fc", "postgres"], timeout=60
            )

        def restore():
            subprocess.run(execute + ["createdb", "-U", "postgres", "recovered"], check=True, timeout=30)
            subprocess.run(
                execute + ["pg_restore", "--exit-on-error", "-U", "postgres", "-d", "recovered"],
                input=archive,
                check=True,
                timeout=60,
            )

        yield dump, restore, server + "/recovered"
    finally:
        subprocess.run(["docker", "stop", container], stdout=subprocess.DEVNULL, check=True, timeout=60)


def exercise(case, rto, dump, restore, recovered):
    # The fixture has three registered Git roots and disposable signing keys.
    case.send(["orders", "shipping"])
    with closing(hub.Store(case.server)) as store:
        before = store.manifest()
    with patch.object(hub, "push", side_effect=OSError("synthetic service outage")):
        with case.assertRaises(OSError):
            case.send(["warehouse"])
    with closing(hub.Store(case.server)) as store:
        assert store.manifest() == before and "warehouse" not in before
    case.send(["warehouse"])
    original = case.home / "live.sqlite"
    with closing(hub.Store(case.server)) as store:
        hub.sync(store, original)
        manifest = store.manifest()
    assert len(manifest) == 3 and enterprise.ready([original], 60) == {"ready": True}
    data = case.load(graph=original)
    dump()
    with closing(sqlite3.connect(original)) as db, db:
        db.execute("UPDATE metadata SET value='2000-01-01T00:00:00+00:00' WHERE key='hub_synced_at'")
    with case.assertRaisesRegex(ValueError, "age"):
        enterprise.ready([original], 60)
    # Simulate a lost replica and restore the hub to a different location. Keep the old store untouched.
    start = monotonic()
    restore()
    with closing(hub.Store(recovered)) as store:
        assert store.manifest() == manifest
    with patch.dict(os.environ, CONTEXTVOYAGE_STORE=str(recovered), CONTEXTVOYAGE_STORE_FILE=""):
        restored = transfer.restore(data, case.output, "hub", sync=True)
    replica = case.output / transfer.GRAPH
    assert restored["verified"] and enterprise.ready([replica], 60) == {"ready": True}
    log = case.home / "requests.audit.jsonl"
    policy = case.home / "policy.json"
    uid = os.geteuid()
    policy.write_text(json.dumps({"users": {str(uid): case.names}}))
    issuer, old = credentials(case.home, 1, case.names, 600)

    def scope(repos):
        spec = json.loads(issuer.read_text())
        spec["subjects"] = {"user0": repos} if repos else {}
        tmp = issuer.with_suffix(".new")
        tmp.write_text(json.dumps(spec))
        tmp.replace(issuer)

    outcomes = []
    initial = gateway.metrics._requests.copy()
    tool = "impact_summary"

    def check(label, token, expected, denial=None):
        request = dict(
            jsonrpc="2.0",
            id=len(outcomes) + 1,
            method="tools/call",
            params=dict(name=tool, arguments={"paths": ["orders/api.py"]}),
        )
        reply = gateway.authorized(replica, policy, log, uid, request, issuer, token)
        if denial:
            assert reply == gateway.failure(request, denial)
            state = "denied" if denial == "Access denied" else "audit_unavailable"
        else:
            summary = json.loads(reply["result"]["content"][0]["text"])
            assert {g["service"] for g in summary["groups"]} == set(expected)
            if "warehouse" not in expected:
                assert "warehouse" not in json.dumps(summary)
            state = "ok"
        outcomes.append(dict(action=label, result=state))

    scope(case.names)
    check("first restored read", old[0], ["shipping", "warehouse"])
    elapsed = monotonic() - start
    scope(case.names[:2])
    check("narrowed grant", old[0], ["shipping"])
    scope([])
    check("revoked grant", old[0], [], "Access denied")
    issuer, fresh = credentials(case.home, 1, case.names, 600)
    scope(case.names)
    check("retired signing key", old[0], [], "Access denied")
    check("rotated key", fresh[0], ["shipping", "warehouse"])
    log.chmod(0o644)
    check("audit outage", fresh[0], [], "Audit unavailable")
    log.chmod(0o600)
    check("audit restored", fresh[0], ["shipping", "warehouse"])
    logtext = log.read_text()
    assert "orders/api.py" not in logtext and all(t not in logtext for t in old + fresh)
    audit = [json.loads(line)["outcome"] for line in logtext.splitlines()]
    states = [o["result"] for o in outcomes]
    assert audit == [s for s in states if s != "audit_unavailable"]
    actual = gateway.metrics._requests - initial
    assert all(actual[tool, s] == states.count(s) for s in set(states))
    assert sum(actual.values()) == len(states)
    return dict(
        backend="postgresql" if isinstance(recovered, str) else "sqlite",
        published_repositories=len(manifest),
        failed_publication_unchanged=True,
        stale_replica_rejected_by_readiness=True,
        verified_restore=True,
        missing_published_revisions=0,
        target_seconds=rto,
        restore_through_first_scope_check_s=round(elapsed, 4),
        within_target=elapsed <= rto,
        reads=outcomes,
        unauthorized_results=0,
        audited_calls=len(audit),
        withheld_during_audit_outage=states.count("audit_unavailable"),
        metrics_reconciled=len(states),
    )


def rehearse(rto, postgres=False):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    case = Hybrid()
    try:
        case.setUp()
        with store_backup(case, postgres) as steps:
            return exercise(case, rto, *steps)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rto-seconds", type=int, required=True, help="Synthetic recovery time target")
    parser.add_argument(
        "--postgres", action="store_true", help="Use a disposable postgres:16-alpine container"
    )
    args = parser.parse_args()
    if args.rto_seconds < 1:
        parser.error("Choose a positive recovery target.")
    report = rehearse(args.rto_seconds, args.postgres)
    print(json.dumps(report, indent=2))
    if not report["within_target"]:
        raise SystemExit(1)
