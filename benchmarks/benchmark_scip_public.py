"""Freeze SCIP targets separately, then replay native and optional RepoWise predictions."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_scip_accuracy as accuracy
from contextvoyage import __version__, engine, scip_manifest
from contextvoyage.git_sources import revision

BASE = Path(__file__).resolve().parent
RESULTS = BASE / "scip_public_results.json"
REPLAY = BASE / "scip_recall_results.json"
FOLLOWUP = BASE / "scip_followup_results.json"
PROJECTS = {
    "commons-lang": ("apache", "29ccc7665f3bc5d84155a3092ab2209a053324e6", "java"),
    "spring-petclinic": ("spring-projects", "3be767b4d6ebde5e331302c546d31a3e6884737c", "java"),
    "hawkbit": ("eclipse-hawkbit", "9470635327bb7a15d66b32bcf3e865e1a189ebdd", "java"),
    "nest": ("nestjs", "d0fb875e23e3e6baae8537efd41d54709acade0c", "typescript"),
    "zod": ("colinhacks", "ca42965df46b2f7e2747db29c40a26bcb32a51d5", "typescript"),
    "gin": ("gin-gonic", "75ccf94d605a05fe24817fc2f166f6f2959d5cea", "go"),
    "client-go": ("kubernetes", "02a19c375c491042890be396d94a26a69da89563", "go"),
}


def checkout(root, key, fetch):
    owner, sha, _ = PROJECTS[key]
    path = root / key
    if fetch and not path.exists():
        url = f"https://github.com/{owner}/{key}.git"
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        subprocess.run(["git", "-C", str(path), "fetch", "-q", "--depth=1", url, sha], check=True)
        subprocess.run(["git", "-C", str(path), "checkout", "-q", "--detach", sha], check=True)
    if revision(path) != sha:
        raise ValueError(f"Wrong revision for {key}")
    return path


def pack(expected):
    """Store the target dictionary once, with line and target pairs per source file."""
    targets = sorted({target for _, _, target in expected})
    ids = {target: i for i, target in enumerate(targets)}
    files = defaultdict(list)
    for path, line, target in sorted(expected):
        files[path].append([line, ids[target]])
    return {"targets": targets, "files": files}


def label_text(labels):
    """Keep target names and source paths reviewable without expanding every integer."""
    header = {k: v for k, v in labels.items() if k != "files"}
    files = [
        f"    {json.dumps(path)}: {json.dumps(pairs)}" for path, pairs in sorted(labels["files"].items())
    ]
    return (
        json.dumps(header, sort_keys=True, indent=2)[:-2]
        + ',\n  "files": {\n'
        + ",\n".join(files)
        + "\n  }\n}\n"
    )


def unpack(data):
    return {(path, line, data["targets"][i]) for path, rows in data["files"].items() for line, i in rows}


def freeze(repo, manifest, key):
    _, sha, language = PROJECTS[key]
    if revision(repo) != sha:
        raise ValueError("Wrong reference checkout")
    with closing(sqlite3.connect(":memory:")) as db:
        # No native compiler or RepoWise predictions enter the reference database.
        result = engine.index(db, repo, True, code=True)
        # Avoid a whole-checkout scan per occurrence on this single-revision scratch index.
        accuracy.single_checkout(db)
        with db:
            db.execute("BEGIN")
            scip_manifest.refresh(db, manifest)
        expected, coverage = accuracy.reference(db, language, sha)
        if not expected:
            raise ValueError("No mapped calls for " + key)
        (digest,) = db.execute("SELECT digest FROM scip_imports WHERE prefix=''").fetchone()
        return {
            "revision": sha,
            "export_digest": digest,
            "coverage": coverage,
            "source_errors": len(result["errors"]),
            **pack(expected),
        }


def repowise(file, language, sha):
    suffix, _ = accuracy.MODES[language]
    with closing(sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("SELECT head_commit FROM repositories").fetchall() != [(sha,)]:
            raise ValueError("Wrong RepoWise revision")
        for src, dst, lines in db.execute(
            "SELECT source_node_id,target_node_id,call_lines_json FROM graph_edges WHERE edge_type='calls'"
        ):
            path = src.partition("::")[0]
            target, sep, name = dst.partition("::")
            if not sep or not path.endswith(suffix) or not target.endswith(suffix):
                continue
            name = re.sub(r"#\d+$", "", name.partition("(")[0].replace("::", "."))
            for line in json.loads(lines):
                yield path, line, f"{language}:{target}.{name}"


def evaluate(expected, predictions, language, details=False):
    result = accuracy.score(expected, predictions, details)
    if language == "go":
        # Preserve the full score, including test files, for both analyzers.
        regular = {item for item in expected if not item[0].endswith("_test.go")}
        if regular:
            result["non_test"] = accuracy.score(
                regular, {item for item in predictions if not item[0].endswith("_test.go")}
            )
    return result


def measure(repo, key, labels, rw=False, details=False, checkout_scope=False, repository_scope=False):
    owner, sha, language = PROJECTS[key]
    if labels["revision"] != sha or revision(repo) != sha:
        raise ValueError("Wrong labels or checkout")
    suffix, relation = accuracy.MODES[language]
    expected = unpack(labels)
    with closing(sqlite3.connect(":memory:")) as db, TemporaryDirectory() as tmp:
        root = repo
        prefix = ""
        if checkout_scope:
            # Isolate one checkout so its modules share a single access scope.
            # Git mode reads committed blobs without a working copy or build.
            root = Path(tmp)
            subprocess.run(
                ["git", "clone", "-q", "--shared", "--no-checkout", str(repo.resolve()), str(root / key)],
                check=True,
            )
            if revision(root / key) != sha:
                raise ValueError("Wrong isolated checkout revision")
            prefix = key + "/"
        scope = "workspace" if checkout_scope else "auto" if repository_scope else "restricted"
        result = engine.index(db, root, True, code=True, compiler_scope=scope, **{language: True})
        if repository_scope and db.execute(
            "SELECT value FROM metadata WHERE key='compiler_scope'"
        ).fetchone() != ("repository",):
            raise ValueError("Automatic checkout detection failed")
        predictions = {
            (path.removeprefix(prefix), line, accuracy.normalize(language, dst).replace(":" + prefix, ":", 1))
            for path, line, dst in db.execute("SELECT path,line,dst FROM edges WHERE rel=?", (relation,))
        }
        indexed = sum(p.endswith(suffix) for (p,) in db.execute("SELECT path FROM files"))
    report = {
        "repository": owner + "/" + key,
        "revision": sha,
        "language": language,
        "indexed_files": indexed,
        "errors": len(result["errors"]),
        **labels["coverage"],
        "expected": len(expected),
        "contextvoyage": evaluate(expected, predictions, language, details),
    }
    if rw:
        file = repo.with_name(key + "-rw") / ".repowise/wiki.db"
        report["repowise"] = evaluate(expected, set(repowise(file, language, sha)), language, details)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--project", choices=PROJECTS, action="append")
    scopes = parser.add_mutually_exclusive_group()
    scopes.add_argument(
        "--repository-scope", action="store_true", help="Test automatic whole-checkout compilation"
    )
    scopes.add_argument(
        "--checkout-scope", action="store_true", help="Index each checkout under an isolated parent"
    )
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--freeze", type=Path, help="Write new labels to a fresh directory from ROOT/NAME.exports.json"
    )
    parser.add_argument("--labels", type=Path, default=BASE / "scip_sites")
    parser.add_argument("--repowise", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--details", action="store_true", help="Show up to 25 extra and missing targets per tool per project"
    )
    args = parser.parse_args()
    if args.freeze and (
        args.check or args.repowise or args.details or args.checkout_scope or args.repository_scope
    ):
        parser.error("--freeze is separate from prediction and regression checks")
    layout = "checkout" if args.checkout_scope or args.repository_scope else "root"
    results = {}
    baseline = json.loads(FOLLOWUP.read_text())[layout]["projects"] if args.check else {}
    failed = []
    for key in args.project or PROJECTS:
        print(key, file=sys.stderr, flush=True)
        repo = checkout(args.root.resolve(), key, args.fetch)
        filename = key + ".json"
        if args.freeze:
            labels = freeze(repo, args.root / (key + ".exports.json"), key)
            args.freeze.mkdir(exist_ok=True, parents=True)
            with (args.freeze / filename).open("x") as f:
                f.write(label_text(labels))
            print(labels["coverage"], file=sys.stderr)
            continue
        raw = (args.labels / filename).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if args.check and baseline[key]["labels_sha256"] != digest:
            raise ValueError("Changed labels for " + key)
        row = measure(
            repo,
            key,
            json.loads(raw),
            args.repowise,
            args.details,
            args.checkout_scope,
            args.repository_scope,
        )
        results[key] = {"labels_sha256": digest, **row}
        if args.check and regression(row, baseline[key]):
            failed.append(key)
    if results:
        names = ["contextvoyage", "repowise"] if args.repowise else ["contextvoyage"]
        totals = {name: aggregate([row[name] for row in results.values()]) for name in names}
        print(
            json.dumps(
                {
                    "layout": "repository" if args.repository_scope else layout,
                    "version": __version__,
                    "projects": results,
                    "micro": totals,
                },
                indent=2,
            )
        )
    if failed:
        raise SystemExit("SCIP regression in " + ", ".join(failed))


def aggregate(rows):
    totals = {
        name: sum(row[name] for row in rows)
        for name in ("scored_lines", "excluded_predictions", "tp", "fp", "fn")
    }
    return {**totals, **accuracy.metrics(totals["tp"], totals["fp"], totals["fn"])}


def regression(current, previous):
    return (
        current["errors"] > previous["errors"]
        or current["indexed_files"] < previous["indexed_files"]
        or current["contextvoyage"]["tp"] < previous["contextvoyage"]["tp"]
        or current["contextvoyage"]["fp"] > previous["contextvoyage"]["fp"]
    )


if __name__ == "__main__":
    main()
