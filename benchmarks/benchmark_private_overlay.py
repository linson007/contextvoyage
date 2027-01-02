"""Feasibility only. Reconcile exact static topic facts in a synthetic, isolated pilot.

The lab has a separate grant to a complete projection of visible topic edges.
The normal portal export does not contain that projection. Nothing here enables
a production endpoint, uploads private fields, or changes saved databases.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from contextvoyage import change_review, dashboard_views, engine, evidence, governance, hub, web, worktrees
from tests.test_enterprise_transfer import Hybrid
from tests.test_hub import commit

PATH = "orders/api.py"
LISTENER = "shipping/listener.py"
EXTRA = "shipping/next.py"
LIMIT = 200


@dataclass(frozen=True)
class Projection:
    generation: str
    expires: datetime
    revisions: dict
    publications: dict
    files: dict
    facts: frozenset
    complete: bool


def project(replica, plan, granted):
    # Only the operator reads the registry. No caller-provided scope or local path parameters.
    if not granted or set(granted) - plan["repositories"].keys():
        return None
    with governance.snapshot(replica, granted) as db:
        revisions = {k: plan["repositories"][k]["revision"] for k in granted}
        status = dashboard_views.freshness(db)
        synced = governance.instant(status["synced"])
        expires = synced + timedelta(seconds=plan["max_sync_age_seconds"])
        actual = {
            row["name"]: row["revision"]
            for row in status["repositories"]
            if row["status"] == "indexed" and not row["uncertain"]
        }
        published = {name: digest for name, digest in governance.bundles(db, plan).items() if name in granted}
        files = dict(db.execute("SELECT path,digest FROM files WHERE error IS NULL"))
        facts = frozenset(
            db.execute("""SELECT path,line,rel,dst,digest FROM edges JOIN files USING(path)
             WHERE rel IN ('publishes','consumes')""")
        )
        ok = (
            published.keys() == revisions.keys()
            and actual == revisions
            and status["environment"] == plan["environment"]
            and synced <= datetime.now(timezone.utc) < expires
            and not db.execute("SELECT 1 FROM files WHERE error IS NOT NULL LIMIT 1").fetchone()
            and len(facts) <= LIMIT
        )
        return Projection(evidence.token(db), expires, revisions, published, files, facts, ok)


def subscribers(rows):
    endpoints = {target for _, _, role, target, _ in rows if role == "publishes"}
    return sorted(
        (file, line, target, digest)
        for file, line, rel, target, digest in rows
        if rel == "consumes" and target in endpoints
    )


def reconcile(saved, root, projection, current, *, identities, staged=False):
    """current is the newly authorized projection. Never return a stale projection on fallback."""

    def separate(reason):
        return dict(mode="separate", reason=reason)

    if not current or not projection or not current.generation or projection != current:
        return separate("refresh_authorization")
    if not current.complete or len(current.facts) > LIMIT or datetime.now(timezone.utc) >= current.expires:
        return separate("partial")
    if not all(row[3].startswith("topic:") for row in current.facts):
        return separate("unsupported")
    groups = worktrees.load(saved)
    if not groups or set(groups) != set(identities) or set(groups) - current.revisions.keys():
        return separate("ambiguous_identity")
    for name, group in groups.items():
        if group["active"] != name or group["id"] != identities[name] or set(group["members"]) != {name}:
            return separate("ambiguous_identity")
        identity, live = worktrees.describe(root / name)
        if (
            identity != group["id"]
            or not live["primary"]
            or live["branch"] != group["members"][name]["branch"]
        ):
            return separate("checkout_moved")
    args = SimpleNamespace(file=None, repo=None, base=None, staged=staged)
    paths, heads, skipped = change_review.select(saved, root, args)
    if skipped or any(current.revisions.get(name) != head for name, head in heads.items()):
        return separate("base_unproved")
    previous = set(projection.facts)
    proposal = previous.copy()
    removed = []
    for path, (checkout, filename, revision) in paths.items():
        repo = path.partition("/")[0]
        if (
            not path.endswith(".py")
            or checkout != root / repo
            or path != repo + "/" + filename
            or projection.revisions.get(repo) != revision
        ):
            return separate("ambiguous_identity")
        before = change_review.tracked(checkout, filename, revision)
        identity = hashlib.sha256(before).hexdigest() if before is not None else None
        if identity != projection.files.get(path):
            return separate("digest_mismatch")
        body = change_review.tracked(checkout, filename) if staged else change_review.working_file(root, path)
        proposal = {fact for fact in proposal if fact[0] != path}
        if body is None:
            if identity is None:
                return separate("missing_identity")
            removed.append(path)
            continue
        parsed = engine.parse_file(path, body)
        if parsed.error:
            return separate("parse_error")
        fingerprint = hashlib.sha256(body).hexdigest()
        for _, role, target, line in parsed.edges:
            if role in {"publishes", "consumes"}:
                if not target.startswith("topic:"):
                    return separate("unsupported")
                proposal.add((path, line, role, target, fingerprint))
    if len(proposal) > LIMIT or datetime.now(timezone.utc) >= current.expires:
        return separate("partial")
    for group in (previous, proposal):
        publishers = [topic for _, _, role, topic, _ in group if role == "publishes"]
        if len(publishers) != len(set(publishers)):
            return separate("ambiguous_publisher")
    return dict(
        mode="staged" if staged else "working",
        prior=subscribers(previous),
        current=subscribers(proposal),
        deleted=sorted(removed),
        facts=sorted(proposal),
    )


def oracle(root):
    """Completely rebuild the authorized sources and ask SQLite for connected consumers."""
    with closing(sqlite3.connect(":memory:")) as db:
        assert not engine.index(db, root)["errors"]
        facts = sorted(
            db.execute("""SELECT path,line,rel,dst,digest FROM edges JOIN files USING(path)
             WHERE rel IN ('publishes','consumes')""")
        )
        sites = sorted(
            db.execute("""SELECT DISTINCT c.path,c.line,c.dst,f.digest FROM edges c
            JOIN edges p ON p.dst=c.dst AND p.rel='publishes'
            JOIN files f ON f.path=c.path WHERE c.rel='consumes'""")
        )
        return facts, sites


def pilot(case):
    case.send(case.names)
    replica = case.home / "replica.sqlite"
    with closing(hub.Store(case.server)) as store:
        hub.sync(store, replica)
    broad = project(replica, case.plan, case.names)
    narrow = project(replica, case.plan, case.names[:2])
    assert broad.generation != narrow.generation and "warehouse" not in repr(narrow)
    base = case.source.root
    topic = "order.cancelled"
    private = "local.never_uploaded"
    old = (base / PATH).read_text()
    old_sub = (base / LISTENER).read_text()
    proposed = old.replace(topic, private)
    new_sub = old_sub.replace(topic, private)
    reports = []
    for label, grant, checked, edits, stage in (
        ("one checkout", case.names, 1, {PATH: old + "# formatting\n"}, False),
        ("narrow grant", case.names[:2], 1, {PATH: old + "# formatting\n"}, False),
        ("publisher removed", case.names, 1, {PATH: None}, False),
        ("publisher renamed", case.names, 2, {PATH: proposed}, False),
        ("renamed plus subscriber", case.names, 2, {PATH: proposed, LISTENER: new_sub}, False),
        ("untracked replacement", case.names, 2, {LISTENER: None, EXTRA: old_sub}, False),
        ("staged against dirty tree", case.names, 2, {PATH: proposed, EXTRA: new_sub}, True),
    ):
        source = case.home / label
        full = case.home / (label + " fresh")
        for repo in grant:
            shutil.copytree(base / repo, full / repo)
        for repo in grant[:checked]:
            shutil.copytree(base / repo, source / repo)
        # Pin the exact local checkouts selected for this pilot. A matching folder name is insufficient.
        identities = {name: worktrees.describe(source / name)[0] for name in grant[:checked]}
        ws = web.Workspace(case.home / (label + " ws"), demo=False)
        key = ws.run("add", value=str(source))["key"]
        prior = oracle(full)[1]
        for name, body in edits.items():
            for directory in (source, full):
                if body is None:
                    (directory / name).unlink()
                else:
                    (directory / name).write_text(body)
            if stage:
                repo, filename = name.split("/", 1)
                change_review.git_bytes(source / repo, "add", "--", filename)
                (source / name).write_text("# unrelated unstaged change\n")
        current = project(replica, case.plan, grant)
        with closing(sqlite3.connect(ws.home / (key + ".sqlite"))) as db:
            answer = reconcile(
                db, source, current, project(replica, case.plan, grant), identities=identities, staged=stage
            )
        expected, sites = oracle(full)
        assert answer["mode"] == ("staged" if stage else "working"), (label, answer)
        assert prior == answer["prior"] and sites == answer["current"] and answer["facts"] == expected, label
        assert answer["deleted"] == sorted(k for k, v in edits.items() if v is None)
        if "warehouse" not in grant:
            assert "warehouse" not in str(answer)
        reports.append(
            dict(
                case=label,
                mode=answer["mode"],
                prior=len(prior),
                current=len(sites),
                tombstones=len(answer["deleted"]),
                full_rebuild_equal=True,
            )
        )
    controls = {}
    with closing(sqlite3.connect(ws.home / (key + ".sqlite"))) as db:

        def check(label, first, now, expected, mapping=identities):
            result = reconcile(db, source, first, now, identities=mapping)
            assert result == {"mode": "separate", "reason": expected}, (label, result)
            controls[label] = expected

        check("revoked", broad, None, "refresh_authorization")
        check("scope reduced", broad, narrow, "refresh_authorization")
        check("generation moved", broad, replace(broad, generation="changed"), "refresh_authorization")
        check("publication replaced", broad, replace(broad, publications={}), "refresh_authorization")
        check("unmapped checkout", broad, broad, "ambiguous_identity", {})
        check(
            "namesake checkout",
            broad,
            broad,
            "ambiguous_identity",
            {**identities, "orders": identities["shipping"]},
        )
        stale_copy = case.home / "lagging.sqlite"
        with (
            closing(sqlite3.connect(replica)) as original,
            closing(sqlite3.connect(stale_copy)) as lagged,
            lagged,
        ):
            original.backup(lagged)
            lagged.execute("UPDATE metadata SET value='2020-01-01T00:00:00+00:00' WHERE key='hub_synced_at'")
        stale_copy.chmod(0o600)
        stale = project(stale_copy, case.plan, case.names)
        check("lagging replica", stale, stale, "partial")
        incompatible = project(replica, dict(case.plan, environment="another"), case.names)
        check("different environment", incompatible, incompatible, "partial")
        moved = dict(case.plan, repositories={**case.plan["repositories"], "orders": dict(revision="f" * 40)})
        divergent = project(replica, moved, case.names)
        check("unpublished revision", divergent, divergent, "partial")
        fanout = replace(
            broad, facts=frozenset((LISTENER, i, "consumes", "topic:t", "a" * 64) for i in range(LIMIT + 1))
        )
        check("fanout", fanout, fanout, "partial")
        bad = replace(broad, files={**broad.files, PATH: "0" * 64})
        check("wrong path identity", bad, bad, "digest_mismatch")
        (source / PATH).write_text("def invalid(")
        check("parse failed", broad, broad, "parse_error")
        (source / PATH).write_text(old)
        (source / EXTRA).write_text(old)
        check("duplicate publisher", broad, broad, "ambiguous_publisher")
        branch = worktrees.describe(source / "orders")[1]["branch"]
        change_review.git_bytes(source / "orders", "checkout", "-q", "-b", "alternate")
        check("same commit on a different branch", broad, broad, "checkout_moved")
        change_review.git_bytes(source / "orders", "checkout", "-q", branch)
        commit(source / "orders", 1700000800)
        check("diverged checkout", broad, broad, "base_unproved")
    assert case.push.call_count == 3
    assert private not in repr(broad) and private not in repr(project(replica, case.plan, case.names))
    return dict(
        production_overlay=False,
        publications_before_private_edits=3,
        subsequent_publications=0,
        matched=reports,
        separate_views=controls,
    )


def run():
    case = Hybrid()
    try:
        case.setUp()
        return pilot(case)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
