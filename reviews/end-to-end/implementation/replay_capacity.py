"""Size disposable local indexes, signed publication history and two independently built replicas."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contextvoyage import governance, graph, hub, org_worker
from contextvoyage import organization as org
from tests.test_enterprise_transfer import Hybrid
from tests.test_hub import commit


def database(path, names=None):
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        free = db.execute("PRAGMA freelist_count").fetchone()[0]
        page = db.execute("PRAGMA page_size").fetchone()[0]
        info = {"bytes": pages * page, "free_bytes": free * page}
        if names == ():
            return info["bytes"]
        if names is None:
            count, size = db.execute("SELECT count(*),sum(length(body)) FROM hub_revisions").fetchone()
            info.update(revisions=count, revision_bytes=size)
        else:
            assert {r[0].split("/")[0] for r in db.execute("SELECT path FROM files")} == set(names)
            result = graph.run(db, "impact_summary", paths=["orders/api.py"])
            target = sorted(names[1:])
            assert sorted(g["service"] for g in result["groups"]) == target
            files = db.execute("SELECT count(*) FROM files").fetchone()[0]
            chunks = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
            info.update(files=files, consumers=target, chunks=chunks)
    assert path.stat().st_size == info["bytes"]
    return info


def local(cli, case, names):
    home = case.home / ("private" + str(len(names)))
    home.mkdir(mode=0o700)
    args = [part for name in names for part in ("--only", name)]
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "config"),
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "PYTHONNOUSERSITE": "1",
        "LANG": "en_US.UTF-8",
    }
    subprocess.run(
        [cli, "init", "--yes", "--client", "none", *args, "--home", home],
        text=True,
        cwd=case.source.root,
        env=env,
        check=True,
        timeout=240,
        capture_output=True,
    )
    (index,) = home.glob("*.sqlite")
    return database(index, names)


def measure(case, cli, n):
    names = case.names
    root = case.source.root
    replicas = [case.home / "a.sqlite", case.home / "b.sqlite"]
    for name in names:
        for i in range(n):
            path = root / name / f"bill_{i:04d}.py"
            path.write_text(
                f"def rate_{name}_{i}(n):\n    return n * 1\n\ndef total_{name}_{i}(n):\n    return rate_{name}_{i}(n)\n"
            )
        commit(root / name, 1700000200)
    checkouts = [local(cli, case, names[:count]) for count in range(1, 4)]

    def publish(changed, version):
        with org.store(case.state, write=True) as db:
            org.mutate(db, "queue", {"names": changed})
        org_worker.cycle(case.state, case.source)
        before = case.push.call_count
        accepted = case.send(changed)["published"]
        assert set(accepted) == set(changed)
        case.plan["version"] = version
        for name, revision in accepted.items():
            case.plan["repositories"][name]["revision"] = revision
        case.plan["head"] = case.plan["repositories"]["orders"]["revision"]
        governance.register(case.policy, case.plan)
        sent = [len(m.args[1]) for m in case.push.call_args_list[before:]]
        assert len(sent) == len(changed)
        stores = []
        for path in replicas:
            with closing(hub.Store(case.server)) as store:
                reply = hub.sync(store, path)
            assert sorted(reply["applied"]) == sorted(changed) and not reply["rejected"]
            stores.append(database(path, names))
        assert stores[0]["files"] == stores[1]["files"] == checkouts[2]["files"]
        work = org_worker.cache(case.state)
        caches = list(work.glob("*/index.sqlite"))
        assert len(caches) == 3
        worker = {
            "directory": database(case.state, ()),
            "graph": database(org.graph_path(case.state), ()),
            "store": database(work / "store.sqlite", ()),
            "builders": sum(database(f, ()) for f in caches),
        }
        return {
            "hub": database(case.server),
            "replicas": stores,
            "signed_bytes": sent,
            "policy": database(case.policy, ()),
            "publisher": worker,
        }

    releases = [publish(names, 1)]
    # One byte in an otherwise unchanged repository. A new signed publication per commit.
    target = root / "shipping" / "bill_0000.py"
    for i in range(2, 6):
        raw = target.read_bytes()
        target.write_bytes(raw.replace(f"* {i - 1}\n".encode(), f"* {i}\n".encode()))
        assert (
            len(raw) == target.stat().st_size and sum(x != y for x, y in zip(raw, target.read_bytes())) == 1
        )
        commit(target.parent, 1700000200 + i)
        releases.append(publish(["shipping"], i))
    return {"added_files_per_checkout": n, "private": checkouts, "releases": releases}


def examine(cli, n):
    case = Hybrid()
    try:
        case.setUp()
        return measure(case, cli, n)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path, help="Absolute path to a trusted installed candidate")
    args = parser.parse_args()
    print(json.dumps([examine(args.cli.resolve(), n) for n in (100, 1000)], indent=2))
