"""Alternate two trusted local checkouts on identical edits, then check a fresh build.

The worker measures indexing only, excluding fixture generation, interpreter
startup and validation. Run it in a disposable folder with room for three indexes.
No existing database is opened or modified. The baseline must be trusted code.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path


def measure(directory, name, count, retained, *, cold=False):
    from contextvoyage import engine, graph

    database = directory / (name + ".sqlite")
    if cold and database.exists():
        raise ValueError("Cold builds require an unused database")
    stop = threading.Event()
    peak = 0

    def sample():
        nonlocal peak
        while not stop.is_set():
            sizes = []
            for file in directory.glob(database.name + "-*"):
                try:
                    sizes.append(file.stat().st_size)
                except FileNotFoundError:
                    pass
            peak = max(peak, sum(sizes))
            stop.wait(0.01)

    with closing(sqlite3.connect(database)) as db:
        observer = threading.Thread(target=sample)
        if not cold:
            observer.start()
        options = {} if cold or name == "baseline" else {"timings": True}
        try:
            cpu = time.process_time()
            start = time.perf_counter()
            report = engine.index(db, directory / "src", code=retained, **options)
            ms = (time.perf_counter() - start) * 1000
            cpu_ms = (time.process_time() - cpu) * 1000
        finally:
            if not cold:
                stop.set()
                observer.join()
        assert not report["errors"] and report["reindexed"] == count and not report["removed"], report
        answer = graph.run(db, "contextvoyage_explore", query="Who calls fee_0?")
        sites = [(e["path"], e["line"], e["digest"], e["relation"]) for e in answer["evidence"]]
        file = directory / "src/app0/unit0.py"
        expected = hashlib.sha256(file.read_bytes()).hexdigest()
        assert any((p, n, d) == ("app0/unit0.py", 6, expected) for p, n, d, _ in sites), sites
        if cold:
            return dict(
                ms=round(ms, 3),
                cpu_ms=round(cpu_ms, 3),
                bytes=database.stat().st_size,
                reindexed=count,
                sites=sites,
                edges=db.execute("SELECT count(*) FROM edges").fetchone()[0],
            )
        return dict(
            ms=round(ms, 3),
            cpu_ms=round(cpu_ms, 3),
            stages=report.get("timings_ms"),
            sampled_journal_bytes=peak,
            bytes=database.stat().st_size,
            reindexed=count,
            sites=sites,
        )


def verify(directory):
    # Compare actual facts, including multiplicity. Avoid loading both indexes into memory.
    counts = {}
    with closing(sqlite3.connect(directory / "fresh.sqlite")) as db:
        for arm in ("candidate", "baseline"):
            db.execute("ATTACH DATABASE ? AS peer", (str(directory / (arm + ".sqlite")),))
            for table in ("files", "bindings", "edges", "excerpts", "flows", "regions", "words", "concepts"):
                columns = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
                order = ",".join(columns)
                sql = f"SELECT * FROM {{schema}}.{table} ORDER BY {order}"
                counts[table] = compare_rows(db, arm, table, sql)
            if db.execute("SELECT 1 FROM chunks UNION ALL SELECT 1 FROM peer.chunks LIMIT 1").fetchone():
                # Row IDs can change on an edit. Compare the visible source attached to each key.
                sql = (
                    "SELECT path, start, header, body FROM {schema}.chunks AS c "
                    "LEFT JOIN {schema}.code_search AS s ON s.rowid=c.id ORDER BY path, start"
                )
                counts["source_chunks"] = compare_rows(db, arm, "source_chunks", sql)
                assert counts["source_chunks"] == db.execute("SELECT count(*) FROM code_search").fetchone()[0]
                assert (
                    counts["source_chunks"]
                    == db.execute("SELECT count(*) FROM peer.code_search").fetchone()[0]
                )
            db.execute("DETACH DATABASE peer")
    return counts


def compare_rows(db, arm, label, sql):
    a = db.execute(sql.format(schema="main"))
    b = db.execute(sql.format(schema="peer"))
    seen = 0
    while True:
        left, right = a.fetchmany(4096), b.fetchmany(4096)
        if left != right:
            raise AssertionError((arm, label, seen))
        if not left:
            return seen
        seen += len(left)


def compare(root, baseline, files, repeats, retained, *, cold=False):
    candidate = Path(__file__).resolve().parents[1]
    data = dict(files=files, folders=25, repeats=repeats, retained=retained, steps=[])
    for i in range(25):
        (root / f"src/app{i}").mkdir(parents=True)

    def write(count, version):
        for i in range(count):
            (root / f"src/app{i % 25}/unit{i}.py").write_text(
                f'def fee_{i}(price):\n    """Calculate purchase fee for product {i}."""\n'
                f"    return price * {version}\n\ndef buy_{i}(price):\n    return fee_{i}(price)\n"
            )

    def run(arm, count, *, trial=0):
        env = dict(
            os.environ, PYTHONHASHSEED="0", PYTHONPATH=str(baseline if arm == "baseline" else candidate)
        )
        result = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--cold-worker" if cold else "--worker",
                    str(root),
                    f"{arm}-{trial}" if cold else arm,
                    str(count),
                    str(int(retained)),
                ],
                env=env,
                cwd=root,
                text=True,
            )
        )
        print(f"{arm} × {count} · {result['ms']} ms · {result['cpu_ms']} ms CPU", file=sys.stderr, flush=True)
        return result

    version = 1
    write(files, version)
    if cold:
        # Blank DB each time. Do not flush filesystem caches or perturb the host.
        # The first pair runs baseline first. Reverse the order on alternate pairs.
        data.update(fresh_databases=True, instrumented=False)
        for trial in range(1, repeats + 1):
            arms = ["baseline", "candidate"]
            if not trial % 2:
                arms.reverse()
            row = {arm: run(arm, files, trial=trial) for arm in arms}
            for key in ("sites", "reindexed", "edges"):
                assert row["baseline"][key] == row["candidate"][key], (trial, key)
            data["steps"].append(dict(first=arms[0], **row))
            for arm in arms:
                (root / f"{arm}-{trial}.sqlite").unlink()
        for metric in ("ms", "cpu_ms"):
            data["median_" + metric] = {
                arm: statistics.median(r[arm][metric] for r in data["steps"]) for arm in arms
            }
        return data
    for i, count in enumerate([files, 0] + [1, 10, 100] * repeats):
        if 0 < count < files:
            version += 1
            write(count, version)
        arms = ["baseline", "candidate"]
        if i % 2:
            arms.reverse()
        row = {arm: run(arm, count) for arm in arms}
        assert row["baseline"]["sites"] == row["candidate"]["sites"]
        data["steps"].append(dict(count=count, **row))
    data["fresh"] = run("fresh", files)
    data["equal_rows"] = verify(root)
    for metric in ("ms", "cpu_ms"):
        data["median_" + metric] = {}
        for count in (1, 10, 100):
            group = [r for r in data["steps"][2:] if r["count"] == count]
            medians = {
                arm: statistics.median(r[arm][metric] for r in group) for arm in ("baseline", "candidate")
            }
            medians["reduction_percent"] = round(100 * (1 - medians["candidate"] / medians["baseline"]), 2)
            data["median_" + metric][count] = medians
    return data


def main():
    if not __debug__:
        raise SystemExit("Enable assertions to check the paired builds.")
    if len(sys.argv) == 6 and sys.argv[1] in ("--worker", "--cold-worker"):
        print(
            json.dumps(
                measure(
                    Path(sys.argv[2]),
                    sys.argv[3],
                    int(sys.argv[4]),
                    bool(int(sys.argv[5])),
                    cold=sys.argv[1] == "--cold-worker",
                )
            )
        )
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline", type=Path, required=True, help="Trusted source checkout of the previous version"
    )
    parser.add_argument("--files", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--code", action="store_true")
    parser.add_argument(
        "--cold-only",
        action="store_true",
        help="Alternate blank database builds without stage timing or the file sampler. Record CPU and wall time.",
    )
    args = parser.parse_args()
    if args.files <= 100 or args.repeats < 1 or not (args.baseline / "contextvoyage/engine.py").is_file():
        parser.error("Supply an existing baseline, >100 files and at least one repeat.")
    with tempfile.TemporaryDirectory() as temp:
        print(
            json.dumps(
                compare(
                    Path(temp),
                    args.baseline.resolve(),
                    args.files,
                    args.repeats,
                    args.code,
                    cold=args.cold_only,
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
