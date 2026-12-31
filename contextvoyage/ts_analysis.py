"""Run the optional TypeScript compiler in isolated top-level access scopes."""

import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from contextvoyage.json_util import unique

SCRIPT = Path(__file__).with_name("compiler") / "analyze.cjs"
SUFFIXES = (".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx")


def package_paths(files):
    """Resolve unique scoped source packages within this compiler input only."""
    packages = defaultdict(list)
    for path, data in files.items():
        if Path(path).name != "package.json":
            continue
        try:
            record = json.loads(data, object_pairs_hook=unique)
        except (ValueError, RecursionError):
            continue
        name = record.get("name") if isinstance(record, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"@[a-z0-9._-]+/[a-z0-9._-]+", name):
            continue
        base = path.removesuffix("package.json")
        if "exports" in record or any(
            key in record for key in ("main", "types", "typings", "typesVersions", "module")
        ):
            base = None
        packages[name].append(base)
    paths = {}
    for name, roots in packages.items():
        if len(roots) != 1:
            continue
        base = roots[0]
        if not base or "*" in base or base + "index.ts" not in files:
            continue
        paths[name] = ["/" + base + "index.ts"]
        paths[name + "/*"] = ["/" + base + "*"]
    return paths


def compile_files(files, *, diagnostics=None, repository=False):
    """Compile one scope in memory. Keep the source snapshot out of SQLite."""
    sources = {}
    config = None
    for path, data in files.items():
        if Path(path).name == "tsconfig.json" and path.count("/") <= (0 if repository else 1):
            try:
                config = [path, data.decode("utf-8-sig")]
            except UnicodeError:
                pass
        if not path.endswith(SUFFIXES):
            continue
        try:
            sources[path] = data.decode().replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeError:
            continue  # The standard parser records the decoding failure.
    result = defaultdict(list)
    if sources:
        output = subprocess.run(
            ["node", str(SCRIPT)],
            input=json.dumps({"sources": sources, "paths": package_paths(files), "config": config}).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=120,
        ).stdout
        report = json.loads(output)
        for path, gaps in report["unresolved"]:
            if path not in sources or not 0 < len(gaps["samples"]) <= min(25, gaps["count"]):
                raise ValueError("Unexpected compiler diagnostics")
            if diagnostics is not None:
                diagnostics[path] = gaps
        for path, src, rel, dst, line in report["edges"]:
            if path not in sources or not rel.startswith("ts_"):
                raise ValueError("Unexpected compiler output")
            result[path].append((src, rel, dst, line))
    return result
