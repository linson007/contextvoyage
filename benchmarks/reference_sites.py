"""Produce a deterministic reference set from pinned source without importing ContextVoyage.

Only read trusted, clean snapshots. No build, module import or service startup.
"""

import argparse
import ast
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

REPOS = {
    "openmrs": ("openmrs/openmrs-core", "29ee09c12267235598a3673779b7a0a7dae23fbd"),
    "netbox": ("netbox-community/netbox", "d0ccb7fe26ce1ce9397ea8c2a02857287a751dd1"),
    "nodebb": ("NodeBB/NodeBB", "b80642d60afaf5a097239e4abb6fccec7978275d"),
    "directus": ("directus/directus", "7ef25318fc81c6d713b03e8ba2cc78ee1989facf"),
}
SEED = "enterprise-2026-12-28"


def java(root):
    """Single-invocation lines using a unique static method on an explicitly imported class."""
    base = "api/src/main/java/"
    sources = {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted((root / base).rglob("*.java"))
        if not p.is_symlink()
    }
    methods = {}
    for path, src in sources.items():
        names = re.findall(r"(?m)^\s*public\s+static\s+[\w<>,. ?\[\]]+\s+(\w+)\s*\(", src)
        methods[path] = {name for name, n in Counter(names).items() if n == 1}
    for path, src in sources.items():
        imports = {
            imp.rsplit(".", 1)[1]: base + imp.replace(".", "/") + ".java"
            for imp in re.findall(r"(?m)^import (org\.openmrs\.[\w.]+);", src)
        }
        for n, line in enumerate(src.splitlines(), 1):
            if line.lstrip().startswith(("/", "*", "@")) or line.count("(") != 1 or not line.endswith(";"):
                continue
            match = re.search(r"(?<![\w.])([A-Z]\w*)\.(\w+)\(", line)
            if not match or '"' in line[: match.start()]:
                continue
            owner, method = match.groups()
            dest = imports.get(owner)
            if method in methods.get(dest, ()):
                yield path, n, "java_calls", f"java:{dest}.{owner}.{method}"
            elif owner in {"Collections", "Arrays", "Math", "Integer", "String"}:
                yield path, n, "java_calls", None


def python(root):
    """Resolve absolute imports to actual top-level function declarations using the stdlib AST."""
    definitions, trees = {}, {}
    for file in sorted((root / "netbox").rglob("*.py")):
        if file.is_symlink() or {"tests", "migrations"} & set(file.relative_to(root).parts):
            continue
        path = file.relative_to(root).as_posix()
        tree = ast.parse(file.read_bytes())
        trees[path] = tree
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions[path, node.name] = f"python:{path}.{node.name}"
    for path, tree in trees.items():
        aliases = {}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and not node.level:
                module = "netbox/" + node.module.replace(".", "/") + ".py"
                for alias in node.names:
                    aliases[alias.asname or alias.name] = definitions.get((module, alias.name))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = list(ast.walk(fn))
            if any(
                isinstance(n, (ast.Lambda, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                for n in body[1:]
            ):
                continue
            shadow = {n.arg for n in body if isinstance(n, ast.arg)}
            shadow.update(n.id for n in body if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
            calls = [n for n in body if isinstance(n, ast.Call) and n.lineno >= fn.body[0].lineno]
            counts = Counter(c.lineno for c in calls)
            for call in calls:
                if counts[call.lineno] != 1 or not isinstance(call.func, ast.Name):
                    continue
                name = call.func.id
                if name in shadow:
                    continue
                if aliases.get(name):
                    yield path, call.lineno, "py_calls", aliases[name]
                elif (
                    name in {"len", "getattr", "isinstance", "enumerate", "set", "str"}
                    and name not in aliases
                ):
                    yield path, call.lineno, "py_calls", None


def express(root, directory, extension):
    """Router-local registrations with one explicit in-file mount if present."""
    for file in sorted((root / directory).glob("*." + extension)):
        if file.is_symlink() or ".test." in file.name:
            continue
        src = file.read_text(encoding="utf-8")
        path = file.relative_to(root).as_posix()
        mounts = re.findall(r"(?m)^[ \t]*app\.use\(([^,\n]+), router\);", src)
        mount = mounts[0] if mounts else "''"
        prefix = mount[1:-1] if re.fullmatch(r"""['"][^'"]*['"]""", mount) else None
        for match in re.finditer(r"(?m)^[ \t]*(router|app)\.(\w+)\(\s*", src):
            receiver, method = match.groups()
            line = src.count("\n", 0, match.start()) + 1
            if method == "use":
                yield path, line, "handles", None
            elif receiver == "router" and method in {
                "get",
                "post",
                "delete",
                "put",
                "patch",
                "head",
                "options",
                "search",
            }:
                arg = re.match(r"""['"](/[^'"\\]*)['"]\s*,""", src[match.end() :])
                if prefix is None or not arg:
                    yield path, line, "handles", "unresolved"
                else:
                    target = (prefix + arg[1]).rstrip("/") or "/"
                    yield path, line, "handles", f"route:{method.upper()} {target}"


def select(rows, revision):
    """Select by site identity without consulting the analyzer or target values."""
    groups = defaultdict(list)
    seen = set()
    for path, line, relation, target in rows:
        identity = f"{SEED}:{revision}:{path}:{line}:{relation}"
        if identity in seen:
            raise ValueError("Duplicate reference site")
        seen.add(identity)
        key = "negative" if target is None else "dynamic" if target == "unresolved" else "positive"
        groups[key].append((hashlib.sha256(identity.encode()).digest(), path, line, relation, target))
    selected = defaultdict(list)
    for group, limit in (("positive", 24), ("negative", 6), ("dynamic", 6)):
        for _, path, line, relation, target in sorted(groups[group])[:limit]:
            selected[path].append([line, relation, target])
    return {
        "population": {k: len(v) for k, v in groups.items()},
        "files": {p: sorted(rows) for p, rows in sorted(selected.items())},
    }


def compare(files, observations):
    """Score exact sets by site. Missing rows cannot count as correct abstentions."""
    predicted = {}
    for path, line, role, targets in observations:
        key = (path, line, role)
        if key in predicted:
            raise ValueError("Duplicate prediction")
        predicted[key] = set(targets)
    correct = flagged = false_links = unexpected_targets = 0
    misses = []
    for path, sites in files.items():
        for line, role, target in sites:
            key = (path, line, role)
            if key not in predicted:
                raise ValueError("Missing prediction")
            actual = predicted.pop(key)
            expected = {target} if target else set()
            if not expected:
                false_links += bool(actual)
            elif target == "unresolved":
                flagged += actual == expected
            else:
                correct += actual == expected
            unexpected_targets += len(actual - expected)
            if actual != expected:
                misses.append(
                    dict(
                        path=path,
                        line=line,
                        role=role,
                        missing=sorted(expected - actual),
                        extra=sorted(actual - expected),
                    )
                )
    if predicted:
        raise ValueError("Unexpected prediction")
    return dict(
        correct=correct,
        flagged=flagged,
        false_links=false_links,
        unexpected_targets=unexpected_targets,
        misses=misses,
    )


def generate(root):
    result = {}
    for key, (repo, revision) in REPOS.items():
        checkout = root / key
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout).decode().strip()
        if head != revision or subprocess.check_output(
            ["git", "status", "--porcelain", "--ignored", "--untracked-files=all"], cwd=checkout
        ):
            raise ValueError(f"Expected clean {repo} at {revision}")
        if key == "openmrs":
            rows = java(checkout)
        elif key == "netbox":
            rows = python(checkout)
        elif key == "directus":
            rows = express(checkout, "api/src/controllers", "ts")
        else:
            rows = express(checkout, "src/routes", "js")
        result[key] = dict(
            repo=repo, revision=revision, java_modules=key == "openmrs", **select(rows, revision)
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    print(json.dumps(generate(parser.parse_args().root), indent=2, sort_keys=True))
