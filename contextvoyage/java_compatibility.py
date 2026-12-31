"""Operator-only source compatibility check for isolated Java consumers and pinned API jars."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def classes(path):
    """Conservative across version-specific entries. Never extract or execute JAR contents."""
    with ZipFile(path) as jar:
        names = {re.sub(r"^META-INF/versions/[0-9]+/", "", n) for n in jar.namelist() if n.endswith(".class")}
    return names - {"module-info.class"}


def check(sources, before, after, dependencies=(), release=None):
    """Classify only compiler outcomes. Never run consumers, generated classes or processors."""
    if release is not None and (type(release) is not int or release < 6):
        raise ValueError("Expected a Java release number")
    if not sources:
        raise ValueError("Supply at least one Java consumer")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        hashes = {}
        for path in sources:
            if not re.fullmatch(r"[A-Za-z_][\w$]*\.java", path.name) or path.name in hashes:
                raise ValueError("Expected distinct Java source names")
            data = path.read_bytes()
            hashes[path.name] = hashlib.sha256(data).hexdigest()
            (root / path.name).write_bytes(data)

        extra = {}
        seen = set()
        for i, dependency in enumerate(dependencies):
            data = dependency.read_bytes()
            name = f"dependency-{i}.jar"
            extra[name] = hashlib.sha256(data).hexdigest()
            (root / name).write_bytes(data)
            provided = classes(root / name)
            if seen.intersection(provided):
                raise ValueError("Duplicate classes across dependencies")
            seen.update(provided)

        def compile_against(jar, side):
            data = jar.read_bytes()
            target = root / (side + ".jar")
            target.write_bytes(data)
            if seen and seen.intersection(classes(target)):
                raise ValueError("Dependency duplicates API classes")
            empty = root / side
            empty.mkdir()
            args = [
                "javac",
                *(["--release", str(release)] if release is not None else []),
                "-proc:none",
                "-implicit:none",
                "-XDrawDiagnostics",
                "-encoding",
                "UTF-8",
                "-classpath",
                os.pathsep.join([target.name, *extra]),
                "-sourcepath",
                empty.name,
                "-d",
                side,
                *hashes,
            ]
            run = subprocess.run(args, cwd=root, capture_output=True, timeout=60, check=False)
            errors = sorted(set(re.findall(r"compiler\.err\.[\w.]+", run.stderr.decode(errors="replace"))))
            if run.returncode not in (0, 1) or (run.returncode and not errors):
                raise ValueError("Unexpected compiler failure")
            return {
                "sha256": hashlib.sha256(data).hexdigest(),
                "passed": not run.returncode,
                "diagnostics": errors,
            }

        old = compile_against(before, "before")
        new = compile_against(after, "after")
        status = (
            "baseline_failed" if not old["passed"] else "compiles" if new["passed"] else "compile_regression"
        )
        return {
            **({"release": release} if release is not None else {}),
            **({"dependencies": list(extra.values())} if extra else {}),
            "sources": hashes,
            "before": old,
            "after": new,
            "status": status,
        }


def consumers(database, checkouts, symbol, before, after, allow=None, dependencies=(), release=None):
    """Select exact SCIP references in visible peer checkouts at indexed commits."""
    from contextvoyage import compatibility, engine, graph, java_context, publish_index

    groups = {}
    with closing(publish_index.reader(database)) as db:
        graph.restrict(db, allow)
        db.execute("BEGIN")
        engine.require_current_index(db)
        result = java_context.symbol_occurrences(db, symbol, limit=1000)
        if result["truncated"]:
            raise ValueError("Too many occurrences")

        def prefix(row):
            return row["path"].partition("/")[0] + "/"

        owners = {prefix(row) for row in result["matches"] if row["role"] == "definition"}
        revisions = dict(db.execute("SELECT prefix,head FROM revisions"))
        if "" in revisions or len(owners) != 1:
            raise ValueError("Expected one visible defining repository in a multi-repository Git index")
        for row in result["matches"]:
            repo = prefix(row)
            path = row["path"]
            if repo in owners or row["role"] != "reference" or not path.endswith(".java"):
                continue
            if revisions.get(repo) != row["commit"]:
                raise ValueError("Mismatched repository")
            groups.setdefault(repo, {})[path] = row["digest"]
        if not groups or sum(map(len, groups.values())) > 64:
            raise ValueError("Expected 1 to 64 visible Java consumers")
        with TemporaryDirectory() as tmp:
            reports = []
            for i, (repo, files) in enumerate(sorted(groups.items())):
                folder = Path(tmp) / str(i)
                folder.mkdir()
                sources = []
                for path, digest in sorted(files.items()):
                    source = folder / Path(path).name
                    if source.exists():
                        raise ValueError("Duplicate Java consumer basename")
                    source.write_bytes(compatibility.blob(db, checkouts, path, digest))
                    sources.append(source)
                reports.append(
                    {"commit": revisions[repo], **check(sources, before, after, dependencies, release)}
                )
            return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("sources", nargs="*", type=Path)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--checkouts", type=Path)
    parser.add_argument("--symbol")
    parser.add_argument("--allow", action="append")
    parser.add_argument("--dependency", type=Path, action="append", default=[])
    parser.add_argument("--release", type=int, help="Compile both sides for this Java platform version")
    args = parser.parse_args()
    if args.db or args.checkouts or args.symbol or args.allow:
        if args.sources or not (args.db and args.checkouts and args.symbol):
            parser.error("Supply --db, --checkouts and --symbol together without source paths")
        report = consumers(
            args.db,
            args.checkouts,
            args.symbol,
            args.before,
            args.after,
            args.allow,
            args.dependency,
            args.release,
        )
    else:
        report = check(args.sources, args.before, args.after, args.dependency, args.release)
    print(json.dumps(report, indent=2))
