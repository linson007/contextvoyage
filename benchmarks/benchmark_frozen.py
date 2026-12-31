"""Compare a locked analyzer against source-derived reference sites on four new repositories."""

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import reference_sites
from benchmarks.audit_mounted_routes import mounts
from contextvoyage import __version__

LABELS = Path(__file__).with_name("frozen_sites.json")
EXPECTED_LABELS = "36f075b67190b079872f5e9818be9c590f725b509d08d0b887c8f7aeaf5f9943"
ANALYZER = "4079a88c4be192bdacf2aff58076347ddfbd1c88955df01b97f9e3dc5d2e1ca8"


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    files = subprocess.check_output(["git", "ls-files", "-z", "contextvoyage"], cwd=root).split(b"\0")
    records = [
        name + b"\0" + hashlib.sha256((root / name.decode()).read_bytes()).digest() for name in files if name
    ]
    return hashlib.sha256(b"".join(sorted(records))).hexdigest()


def observations(db, files):
    return [
        [path, line, role, sorted(enterprise.targets(db, path, line, role))]
        for path, sites in files.items()
        for line, role, _ in sites
    ]


def mounted_labels(labels, source):
    """Qualify literal controller targets from source before observing the graph."""
    adjusted = deepcopy(labels)
    table = mounts(source)
    for path, sites in adjusted["directus"]["files"].items():
        for site in sites:
            _, role, target = site
            if role != "handles" or not target or target == "unresolved":
                continue
            if path not in table:
                raise ValueError(f"No unambiguous application mount for {path}")
            verb, route = target.split(" ", 1)
            prefix = table[path][1].rstrip("/")
            site[2] = verb + " " + (prefix + route if route != "/" else prefix or "/")
    return adjusted


def run(root, labels, dashboard, *, original=None):
    results = {}
    for key, spec in labels.items():
        print("Checking", key, file=sys.stderr, flush=True)
        with TemporaryDirectory() as temp:
            home = Path(temp) / "workspace"
            result = enterprise.measure(root / key, home, spec, dashboard, spec["java_modules"])
            # The dashboard can also create review and auxiliary databases.
            (workspace,) = enterprise.web.Workspace(home, demo=False).catalog_entries()
            database = home / (workspace + ".sqlite")
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                observed = observations(db, spec["files"])
            reference = reference_sites.compare(spec["files"], observed)
            if (
                reference["misses"] != result["gaps"]
                or reference["false_links"] != result["false_links"]
                or reference["flagged"] != result["flagged"]
            ):
                raise ValueError(f"Scorers disagree on {key}")
            result["exact_matches"] = reference["correct"]
            result["unexpected_targets"] = reference["unexpected_targets"]
            if original is not None:
                raw = reference_sites.compare(original[key]["files"], observed)
                result["original_exact_matches"] = raw["correct"]
                result["original_unexpected_targets"] = raw["unexpected_targets"]
            results[key] = result
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--fetch", action="store_true", help="Fetch clean pinned source into temporary folders"
    )
    source.add_argument("--root", type=Path, help="Trusted parent of local pinned checkouts")
    cli.add_argument("--dashboard", action="store_true", help="Require desktop and narrow Chrome checks")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--mounted", action="store_true", help="Development replay including Directus application mounts"
    )
    mode.add_argument(
        "--frozen", action="store_true", help="Require the original analyzer in a full Git checkout"
    )
    cli.add_argument(
        "--strict", action="store_true", help="Also fail on any disagreement with the reference sites"
    )
    args = cli.parse_args()
    raw = LABELS.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_LABELS:
        raise ValueError("The original reference set has changed")
    labels = json.loads(raw)
    fingerprint_before = fingerprint()
    if args.frozen and fingerprint_before != ANALYZER:
        raise ValueError("Use the original checkout to reproduce the frozen run")
    with TemporaryDirectory() as temp:
        root = args.root.resolve() if args.root else Path(temp)
        if args.fetch:
            for key, spec in labels.items():
                enterprise.fetch(root, key, spec)
        if reference_sites.generate(root) != labels:
            raise ValueError("Reference sites differ from the locked manifest")
        metadata = {}
        if args.mounted:
            source = (root / "directus/api/src/app.ts").read_bytes()
            adjusted = mounted_labels(labels, source.decode())
            metadata["directus_mount_source_sha256"] = hashlib.sha256(source).hexdigest()
            metadata["mounted_labels_sha256"] = hashlib.sha256(
                json.dumps(adjusted, sort_keys=True).encode()
            ).hexdigest()
            results = run(root, adjusted, args.dashboard, original=labels)
        else:
            results = run(root, labels, args.dashboard)
    if fingerprint() != fingerprint_before or LABELS.read_bytes() != raw:
        raise ValueError("The analyzer or reference sites changed during evaluation")
    print(
        json.dumps(
            dict(
                version=__version__,
                analyzer_sha256=fingerprint_before,
                labels_sha256=digest,
                **metadata,
                projects=results,
            ),
            indent=2,
        )
    )
    if args.dashboard and any(row["dashboard_widths"] != [1350, 390] for row in results.values()):
        raise SystemExit("Dashboard check failed")
    if args.strict and any(
        row["gaps"]
        or row["unexpected_targets"]
        or row["errors"]
        or row.get("java_attribution_failure_calls")
        or row["citations"] != row["checked_lines"]
        for row in results.values()
    ):
        raise SystemExit("Inspect the recorded misses and indexing gaps")


if __name__ == "__main__":
    main()
