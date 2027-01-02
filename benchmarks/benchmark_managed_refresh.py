"""Time real project init and refresh processes on four disposable Git checkouts.

The current and previous trusted sources each own a private managed index.
Every step verifies the caller, content hashes and checkout scope outside the
timed interval. The final comparison includes the retained source and history.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter

from benchmarks.benchmark_refresh import compare_rows, verify

ROOT = Path(__file__).resolve().parents[1]


def measure(base, previous, files, repeats):
    root = base / "projects"
    homes = {name: base / name for name in ("baseline", "candidate", "fresh")}
    for directory in homes.values():
        directory.mkdir(mode=0o700)
    env = dict(
        HOME=str(base),
        XDG_CONFIG_HOME=str(base / "config"),
        PATH=os.environ["PATH"],
        LANG="en_US.UTF-8",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        PYTHONHASHSEED="0",
    )
    for i in range(4):
        (root / f"app{i}").mkdir(parents=True)

    def unit(i):
        return f"app{i % 4}/unit{i}.py"

    def write(i, version):
        body = f"def rate_{i}(n):\n    return n * {version}\n\ndef bill_{i}(n):\n    return rate_{i}(n)\n"
        (root / unit(i)).write_text(body)
        return hashlib.sha256(body.encode()).hexdigest()

    expected = {unit(i): write(i, 1) for i in range(files)}
    for repo in root.iterdir():
        for args in (
            ["init", "-q", "-b", "main"],
            ["add", "--", "."],
            [
                "-c",
                "user.name=Sample",
                "-c",
                "user.email=test@example.org",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Prices",
            ],
        ):
            subprocess.run(["git", *args], cwd=repo, env=env, timeout=120, check=True)

    def run(arm, action):
        tree = previous if arm == "baseline" else ROOT

        def invoke(*args):
            result = subprocess.run(
                [sys.executable, str(tree / "engine.py"), *args, "--home", homes[arm]],
                cwd=root,
                env=env,
                timeout=1800,
                text=True,
                capture_output=True,
            )
            if result.returncode:
                raise RuntimeError((arm, action, args[0], result.returncode, result.stderr[-250:]))
            return result.stdout

        command = {
            "init": ["init", "--client", "none", "--yes"],
            "unchanged": ["refresh"],
            "edit": ["refresh"],
            "selected": ["refresh", "--repo", "app0"],
            "catchup": ["refresh"],
        }[action]
        start = perf_counter()
        invoke(*command)
        ms = round(1000 * (perf_counter() - start), 3)
        print(arm, action, ms, file=sys.stderr, flush=True)
        (path,) = homes[arm].glob("*.sqlite")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            actual = dict(db.execute("SELECT path,digest FROM files WHERE error IS NULL"))
            assert actual == expected, (arm, action, "unintended file change")
            assert db.execute("SELECT count(*) FROM history").fetchone() == (files,)
            meta = dict(db.execute("SELECT key,value FROM metadata"))
            times = json.loads(meta["checkout_times"])
            assert set(times) == {f"app{i}" for i in range(4)}
            assert (times["app0"] != times["app3"]) == (action == "selected")
        answer = json.loads(invoke("explore", "Who calls rate_0?", "--workspace", str(root)))
        assert answer["analysis"]["working_tree"] == "cited_files_checked"
        assert [(row["path"], row["line"], row["digest"]) for row in answer["evidence"]] == [
            (unit(0), 5, expected[unit(0)])
        ]
        return dict(ms=ms, bytes=path.stat().st_size, caller=unit(0) + ":5", files=len(actual))

    results = dict(files=files, checkouts=4, repeats=repeats, steps=[])
    version = 1
    held = None
    for i, action in enumerate(["init"] + ["unchanged", "edit", "selected", "catchup"] * repeats):
        if action in ("edit", "selected"):
            version += 1
            expected[unit(0)] = write(0, version)
        if action == "selected":
            held = write(3, version)
            assert held != expected[unit(3)]
        if action == "catchup":
            expected[unit(3)] = held
        # Switch the first arm on every successive repeat of each action.
        arms = ["baseline", "candidate"]
        if i and ((i - 1) // 4 + i) % 2:
            arms.reverse()
        results["steps"].append(dict(action=action, **{arm: run(arm, action) for arm in arms}))
    results["fresh"] = run("fresh", "init")
    # Snapshot the three closed, private databases in the runner's own temporary folder.
    for arm, home in homes.items():
        (path,) = home.glob("*.sqlite")
        with (
            closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db,
            closing(sqlite3.connect(base / (arm + ".sqlite"))) as copy,
        ):
            db.backup(copy)
    equal = verify(base)
    with closing(sqlite3.connect(base / "fresh.sqlite")) as db:
        for arm in ("baseline", "candidate"):
            db.execute("ATTACH DATABASE ? AS peer", (str(base / (arm + ".sqlite")),))
            equal["history"] = compare_rows(
                db, arm, "history", "SELECT * FROM {schema}.history ORDER BY 1,2,3,4"
            )
            db.execute("DETACH DATABASE peer")
    results.update(equal_rows=equal, every_digest_checked=True, selective_refresh_isolated=True)
    results["median_ms"] = {}
    for action in ("unchanged", "edit", "selected", "catchup"):
        rows = [r for r in results["steps"] if r["action"] == action]
        metrics = {arm: statistics.median(r[arm]["ms"] for r in rows) for arm in ("baseline", "candidate")}
        metrics["reduction_percent"] = round(100 * (1 - metrics["candidate"] / metrics["baseline"]), 2)
        results["median_ms"][action] = metrics
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True, help="Trusted previous source checkout")
    parser.add_argument("--files", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not __debug__ or args.files < 4 * 128 or args.repeats < 1:
        parser.error("Use at least 512 files, a positive repeat count, and Python assertions.")
    if not all(
        (args.baseline / file).is_file()
        for file in ("contextvoyage/engine.py", "engine.py", "pyproject.toml")
    ):
        parser.error("Supply the previous version sources including engine.py and pyproject.toml.")
    with tempfile.TemporaryDirectory() as tmp:
        print(
            json.dumps(
                measure(Path(tmp).resolve(), args.baseline.resolve(), args.files, args.repeats), indent=2
            )
        )
