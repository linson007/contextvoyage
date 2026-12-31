"""Replay fixed dashboard-workspace probes without building or running upstream applications."""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from contextvoyage import __version__, engine, git_sources, graph, py_links, review, web

LABELS = Path(__file__).with_name("enterprise_sites.json")


def fetch(root, name, spec):
    checkout = root / name
    checkout.mkdir()
    git_sources.git(checkout, "init", "-q")
    git_sources.git(
        checkout,
        "fetch",
        "-q",
        "--no-tags",
        "--depth=1",
        f"https://github.com/{spec['repo']}.git",
        spec["revision"],
    )
    git_sources.git(checkout, "checkout", "-q", "--detach", spec["revision"])
    return checkout


def verify(root, spec):
    if git_sources.revision(root) != spec["revision"] or git_sources.git(
        root, "status", "--porcelain", "--ignored", "--untracked-files=all"
    ):
        raise ValueError(f"Use a clean, pinned checkout of {spec['repo']} including no ignored files.")
    files = {**spec["files"], **spec.get("compiler_sample", {}).get("files", {})}
    for path, labels in files.items():
        blob = git_sources.git(root, "cat-file", "blob", "HEAD:" + path)
        lines = blob.decode("utf-8-sig").splitlines()
        if blob != (root / path).read_bytes() or not all(
            1 <= line <= len(lines) and lines[line - 1].strip() for line, _, _ in labels
        ):
            raise ValueError(f"Check source and labels for {path}")


def targets(db, path, line, role):
    """Use only the named relation and line. Python cross-file calls are resolved on demand."""
    result = set()
    if role == "py_calls":
        for (node,) in db.execute(
            "SELECT node FROM bindings WHERE role='py_calls' AND path=? AND line=?", (path, line)
        ):
            result.update(
                row[2] for row in py_links.neighbors(db, node) if row[1] == role and row[3:5] == (path, line)
            )
    else:
        for (target,) in db.execute(
            "SELECT dst FROM edges WHERE path=? AND line=? AND rel=?", (path, line, role)
        ):
            if role == "handles" and target.startswith("scoped-route:"):
                target = target.replace("scoped-route:", "route:", 1).replace(" " + path + " ", " ", 1)
            result.add("unresolved" if target.startswith("unresolved:") else target)
    return result


def score(db, root, labels):
    report = dict(
        expected=0,
        matched=0,
        negatives=0,
        false_links=0,
        dynamic=0,
        flagged=0,
        citations=0,
        redacted=0,
        checked_lines=0,
        gaps=[],
    )
    for path, cases in labels.items():
        data = (root / path).read_bytes()
        lines = data.decode("utf-8-sig").splitlines()
        digest = hashlib.sha256(data).hexdigest()
        sites = {}
        for line, role, target in cases:
            sites.setdefault((line, role), set())
            if target is not None:
                sites[line, role].add(target)
        for line in sorted({n for n, _ in sites}):
            report["checked_lines"] += 1
            try:
                excerpt = graph.get_evidence(db, path, line, digest, retained=True)["untrusted_excerpt"]
            except ValueError:
                continue
            if excerpt == "[deployment metadata omitted]" and (path.endswith(".avsc") or path == "go.mod"):
                report["redacted"] += 1
            else:
                report["citations"] += int(excerpt == lines[line - 1][:400])
        for (line, role), expected in sites.items():
            actual = targets(db, path, line, role)
            if not expected:
                report["negatives"] += 1
                report["false_links"] += int(bool(actual))
            elif expected == {"unresolved"}:
                report["dynamic"] += 1
                report["flagged"] += int(actual == expected)
            else:
                report["expected"] += len(expected)
                report["matched"] += len(expected & actual)
            if actual != expected:
                report["gaps"].append(
                    dict(
                        path=path,
                        line=line,
                        role=role,
                        missing=sorted(expected - actual),
                        extra=sorted(actual - expected),
                    )
                )
    return report


def dashboard(root, home, key, spec, attribution=None):
    file, cases = next(iter(spec["files"].items()))
    line = cases[0][0]
    data = (root / file).read_bytes()
    source = data.decode("utf-8-sig").splitlines()[line - 1][:400]
    payload = dict(
        home=str(home),
        key=key,
        file=file,
        line=line,
        attribution=attribution,
        digest=hashlib.sha256(data).hexdigest(),
        expected=hashlib.sha256(source.encode()).hexdigest(),
    )
    output = subprocess.check_output(
        ["node", str(Path(__file__).with_name("check-enterprise.cjs"))],
        input=json.dumps(payload),
        text=True,
        env={**os.environ, "PYTHON": sys.executable},
    )
    return json.loads(output)


def avro_probe(source):
    """Controlled edits to a copy of the public Avro file, never the checkout."""
    with (
        TemporaryDirectory() as temp,
        closing(sqlite3.connect(":memory:")) as base,
        closing(sqlite3.connect(":memory:")) as head,
    ):
        path = Path(temp) / source.name
        path.write_bytes(source.read_bytes())
        engine.index(base, path.parent)
        schema = json.loads(path.read_text())
        by_name = {field["name"]: field for field in schema["fields"]}
        by_name["id"]["type"] = ["null", "string"]
        del by_name["accountNo"]["default"]
        schema["fields"].append(dict(name="probeVersion", type="long"))
        path.write_text(json.dumps(schema, indent=2))
        engine.index(head, path.parent)
        result = review.compare(base, head)
        if result["parse_errors"] or result["missing_compatibility_checks"] != [source.name]:
            raise ValueError("Expected an unchecked schema comparison")
        found = {item["category"]: item for item in result["candidates"]}
        if (
            len(result["candidates"]) != 3
            or found["changed_type"]["before_type"] != "null|long"
            or found["changed_type"]["after_type"] != "null|string"
            or not found["changed_type"]["field"].endswith(".id")
            or not found["removed_avro_default"]["field"].endswith(".accountNo")
            or not found["added_field"]["field"].endswith(".probeVersion")
            or found["added_field"]["reader_default"] != "absent"
        ):
            raise ValueError("Unexpected controlled Avro findings")
        return sorted(found)


def compiler_sample(db, root, sample):
    """Separate stored edges, missing declarations and exact call-site checks."""
    prefix = sample["prefix"]
    report = score(db, root, sample["files"])
    report["edges"] = db.execute(
        "SELECT count(*) FROM edges WHERE rel='java_calls' AND path GLOB ?", (prefix + "*",)
    ).fetchone()[0]
    report["unresolved"] = db.execute(
        "SELECT coalesce(sum(total),0) FROM call_gaps WHERE path GLOB ?", (prefix + "*",)
    ).fetchone()[0]
    return report


def measure(root, home, spec, browser, java_modules=False, only=None):
    verify(root, spec)
    if only and not all(path.partition("/")[0] == only for path in spec["files"]):
        raise ValueError("The selected folder must contain all labeled files.")
    work = web.Workspace(home, demo=False)
    start = perf_counter()
    key = work.add(root, {"only": [only]} if only else {}, java_modules=java_modules or None)["key"]
    cold = round(perf_counter() - start, 3)
    start = perf_counter()
    result = work.index(key, root)
    warm = round(perf_counter() - start, 3)
    if result["reindexed"] or result["removed"]:
        raise ValueError("Unchanged workspace refreshed files")
    verify(root, spec)
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        report = score(db, root, spec["files"])
        report.update(
            revision=spec["revision"],
            cold_seconds=cold,
            refresh_seconds=warm,
            files=db.execute("SELECT COUNT(*) FROM files").fetchone()[0],
            errors=db.execute("SELECT COUNT(*) FROM files WHERE error IS NOT NULL").fetchone()[0],
        )
        attribution = None
        if java_modules:
            unresolved = graph.unresolved_calls(db, ".java")
            attribution = dict(unresolved.get("attribution_failed", {}), retry=unresolved.get("cast_retry"))
            report["java_unresolved_calls"] = unresolved["count"]
            report["java_cast_retry"] = attribution["retry"]
            if "compiler_sample" in spec:
                report["compiler_sample"] = compiler_sample(db, root, spec["compiler_sample"])
            report["java_attribution_failure_files"] = attribution.get("files", 0)
            report["java_attribution_failure_calls"] = attribution.get("calls", 0)
    for path in spec["files"]:
        if path.endswith(".avsc"):
            report["controlled_avro_edits"] = avro_probe(root / path)
    if only:
        report["only"] = only
    if java_modules:
        report["java_modules"] = True
    if browser:
        try:
            report["dashboard_widths"] = dashboard(root, home, key, spec, attribution)
        except subprocess.CalledProcessError:
            report["dashboard_widths"] = []
    return report


def main():
    holdout = LABELS.with_name("enterprise_holdout.json")
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--fetch", action="store_true", help="Download pinned projects into a temporary directory"
    )
    source.add_argument(
        "--root", type=Path, help="Trusted local directory with clean checkouts named by project key"
    )
    cli.add_argument("--holdout", action="store_true", help="Use the two separate post-development projects")
    cli.add_argument(
        "--java-modules", action="store_true", help="Use the optional JDK analysis for Java projects"
    )
    cli.add_argument("--only", help="Restrict the index to a top-level folder containing all labels")
    cli.add_argument("--project", action="append", help="Project key from the chosen manifest")
    cli.add_argument("--dashboard", action="store_true", help="Exercise each workspace using Chrome")
    cli.add_argument(
        "--strict",
        action="store_true",
        help="Fail on file errors, javac attribution failures, misses, extras or citation gaps",
    )
    args = cli.parse_args()
    manifest = holdout if args.holdout else LABELS
    labels = json.loads(manifest.read_text())
    if args.holdout and args.java_modules and not args.only:
        sample = json.loads(LABELS.with_name("compiler_sites.json").read_text())
        if labels["killbill"]["revision"] != sample["revision"]:
            raise ValueError("Compiler sample requires its original revision")
        labels["killbill"]["compiler_sample"] = sample
    if args.project and set(args.project) - labels.keys():
        cli.error("Choose from " + ", ".join(labels))
    reports = {}
    for name in args.project or labels:
        print("Checking", name, file=sys.stderr, flush=True)
        spec = labels[name]
        with TemporaryDirectory() as temp:
            root = fetch(Path(temp), name, spec) if args.fetch else args.root.resolve() / name
            reports[name] = measure(
                root, Path(temp) / "state", spec, args.dashboard, args.java_modules, args.only
            )
    print(
        json.dumps(
            dict(
                version=__version__,
                labels_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
                projects=reports,
            ),
            indent=2,
        )
    )
    if args.dashboard and any(r["dashboard_widths"] != [1350, 390] for r in reports.values()):
        raise SystemExit("Dashboard verification failed. Inspect the per-project results.")
    if args.strict and any(
        r["errors"]
        or r["gaps"]
        or r.get("java_attribution_failure_calls")
        or r.get("compiler_sample", {}).get("gaps")
        or r.get("compiler_sample", {}).get("checked_lines") != r.get("compiler_sample", {}).get("citations")
        or r["checked_lines"] != r["citations"] + r["redacted"]
        for r in reports.values()
    ):
        raise SystemExit("Incomplete enterprise validation. Inspect the per-project results.")


if __name__ == "__main__":
    main()
