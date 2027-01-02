"""Compare each mixed Commerce edit to a clean build. Run from a trusted checkout."""

import hashlib
import json
import os
import random
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contextvoyage import engine, graph, web

SEEDS = (17, 942, 270101)
MODES = {
    "graph": {},
    "search": {"code": True},
    "regions_fast": {"code": True, "region_chunks": True, "fast": True},
}
TABLES = (
    "edges",
    "bindings",
    "files",
    "flows",
    "regions",
    "excerpts",
    "words",
    "concepts",
    "call_gaps",
    "incidents",
    "occurrences",
    "spring_settings",
    "spring_specs",
)
OPERATIONS = (
    "literal",
    "comment",
    "shift",
    "same_size",
    "import",
    "publisher",
    "subscriber",
    "add_path",
    "move",
    "syntax",
    "remove",
    "column",
    "owner",
    "batch",
)


def states(root, seed):
    rng = random.Random(seed)
    source = root / "orders/api.py"
    caller = root / "orders/tests/test_cancel.py"
    tax = root / "orders/pricing.py"
    listener = root / "shipping/listener.py"
    extra = root / "returns/listener.py"
    extra.parent.mkdir()
    original = source.read_text()
    inbound = listener.read_text()
    orders_test = caller.read_text()
    tax.write_text("def fee(x): return x * 2\ndef vat(x): return x * 4\ndef due(x): return fee(x)\n")
    schema = root / "orders/sales.sql"
    schema.write_text("CREATE TABLE trips(id INT, zone TEXT, city TEXT);\nSELECT zone FROM trips;\n")
    yield "start"
    for round_number in range(1, 4):
        opcodes = list(OPERATIONS)
        rng.shuffle(opcodes)
        topic = "order.revoked" if round_number % 2 else "order.cancelled"
        for operation in opcodes:
            if operation == "literal":
                tax.write_text(
                    tax.read_text().replace("* " + str(1 + round_number), "* " + str(2 + round_number), 1)
                )
            elif operation == "comment":
                tax.write_text(tax.read_text() + "# note " + str(round_number) + "\n")
            elif operation == "shift":
                tax.write_text("\n" + tax.read_text())
            elif operation == "same_size":
                stat = tax.stat()
                before, after = ("fee", "vat") if round_number % 2 else ("vat", "fee")
                tax.write_text(tax.read_text().replace("return " + before + "(", "return " + after + "("))
                os.utime(tax, ns=(stat.st_atime_ns, stat.st_mtime_ns))
                assert tax.stat().st_size == stat.st_size and tax.stat().st_mtime_ns == stat.st_mtime_ns
            elif operation == "import":
                alias = "request_" + str(round_number)
                caller.write_text(
                    orders_test.replace("import cancel_order", "import cancel_order as " + alias).replace(
                        "await cancel_order", "await " + alias
                    )
                )
            elif operation == "publisher":
                source.write_text(original.replace("order.cancelled", topic))
            elif operation == "subscriber":
                listener.write_text(inbound.replace("order.cancelled", topic))
            elif operation == "add_path":
                extra.write_text(
                    inbound.replace("cancel_shipment", "check_returns").replace("order.cancelled", topic)
                )
                yield "added"
                extra.unlink()
            elif operation == "move":
                listener = listener.rename(listener.with_name("listener_" + str(round_number) + ".py"))
            elif operation == "syntax":
                saved = source.read_text()
                source.write_text("def invalid(\n")
                yield "invalid"
                source.write_text(saved)
            elif operation == "remove":
                saved = source.read_text()
                source.unlink()
                yield "deleted"
                source.write_text(saved)
            elif operation == "column":
                before, after = ("zone", "city") if round_number % 2 else ("city", "zone")
                schema.write_text(schema.read_text().replace("SELECT " + before, "SELECT " + after))
            elif operation == "owner":
                (root / "warehouse/CODEOWNERS").write_text("* @shop/dispatch" + str(round_number) + "\n")
            elif operation == "batch":
                tax.write_text(tax.read_text() + "# combined update\n")
                warehouse = root / "warehouse/release.py"
                warehouse.write_text("\n" + warehouse.read_text())
            else:
                raise AssertionError(operation)
            yield operation


def facts(db, source):
    for name in TABLES:
        yield name, Counter(db.execute(f"SELECT * FROM {name}"))
    if source:
        chunks = Counter(
            db.execute(
                "SELECT path, start, header, body FROM chunks AS c LEFT JOIN code_search AS s ON c.id=s.rowid"
            )
        )
        assert sum(chunks.values()) == db.execute("SELECT count(*) FROM code_search").fetchone()[0]
        assert all(row[2] is not None and row[3] is not None for row in chunks)
        yield "source_chunks", chunks
    for question in ("Who calls fee?", "Who calls cancel_order?", "Who consumes order.cancelled?"):
        reply = graph.run(db, "contextvoyage_explore", query=question)
        yield question, {k: reply[k] for k in ("status", "evidence", "matches", "snippets", "gaps")}
    impact = graph.run(db, "impact_summary", paths=["orders/api.py"], limit=200)
    yield (
        "impact",
        {
            k: impact[k]
            for k in ("totals", "groups", "tests", "complete", "unknown_paths", "changed_owners")
            if k in impact
        },
    )


def replay(seed, mode):
    config = MODES[mode]
    digest = hashlib.sha256()
    contents = hashlib.sha256()
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as live:
        root = Path(tmp).resolve()
        web.sample(root)
        for index, change in enumerate(states(root, seed)):
            report = engine.index(live, root, **config, timings=True)
            key = (seed, mode, index, change)
            with closing(sqlite3.connect(":memory:")) as fresh:
                engine.index(fresh, root, **config)
                expected = dict(facts(fresh, config.get("code")))
                for label, actual in facts(live, config.get("code")):
                    assert expected.pop(label) == actual, (*key, label)
                assert not expected
                assert live.execute("PRAGMA quick_check").fetchall() == [("ok",)]
            rows = live.execute("SELECT path, digest, error FROM files ORDER BY path").fetchall()
            digest.update(json.dumps([change, rows], sort_keys=True).encode())
            # SyntaxError messages differ between supported Python versions.
            # Check the bytes independently, without changing the row comparison.
            inputs = [
                (path.relative_to(root).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest())
                for path in sorted(root.rglob("*"))
                if path.is_file()
            ]
            contents.update(json.dumps([change, inputs]).encode())
            counts["states"] += 1
            counts["files_reparsed"] += report["reindexed"]
            counts["removed"] += report["removed"]
            if "join_python" in report["timings_ms"]:
                counts["full_joins"] += 1
            elif report["reindexed"]:
                counts["reused_joins"] += 1
                assert change in ("comment", "literal"), key
            else:
                counts["unchanged"] += 1
            assert bool(report["errors"]) == (change == "invalid"), key
            counts["invalid"] += int(change == "invalid")
    return dict(
        seed=seed, mode=mode, **counts, history_sha256=digest.hexdigest(), content_sha256=contents.hexdigest()
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to compare snapshots")
    rows = [replay(seed, mode) for seed in SEEDS for mode in MODES]
    result = {
        "python": sys.version.split()[0],
        "tables": TABLES,
        "seeds": SEEDS,
        "modes": MODES,
        "groups": OPERATIONS,
        "runs": rows,
    }
    print(json.dumps(result, indent=2))
