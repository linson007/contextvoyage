"""Time the foreground refresh loop on disposable Python files, including polling delay."""

import argparse
import json
import platform
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph


def until(process, ready):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("The watcher exited prematurely")
        if ready():
            return
        time.sleep(0.025)
    raise TimeoutError("The watcher did not publish the expected generation")


def resources(process):
    output = subprocess.check_output(["ps", "-p", str(process.pid), "-o", "time=", "-o", "rss="], text=True)
    elapsed, rss = output.strip().split()
    seconds = 0
    for field in elapsed.split(":"):
        seconds = seconds * 60 + float(field)
    return seconds, int(rss)


def facts(db):
    answer = graph.run(db, "contextvoyage_explore", query="Who calls charge?")
    return {k: answer[k] for k in ("status", "matches", "evidence", "suggested_tests", "snippets", "gaps")}


def generation(db):
    return db.execute("SELECT value FROM metadata WHERE key='generation'").fetchone()[0]


def measure(files, interval):
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp).resolve()
        root = tmp / "shop"
        home = tmp / "private"
        root.mkdir()
        for n in range(files - 2):
            (root / f"item{n}.py").write_text(f"def item{n}(value):\n    return value + {n}\n")
        api = root / "api.py"
        pricing = root / "pricing.py"
        pricing.write_text("def charge(x):\n    return x * 2\n")
        call = "from pricing import charge\ndef submit(x):\n    return charge(x)\n"
        api.write_text(call)
        cli = [sys.executable, "-m", "contextvoyage"]
        shared = [str(root), "--home", str(home)]
        subprocess.run(
            [*cli, "init", *shared, "--yes", "--client", "none"],
            stdout=subprocess.DEVNULL,
            check=True,
            timeout=120,
        )
        (index,) = home.glob("*.sqlite")
        log = tmp / "watch.log"
        runs = []
        with log.open("w") as output, closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
            command = [*cli, "refresh", *shared, "--watch", "--watch-interval", str(interval)]
            with subprocess.Popen(command, stdout=output) as watcher:
                try:
                    until(watcher, lambda: "Checking for edits" in log.read_text())
                    initial = generation(db)
                    first, memory = resources(watcher)
                    start = time.perf_counter()
                    time.sleep(5)
                    elapsed = time.perf_counter() - start
                    last, after = resources(watcher)
                    if generation(db) != initial:
                        raise AssertionError("An idle poll published a new generation")
                    for operation, path, body in (
                        ("edit", pricing, "def charge(x):\n    return x * 3\n"),
                        ("add", root / "worker.py", call.replace("submit", "retry")),
                        ("delete", api, None),
                        ("invalid", pricing, "def charge(\n"),
                        ("repair", pricing, "def charge(x):\n    return x * 4\n"),
                    ):
                        previous = generation(db)
                        if body is None:
                            path.unlink()
                        else:
                            path.write_text(body)
                        start = time.perf_counter()
                        until(watcher, lambda: generation(db) != previous)
                        answer = facts(db)
                        lag = time.perf_counter() - start
                        with closing(sqlite3.connect(":memory:")) as fresh:
                            engine.index(fresh, root, code=True, region_chunks=True)
                            if facts(fresh) != answer:
                                raise AssertionError(
                                    f"Incremental answer differed from a fresh index after {operation}"
                                )
                        runs.append(
                            dict(
                                change=operation,
                                seconds=round(lag, 3),
                                state=answer["status"],
                                callers=len(answer["evidence"]),
                                gaps=answer["gaps"],
                            )
                        )
                finally:
                    if watcher.poll() is None:
                        watcher.send_signal(signal.SIGINT)
                        try:
                            watcher.wait(20)
                        except subprocess.TimeoutExpired:
                            watcher.kill()
                            watcher.wait()
        return dict(
            system=platform.system(),
            architecture=platform.machine(),
            python=platform.python_version(),
            initial_files=files,
            watch_interval=interval,
            idle_seconds=round(elapsed, 2),
            idle_cpu_seconds=round(last - first, 3),
            idle_rss_kib=[memory, after],
            all_answers_equal_to_rebuild=True,
            changes=runs,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=500)
    parser.add_argument("--interval", type=int, default=1)
    args = parser.parse_args()
    if not 2 <= args.files <= 100000 or not 1 <= args.interval <= 60:
        parser.error("Choose 2–100000 files and an interval of 1–60 seconds.")
    print(json.dumps(measure(args.files, args.interval), indent=2))
