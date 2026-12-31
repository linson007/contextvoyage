"""Score the same frozen cross-file call sites in local ContextVoyage and Repowise indexes."""

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import __version__, engine, web

LABELS = Path(__file__).with_name("multilang_sites.json")
DIGEST = "9c6d93ce6e1a013c2280665afb946becab121b9af00696c7e304e844cc468dc6"


HOLDOUT = "2b5494a794ed0168b3fcdf4a452cb204647a664cbdca9edecb63e00f6704d046"


FLUENT = "ed939fa303eb20eff3f2810960719c01bd3a583ab3f74ffd99415fddf7bcb4c6"


def labels(holdout=False, fluent=False):
    if fluent:
        data = LABELS.with_name("fluent_sites.json").read_bytes()
        if hashlib.sha256(data).hexdigest() != FLUENT:
            raise ValueError("Pinned FluentValidation labels changed")
        return {"FluentValidation": json.loads(data)}
    data = (LABELS.with_name("serilog_sites.json") if holdout else LABELS).read_bytes()
    if hashlib.sha256(data).hexdigest() != (HOLDOUT if holdout else DIGEST):
        raise ValueError("Pinned labels changed")
    return json.loads(data)


def record(result, path, line, target, name):
    # Compare method families, never infer an overload from an ordinal.
    if target != path and name:
        name = re.sub(r"#\d+$", "", name.partition("(")[0])
        result[path, line].add((target, ".".join(name.split(".")[-2:])))


def repowise(db, spec):
    if db.execute("SELECT head_commit FROM repositories").fetchall() != [(spec["revision"],)]:
        raise ValueError("Expected a single index at the pinned revision")
    result = defaultdict(set)
    for src, dst, numbers in db.execute(
        "SELECT source_node_id,target_node_id,call_lines_json FROM graph_edges WHERE edge_type='calls'"
    ):
        path = src.partition("::")[0]
        if path not in spec["sites"]:
            continue
        target, _, name = dst.partition("::")
        for line in json.loads(numbers):
            record(result, path, line, target, name.replace("::", "."))
    return result


def native(db, key, spec):
    result = defaultdict(set)
    for source in spec["sites"]:
        full = key + "/" + source
        for line, dst in db.execute(
            "SELECT line,dst FROM edges WHERE path=? AND rel=?", (full, spec["role"])
        ):
            relative = dst.partition(":")[2].removeprefix(key + "/")
            ext = Path(source).suffix
            path, sep, name = relative.rpartition(ext + ".")
            if sep:
                record(result, source, line, path + ext, name)
    return result


def score(spec, result):
    matched = expected = controls = linked = 0
    differences = []
    others = 0
    for path, sites in spec["sites"].items():
        for line, target, method in sites:
            found = result.get((path, line), set())
            if target:
                expected += 1
                ok = (target, method) in found
                matched += int(ok)
                others += len(found) - int(ok)
            else:
                controls += 1
                linked += int(bool(found))
                ok = not found
            if not ok or len(found) > 1:
                differences.append(dict(path=path, line=line, observed=sorted(found)))
    return dict(
        matched=matched,
        expected=expected,
        controls=controls,
        controls_linked=linked,
        additional_targets=others,
        differences=differences,
    )


def measure(base, key, spec, dashboard, external):
    repo = base / key
    frozen = dict(spec, files=spec["sites"])
    enterprise.verify(repo, frozen)
    with TemporaryDirectory() as temp:
        home = Path(temp).resolve()
        root = home / "source"
        shutil.copytree(repo, root / key, ignore=shutil.ignore_patterns(".git"), symlinks=True)
        if any(p.is_symlink() for p in root.rglob("*")):
            raise ValueError("Refuse links in comparison snapshot")
        options = dict(java_modules=spec["role"] == "java_calls", typescript=spec["role"] == "ts_calls")
        workspace = web.Workspace(home / "state", demo=False)
        index_key = workspace.add(root, {})["key"]
        with closing(sqlite3.connect(home / "state" / (index_key + ".sqlite"))) as db:
            engine.index(db, root, code=True, **options)
            report = dict(
                revision=spec["revision"],
                tracked=len(enterprise.git_sources.git(repo, "ls-files", "-z").split(b"\0")) - 1,
                indexed=db.execute("SELECT count(*) FROM files").fetchone()[0],
                errors=db.execute("SELECT count(*) FROM files WHERE error IS NOT NULL").fetchone()[0],
                contextvoyage=score(spec, native(db, key, spec)),
            )
            for file, sites in spec["sites"].items():
                for source in {file, *(row[1] for row in sites if row[1])}:
                    digest = hashlib.sha256((repo / source).read_bytes()).hexdigest()
                    if db.execute(
                        "SELECT digest,error FROM files WHERE path=?", (key + "/" + source,)
                    ).fetchone() != (digest, None):
                        raise ValueError("Missing or invalid source: " + source)
        if external:
            uri = (base / (key + "-rw") / ".repowise/wiki.db").as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.execute("BEGIN")
                report["repowise"] = score(spec, repowise(db, spec))
        if dashboard:
            files = {key + "/" + p: v for p, v in spec["sites"].items()}
            report["dashboard_widths"] = enterprise.dashboard(
                root, home / "state", index_key, dict(files=files)
            )
    enterprise.verify(repo, frozen)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--dashboard", action="store_true")
    cli.add_argument("--native-only", action="store_true")
    sample = cli.add_mutually_exclusive_group()
    sample.add_argument("--fluent", action="store_true", help="Replay FluentValidation calls and controls")
    sample.add_argument("--serilog", action="store_true", help="Replay the separately labelled C# holdout")
    args = cli.parse_args()
    start = fingerprint()
    results = {}
    for key, spec in labels(args.serilog, args.fluent).items():
        print(key, file=sys.stderr)
        results[key] = measure(args.root.resolve(), key, spec, args.dashboard, not args.native_only)
        print(results[key]["contextvoyage"]["matched"], file=sys.stderr)
    if start != fingerprint():
        raise ValueError("Analyzer changed during comparison")
    print(
        json.dumps(
            dict(
                version=__version__,
                analyzer_sha256=start,
                labels_sha256=FLUENT if args.fluent else HOLDOUT if args.serilog else DIGEST,
                projects=results,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
