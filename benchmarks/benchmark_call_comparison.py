"""Compare exact cross-file Python calls at pre-existing NetBox sites, offline."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_enterprise, benchmark_frozen, reference_sites
from contextvoyage import engine


def selected_sites(spec):
    return {(p, n, role): set() for p, cases in spec["files"].items() for n, role, _ in cases}


def graphify(document, spec):
    if document.get("built_at_commit") != spec["revision"]:
        raise ValueError("Expected the pinned NetBox revision in Graphify.")
    nodes = {row["id"]: row for row in document["nodes"]}
    sites = selected_sites(spec)
    for link in document["links"]:
        if link["relation"] != "calls":
            continue
        target = nodes[link["target"]]
        for site in [link, *link.get("also_seen", [])]:
            path = site.get("source_file")
            location = str(site.get("source_location", "")).removeprefix("L")
            if not location.isdecimal() or path == target.get("source_file"):
                continue
            key = path, int(location), "py_calls"
            if key in sites:
                name = target["label"].removesuffix("()")
                sites[key].add("python:" + target["source_file"] + "." + name)
    return [[*key, sorted(values)] for key, values in sites.items()]


def repowise(db, spec):
    if db.execute("SELECT head_commit FROM repositories").fetchall() != [(spec["revision"],)]:
        raise ValueError("Expected a single Repowise index of the pinned revision.")
    sites = selected_sites(spec)
    for src, dst, lines in db.execute(
        "SELECT source_node_id,target_node_id,call_lines_json FROM graph_edges WHERE edge_type='calls'"
    ):
        path = src.partition("::")[0]
        target, _, name = dst.partition("::")
        if path not in spec["files"] or target == path or not name:
            continue
        for line in json.loads(lines):
            key = path, line, "py_calls"
            if key in sites:
                sites[key].add("python:" + target + "." + name.replace("::", "."))
    return [[*key, sorted(values)] for key, values in sites.items()]


def metrics(files, rows):
    check = reference_sites.compare(files, rows)
    expected = sum(target is not None for cases in files.values() for _, _, target in cases)
    reported = sum(len(values) for _, _, _, values in rows)
    matched = reported - check["unexpected_targets"]
    return {
        "exact_sites": len(rows) - len(check["misses"]),
        "expected": expected,
        "reported": reported,
        "matched": matched,
        "false_positive_controls": check["false_links"],
        "precision": matched / reported if reported else None,
        "recall": matched / expected,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("wiki_db", type=Path)
    parser.add_argument("graph_json", type=Path)
    args = parser.parse_args()
    spec = json.loads(benchmark_frozen.LABELS.read_text())["netbox"]
    benchmark_enterprise.verify(args.checkout, spec)
    links = graphify(json.loads(args.graph_json.read_text()), spec)
    with closing(sqlite3.connect(args.wiki_db.resolve().as_uri() + "?mode=ro", uri=True)) as rw:
        rw.execute("BEGIN")
        external = repowise(rw, spec)
    with closing(sqlite3.connect(":memory:")) as db:
        result = engine.index(db, args.checkout.resolve(), True)
        native = benchmark_frozen.observations(db, spec["files"])
    print(
        json.dumps(
            {
                "revision": spec["revision"],
                "sites": len(native),
                "parse_errors": len(result["errors"]),
                "contextvoyage": metrics(spec["files"], native),
                "graphify": metrics(spec["files"], links),
                "repowise": metrics(spec["files"], external),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
