"""Replay recorded QuixBugs edits and check the upstream function ASTs without executing target code."""

import argparse
import ast
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine
from contextvoyage.git_sources import git

PIN = "4257f44b0ff1181dedaedee6a447e133219fcebf"
EDITS = {
    "mergesort": ("merge sort", "len(arr) == 0", "len(arr) <= 1"),
    "bitcount": ("count bits", "n ^= n - 1", "n &= n - 1"),
    "longest_common_subsequence": ("longest common subsequence", "a[1:], b)", "a[1:], b[1:])"),
    "is_valid_parenthesization": ("valid parenthesization", "return True", "return depth == 0"),
    "powerset": ("power set", "return [[first]", "return rest_subsets + [[first]"),
}


def executable(source):
    tree = ast.parse(source)
    tree.body = [
        n
        for n in tree.body
        if not (
            isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
        )
    ]
    return ast.dump(tree)


def replay(repo):
    results = {}
    with TemporaryDirectory() as folder, closing(sqlite3.connect(":memory:")) as db:
        root = Path(folder)
        for raw in git(repo, "ls-tree", "--name-only", PIN + ":python_programs").decode().splitlines():
            if raw.endswith(".py") and Path(raw).name == raw:
                (root / raw).write_bytes(git(repo, "show", PIN + ":python_programs/" + raw))
        engine.index(db, root, code=True, region_chunks=True)
        for name, (query, old, new) in EDITS.items():
            path = name + ".py"
            request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "locate_code",
                    "arguments": {"query": query, "kind": "planned", "limit": 1},
                },
            }
            reply = engine.dispatch(db, request, compact=True)
            hits = json.loads(reply["result"]["content"][0]["text"])["matches"]
            original = (root / path).read_text()
            edited = original.replace(old, new, 1)
            reference = git(repo, "show", PIN + ":correct_python_programs/" + path).decode()
            results[name] = {
                "first_file": bool(hits and hits[0]["path"] == path),
                "changed": original != edited,
                "reference_ast": executable(edited) == executable(reference),
                "upstream_cases": len(
                    git(repo, "show", PIN + ":json_testcases/" + name + ".json").splitlines()
                ),
            }
    return {"revision": PIN, "repairs": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    print(json.dumps(replay(parser.parse_args().repo), indent=2))
