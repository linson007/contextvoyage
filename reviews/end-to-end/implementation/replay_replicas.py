"""Read the Commerce release on two replicas while one applies a signed publication."""

import json
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import copy, deepcopy
from hashlib import sha256
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contextvoyage import governance, hub, org_worker, published_review
from contextvoyage import organization as org
from tests.test_enterprise_transfer import Hybrid
from tests.test_governance import READ, application, request
from tests.test_hub import commit

ACCESS = {"lead": ["orders", "shipping", "warehouse"], "pair": ["orders", "shipping"], "orders": ["orders"]}
SOURCES = {"shipping": "shipping/listener.py", "warehouse": "warehouse/release.py"}
DOWNLOAD = "published_evidence"


def sync(case, app, expected):
    with closing(hub.Store(case.server)) as store:
        result = hub.sync(store, app.paths[0])
    assert sorted(result["applied"]) == sorted(expected)
    assert not result["rejected"] and not result["removed"] and not result["pending"]


def interrupt_replication(case, app, changed):
    # Exercise rollback after changing real database rows, before committing.
    apply = hub.apply

    def interrupted(db, header, rows):
        apply(db, header, rows)
        raise sqlite3.OperationalError("simulated sync interruption")

    with patch.object(hub, "apply", interrupted):
        try:
            sync(case, app, [changed])
        except sqlite3.OperationalError as exc:
            assert str(exc) == "simulated sync interruption"
        else:
            raise AssertionError("The interrupted sync was committed")


def publish(case, plan, name, body):
    checkout = case.source.root
    (checkout / SOURCES[name]).write_text(body)
    next_plan = deepcopy(plan)
    next_plan["version"] += 1
    revision = commit(checkout / name, 1700000130 + next_plan["version"])
    with org.store(case.state, write=True) as db:
        org.mutate(db, "queue", {"names": [name]})
    org_worker.cycle(case.state, case.source)
    assert case.send([name])["published"] == {name: revision}
    next_plan["repositories"][name]["revision"] = revision
    return next_plan


def expected_sites(root):
    sites = {}
    for name, path in SOURCES.items():
        raw = (root / path).read_bytes()
        for n, line in enumerate(raw.decode().splitlines(), 1):
            if line == '@broker.subscriber("order.cancelled")':
                sites[name] = (path, n, sha256(raw).hexdigest())
    return sites


def run(case):
    auth = case.home / "test-issuer"
    auth.mkdir()
    app, sign, _ = application(auth)
    _, policy, audit = app.paths
    issuer = json.loads(app.federation.read_text())
    issuer["subjects"].update(ACCESS)
    app.federation.write_text(json.dumps(issuer))
    app.review_state = case.policy
    app.review_evidence = True
    app.paths = (case.home / "a.sqlite", policy, audit)
    lag = copy(app)
    lag.paths = (case.home / "b.sqlite", policy, audit)
    tokens = {name: sign(name, READ) for name in (*ACCESS, "shipping")}
    plan = case.plan
    case.send(case.names)
    governance.register(case.policy, plan)
    sync(case, app, case.names)
    sync(case, lag, case.names)
    expected = Counter()

    def accept(who, action, response, code):
        status, data = response
        assert status == code, (who, action, status, code)
        expected[(action, {200: "ok", 400: "error", 403: "denied"}[code])] += 1
        if code != 200:
            assert data == {"error": "Review unavailable"}
        else:
            assert all(s not in json.dumps(data) for s in set(case.names) - set(ACCESS[who]))
        return data

    def pin(peer, who, mismatch=()):
        data = accept(who, "registry", request(peer, tokens[who]), 200)
        rows = {r["name"]: r["status"] for r in data["repositories"]}
        assert rows == {
            name: ("revision_mismatch" if name in mismatch else "indexed") for name in ACCESS[who]
        }, rows
        return {"version": data["version"], "generation": data["evidence_generation"]}

    def check(who, query, response, code=200):
        data = accept(who, DOWNLOAD, response, code)
        if code != 200:
            return
        assert sha256(data["document"].encode()).hexdigest() == data["sha256"]
        item = json.loads(data["document"])
        assert (
            item["version"] == plan["version"] == query["version"]
            and item["generation"] == query["generation"]
        )
        assert {k: v["revision"] for k, v in item["repositories"].items()} == {
            n: plan["repositories"][n]["revision"] for n in ACCESS[who]
        }
        got = [
            (g["service"], site["path"], site["line"], site["digest"])
            for g in item["groups"]
            for site in g["citations"]
        ]
        wanted = [(name, *sites[name]) for name in ACCESS[who] if name in sites]
        assert not item["gaps"] and sorted(got) == sorted(wanted), (who, got, wanted)

    def download(peer, who, query, code=200):
        check(who, query, request(peer, tokens[who], DOWNLOAD, query), code)

    root = case.source.root
    files = {n: (root / f).read_text() for n, f in SOURCES.items()}
    sites = expected_sites(root)
    rounds = []
    order = list(ACCESS) * 3
    for changed, body in [
        ("warehouse", "# release two\n" + files["warehouse"]),
        ("warehouse", files["warehouse"].replace("order.cancelled", "order.closed")),
        ("shipping", "# note\n# release four\n" + files["shipping"]),
        ("warehouse", "# release five\n\n" + files["warehouse"]),
    ]:
        old = {who: pin(lag, who) for who in ACCESS}
        assert len({q["generation"] for q in old.values()}) == 3
        for who in ACCESS:
            assert old[who] == pin(app, who)
            download(app, who, old[who])
        next_plan = publish(case, plan, changed, body)
        interrupt_replication(case, app, changed)
        for who in ACCESS:
            assert pin(app, who) == old[who]
            download(app, who, old[who])
        # A barrier establishes that every request is authorized and already
        # holding its SQLite snapshot. No visibility or query logic is stubbed.
        entered = Barrier(len(order) + 1, timeout=12)
        released = Event()
        export = published_review.export

        def hold(*args, entered=entered, released=released, export=export, **kwargs):
            entered.wait()
            assert released.wait(timeout=12)
            return export(*args, **kwargs)

        with (
            patch.object(published_review, "export", hold),
            ThreadPoolExecutor(max_workers=len(order)) as readers,
        ):
            work = [readers.submit(request, app, tokens[who], DOWNLOAD, old[who]) for who in order]
            try:
                entered.wait()
                sync(case, app, [changed])
            finally:
                released.set()
            for who, ticket in zip(order, work):
                check(who, old[who], ticket.result())
        for who, allowed in ACCESS.items():
            download(app, who, old[who], 400)
            # B still has both old pins and can still issue that earlier release.
            download(lag, who, old[who])
            refreshed = pin(app, who, [changed])
            assert refreshed["generation"] != old[who]["generation"]
            download(app, who, refreshed, 400 if changed in allowed else 200)
        before = {name: v[1] for name, v in sites.items()}
        plan = next_plan
        sites = expected_sites(root)
        governance.register(case.policy, plan)
        for who, allowed in ACCESS.items():
            download(lag, who, old[who], 400)
            fresh = pin(app, who)
            download(app, who, fresh)
            download(lag, who, fresh, 400)
            stale = pin(lag, who, [changed])
            download(lag, who, stale, 400 if changed in allowed else 200)
        sync(case, lag, [changed])
        for who in ACCESS:
            fresh = pin(app, who)
            assert pin(lag, who) == fresh
            download(lag, who, fresh)
        lead = pin(app, "lead")
        download(lag, "orders", lead, 400)
        download(app, "shipping", lead, 403)
        rounds.append(
            {
                "version": plan["version"],
                "changed": changed,
                "prior_lines": before,
                "current_lines": {name: v[1] for name, v in sites.items()},
                "overlapping": len(work),
                "lagging_replica_prior_views": 3,
                "rolled_back_views": 3,
                "replicas_agree": True,
            }
        )
    rows = [json.loads(line) for line in audit.read_text().splitlines()]
    assert Counter((r["action"], r["outcome"]) for r in rows) == expected
    assert not any(
        secret in audit.read_text() for secret in (*tokens.values(), *SOURCES.values(), "order.cancelled")
    )
    assert case.push.call_count == len(case.names) + len(rounds)
    return {
        "replicas": 2,
        "publications": case.push.call_count,
        "rounds": rounds,
        "audited": len(rows),
        "outcomes": {f"{a}_{result}": n for (a, result), n in sorted(expected.items())},
        "checked_inflight": sum(r["overlapping"] for r in rounds),
        "mixed_answers": 0,
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    case = Hybrid()
    try:
        case.setUp()
        print(json.dumps(run(case), indent=2))
    finally:
        case.doCleanups()
