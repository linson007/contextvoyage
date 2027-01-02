"""Compare actual CLI results to fresh complete checkouts through two loopback HTTPS gateways.

No supplied credentials, workspace, server or database is used. Optional PostgreSQL
uses the disposable Docker helper from benchmark_operations. Builders sign real
publications with an in-process hub transport. The CLI and HTTPS servers run as
separate processes, and the two gateways have independent release registries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from threading import Barrier, Event
from time import perf_counter
from unittest.mock import patch

from benchmarks.benchmark_operations import backup, store_backup
from benchmarks.benchmark_private_overlay import PATH, LISTENER, EXTRA, oracle
from benchmarks.topic_gateway import ACCESS, Node, actor, replace
from contextvoyage import (
    change_review,
    governance,
    hub,
    org_worker,
    organization,
    topic_projection,
    worktrees,
)
from scripts.compose_setup import put
from tests.test_enterprise_transfer import Hybrid
from tests.test_hub import commit

SECRET = "local.private-name"


def p95(times):
    return sorted(times)[math.ceil(len(times) * 0.95) - 1]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def update(node, server, expected):
    with closing(hub.Store(server)) as store:
        info = hub.sync(store, node.graph)
        assert sorted(info["applied"]) == sorted(expected)
        assert not info["pending"] and not info["removed"] and not info["rejected"]


def verify_side(side, reference, edited):
    facts, connected = reference
    rows = side["sites"]
    assert facts == sorted(
        (row["path"], row["line"], row["relation"], row["topic"], row["digest"]) for row in rows
    )
    assert connected == sorted(
        (r["path"], r["line"], r["topic"], r["digest"]) for r in rows if r.get("linked")
    )
    assert len(connected) == side["linked_subscribers"]
    assert all(r["origin"] == ("local" if r["path"] in edited else "published") for r in rows)


def clients(case, nodes, cli):
    old = (case.source.root / PATH).read_text()
    subscriber = (case.source.root / LISTENER).read_text()
    renamed = old.replace("order.cancelled", SECRET)
    new_sub = subscriber.replace("order.cancelled", SECRET)
    cases = [
        ("retained", "broad", 1, {PATH: old + "# revised\n"}),
        ("narrow", "pair", 1, {PATH: old + "# revised\n"}),
        ("single", "single", 1, {PATH: old + "# revised\n"}),
        ("deletion", "broad", 1, {PATH: None}),
        ("renamed", "broad", 2, {PATH: renamed}),
        ("updated_listener", "broad", 2, {PATH: renamed, LISTENER: new_sub}),
        ("untracked", "broad", 2, {LISTENER: None, EXTRA: subscriber}),
        ("staged", "broad", 2, {PATH: renamed, EXTRA: new_sub}),
        ("committed", "broad", 1, {PATH: renamed}),
        ("two_branches", "broad", 2, {PATH: renamed, LISTENER: new_sub}),
        ("two_branches_staged", "pair", 2, {PATH: renamed, LISTENER: new_sub, EXTRA: new_sub}),
    ]
    ready = Barrier(len(cases), timeout=90)

    def run(index):
        label, who, count, edits = cases[index]
        node = nodes[index % 2]
        grant = ACCESS[who]
        base = case.home / label
        private, full, saved = (base / k for k in ("src", "all", "settings"))
        for i, name in enumerate(grant):
            shutil.copytree(case.source.root / name, full / name)
            if i < count:
                shutil.copytree(case.source.root / name, private / name)
        before = oracle(full)
        for path, body in edits.items():
            for root in (private, full):
                if body is None:
                    (root / path).unlink()
                else:
                    (root / path).write_text(body)
            if label == "staged":
                repo, filename = path.split("/", 1)
                change_review.git_bytes(private / repo, "add", "--", filename)
                (private / path).write_text("# working tree differs\n")
        paired = label in ("two_branches", "two_branches_staged")
        staged = label in ("staged", "two_branches_staged")
        options = ["--staged"] if staged else []
        if label == "committed":
            change_review.git_bytes(private / "orders", "checkout", "-qb", "proposal")
            commit(private / "orders", 1700000700)
            options = ["--base", case.revisions["orders"]]
        if paired:
            if staged:
                (private / EXTRA).unlink()
            for k in grant[:count]:
                change_review.git_bytes(private / k, "checkout", "-qb", k + "-proposal")
                commit(private / k, 1700000701)
            if staged:
                repo, filename = EXTRA.split("/", 1)
                (private / EXTRA).write_text(new_sub)
                change_review.git_bytes(private / repo, "add", "--", filename)
                (private / EXTRA).write_text("# unstaged and deliberately different\n")
        after = oracle(full)
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT")}
        env.update(HOME=str(base), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def command(*args):
            return subprocess.check_output([*cli, *args, "--home", saved], env=env, text=True, timeout=60)

        command("init", private, "--yes", "--client", "none")
        put(base / "token", node.tokens[who].encode())
        settings = dict(
            origin=node.origin,
            ca_file=str(node.ca),
            token_file=str(base / "token"),
            version=1,
            environment="",
            repositories=grant,
            checkouts={k: worktrees.describe(private / k)[1]["branch"] for k in grant[:count]},
        )
        if paired:
            settings["bases"] = {k: case.revisions[k] for k in grant[:count]}
        config = base / "access.json"
        put(config, settings)
        original = {p: digest(p) for p in saved.rglob("*.sqlite")}
        assert original
        ready.wait()
        start = perf_counter()
        result = json.loads(
            command("review", "--workspace", private, "--live-topics", config, *options, "--json")
        )
        elapsed = (perf_counter() - start) * 1000
        live = result["live_topics"]
        assert live["status"] == "compared", (label, live.get("reason"))
        assert set(live["repositories"]) == set(grant)
        assert all(live["repositories"][name]["revision"] == case.revisions[name] for name in grant)
        assert not any(name in json.dumps(live) for name in set(case.names) - set(grant))
        assert live["deleted"] == sorted(k for k, v in edits.items() if v is None)
        assert live["mode"] == ("staged" if staged else "working")
        if paired:
            assert result["base_revisions"] == settings["bases"]
            assert all(live["local_heads"][k] != rev for k, rev in settings["bases"].items())
        assert {p: digest(p) for p in original} == original
        verify_side(live["previous"], before, {})
        verify_side(live["proposed"], after, edits)
        node.expect(who, 200, count=2)
        if paired:
            # The new local commit is a valid Git object but has not been published.
            settings["bases"]["shipping"] = live["local_heads"]["shipping"]
            replace(config, settings)
            rejected = json.loads(
                command("review", "--workspace", private, "--live-topics", config, *options, "--json")
            )
            node.expect(who, 200)
            assert rejected["live_topics"] == {"status": "local_only", "reason": "different_base"}
            assert "live_topics_unavailable" in rejected["summary"]["gaps"]
            assert {p: digest(p) for p in original} == original
        return dict(
            case=label,
            ms=round(elapsed, 3),
            grant=len(grant),
            local=count,
            previous=len(before[1]),
            linked=len(after[1]),
            removed=len(live["deleted"]),
            unpublished_base_rejected=paired,
            full_rebuild_equal=True,
        )

    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        records = list(pool.map(run, range(len(cases))))
    return dict(trials=records, concurrency=len(cases), p95_ms=p95([r["ms"] for r in records]))


def publish(case):
    """Move one subscriber's line number and record a new signed head."""
    file = case.source.root / LISTENER
    file.write_text("# next release\n" + file.read_text())
    head = commit(file.parent, 1700000200)
    with organization.store(case.state, write=True) as db:
        organization.mutate(db, "queue", {"names": ["shipping"]})
    org_worker.cycle(case.state, case.source)
    assert case.send(["shipping"])["published"] == {"shipping": head}
    plan = deepcopy(case.plan)
    plan["version"] = 2
    plan["repositories"]["orders"]["reviewers"].append(actor("reviewer"))
    plan["repositories"]["shipping"]["revision"] = head
    return plan


def check_projection(snapshot, reference, who):
    assert snapshot["version"] == reference["version"]
    names = ACCESS[who]
    assert snapshot["repositories"] == {k: reference["repositories"][k] for k in names}
    assert snapshot["sites"] == [
        dict(row, tag=topic_projection.tag(snapshot["generation"], "topic:order.cancelled"))
        for row in reference["sites"]
        if row["path"].split("/")[0] in names
    ]


def release(node, case, version):
    data, _ = node.call("broad", 200)
    assert data["version"] == version
    sites = {r["path"]: r for r in data["sites"]}
    assert set(sites) == {PATH, LISTENER, "warehouse/release.py"}
    for path, site in sites.items():
        file = case.source.root / path
        assert site["digest"] == digest(file)
        assert site["tag"] == topic_projection.tag(data["generation"], "topic:order.cancelled")
        line = file.read_text().splitlines()[site["line"] - 1]
        assert ("broker.publish(" if path == PATH else "@broker.subscriber(") in line
        assert "order.cancelled" in line
        assert site["relation"] == ("publishes" if path == PATH else "consumes")
        name = path.split("/")[0]
        assert (
            data["repositories"][name]["revision"] == worktrees.describe(case.source.root / name)[1]["commit"]
        )
    return data


def load(nodes, server, references, rounds):
    """Read both active generations while separate workers renew each replica."""
    roles = ["broad", "pair", "single", "other", "broad", "ordinary", "partial", "pair"]
    ready = Barrier(len(roles) + 1, timeout=30)

    def read(i):
        who = roles[i]
        status = 200 if who in ("broad", "pair", "single") else 403
        times = []
        ready.wait()
        for step in range(rounds):
            j = (i + step) % len(nodes)
            row, elapsed = nodes[j].call(who, status)
            if status == 200:
                check_projection(row, references[j], who)
            times.append((status, elapsed))
        return times

    # Hold an actual changed publication between applying its rows and commit.
    # All reads of this replica must continue to see the prior release.
    written, finished = Event(), Event()
    apply = hub.apply

    def pause(*args):
        apply(*args)
        written.set()
        if not finished.wait(30):
            raise sqlite3.OperationalError("Read deadline")
        raise sqlite3.OperationalError("interrupt test sync")

    def pending():
        try:
            update(nodes[1], server, ["shipping"])
        except sqlite3.OperationalError as error:
            assert str(error) == "interrupt test sync"
        else:
            raise AssertionError("Uncommitted rows survived")

    with patch.object(hub, "apply", pause), ThreadPoolExecutor(max_workers=len(roles) + 1) as pool:
        writer = pool.submit(pending)
        try:
            assert written.wait(20)
            workers = [pool.submit(read, i) for i in range(len(roles))]
            ready.wait()
            refreshes = 0
            for _ in range(4):
                update(nodes[0], server, [])
                refreshes += 1
            rows = [pair for job in workers for pair in job.result()]
        finally:
            finished.set()
        writer.result()
    elapsed = [t for _, t in rows]
    return dict(
        clients=len(roles),
        refreshes=refreshes,
        reads_during_pending_change=len(rows) // 2,
        attempts=len(rows),
        status=dict(Counter(status for status, _ in rows)),
        p95_ms=round(p95(elapsed), 3),
        max_ms=round(max(elapsed), 3),
        timeouts=0,
        mixed_results=0,
    )


def interrupted(node, server):
    original = hub.apply

    def abort(*args):
        original(*args)
        raise sqlite3.OperationalError("interrupt test sync")

    with patch.object(hub, "apply", abort):
        try:
            update(node, server, ["shipping"])
        except sqlite3.OperationalError as exc:
            assert str(exc) == "interrupt test sync"
        else:
            raise AssertionError("Sync unexpectedly committed")


def recovery(case, node, dump, restore, recovered, expected):
    """Quiesced backup. Restore the publication store, operator directory, registry and audit."""
    with closing(hub.Store(case.server)) as store:
        manifest = store.manifest()
    dump()
    directory = case.home / "before.sqlite"
    registry = case.home / "decisions.sqlite"
    backup(case.state, directory)
    backup(node.state, registry)
    node.check_audit()
    log = node.audit.read_bytes()
    replacement = Node(case.home / "recovery")
    start = perf_counter()
    restore()
    with closing(hub.Store(recovered)) as store:
        assert store.manifest() == manifest
    out = replacement.root / "directory.sqlite"
    backup(directory, out)
    backup(registry, replacement.state)
    put(replacement.root / "audit.saved", log)
    assert (replacement.root / "audit.saved").read_bytes() == node.audit.read_bytes()
    with organization.store(out) as db:
        assert sorted(organization.repositories(db)) == sorted(case.names)
    with governance.store(replacement.state) as db:
        assert governance.current(db)["version"] == 2
        (decision,) = governance.history(db, 2, "orders")
        assert decision["stage"] == "in progress" and decision["actor"] == actor("reviewer")
        assert decision["bundle"] == expected["repositories"]["orders"]["publication"]
    update(replacement, recovered, case.names)
    with replacement.serve():
        got = release(replacement, case, 2)
        assert got["generation"] == expected["generation"] and got["repositories"] == expected["repositories"]
        replacement.call("other", 403)
        ms = (perf_counter() - start) * 1000
        check = replacement.check_audit()
    return dict(restore_ms=round(ms, 3), data_loss_s=0, audit=check)


def exercise(case, dump, restore, recovered, cli, rounds):
    case.send(case.names)
    first, second = [Node(case.home / name) for name in ("alpha", "beta")]
    nodes = (first, second)
    for node in nodes:
        update(node, case.server, case.names)
        governance.register(node.state, case.plan)
    with first.serve(), second.serve():
        old = release(first, case, 1)
        assert release(second, case, 1)["generation"] == old["generation"]
        comparisons = clients(case, nodes, cli)
        plan = publish(case)
        assert case.push.call_count == 4
        interrupted(first, case.server)
        check_projection(first.call("broad", 200)[0], old, "broad")
        durations = []
        for i, node in enumerate(nodes):
            start = perf_counter()
            update(node, case.server, ["shipping"])
            node.call("broad", 400)
            governance.register(node.state, plan)
            new = release(node, case, 2)
            durations.append(round((perf_counter() - start) * 1000, 3))
            assert new["generation"] != old["generation"]
            if i == 0:
                check_projection(second.call("broad", 200)[0], old, "broad")
                pressure = load(nodes, case.server, (new, old), rounds)
                alpha = new
            else:
                assert new["generation"] == alpha["generation"]
        first.rotation()
        first.issuer["revoked_jti"] = ["synthetic-broad"]
        replace(first.federation, first.issuer)
        first.call("broad", 403, verified=False)
        first.issuer.pop("revoked_jti")
        replace(first.federation, first.issuer)
        first.audit.chmod(0o644)
        try:
            first.call("broad", 503)
        finally:
            first.audit.chmod(0o600)
        first.call("broad", 200)
        # Fail a fresh request when the sync deadline has passed.
        with closing(sqlite3.connect(second.graph)) as db, db:
            db.execute("UPDATE metadata SET value='2001-01-01T00:00:00+00:00' WHERE key='hub_synced_at'")
        second.call("broad", 400)
        update(second, case.server, [])
        release(second, case, 2)
        body = dict(
            jsonrpc="2.0",
            method="record",
            params=dict(
                stage="in progress",
                evidence="synthetic restore control",
                repo="orders",
                version=2,
                bundle=new["repositories"]["orders"]["publication"],
                serial=0,
            ),
        )
        assert second.call("reviewer", 200, body=json.dumps(body).encode())[0] == {"saved": True}
        audits = [node.check_audit() for node in nodes]
    restored = recovery(case, second, dump, restore, recovered, new)
    checks = dict(
        responses=pressure["attempts"] >= 256 and pressure["p95_ms"] <= 2000,
        cli=comparisons["p95_ms"] <= 10000,
        sync=max(durations) <= 60000,
        restore=restored["restore_ms"] <= 120000,
    )
    return dict(
        developers=comparisons,
        load=pressure,
        sync_ms=durations,
        interruption_rolled_back=True,
        revoked_denied=True,
        key_rollover=True,
        stale_rejected=True,
        converged=True,
        audit=audits,
        recovery=restored,
        checks=checks,
        passed=all(checks.values()),
    )


def run(postgres, cli, rounds):
    case = Hybrid()
    try:
        case.setUp()
        with store_backup(case, postgres) as args:
            result = exercise(case, *args, cli, rounds)
        return dict(store="postgresql" if postgres else "sqlite", **result)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, help="Trusted installed CLI matching this checkout")
    parser.add_argument(
        "--postgres", action="store_true", help="Create an isolated postgres:16-alpine container"
    )
    parser.add_argument("--rounds", type=int, default=32)
    args = parser.parse_args()
    if not __debug__ or not 1 <= args.rounds <= 128:
        parser.error("Use enabled assertions and 1–128 rounds")
    cli = [args.cli.resolve(strict=True)] if args.cli else [sys.executable, "-m", "contextvoyage"]
    print(json.dumps(run(args.postgres, cli, args.rounds), indent=2))
