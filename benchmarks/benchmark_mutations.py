"""Paired, bounded repair search on reviewed QuixBugs functions. Run only in isolation."""

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.benchmark_repairs import PIN, executable
from contextvoyage import engine
from contextvoyage.git_sources import git

TASKS = {
    "find_in_sorted": "binary search sorted array",
    "gcd": "greatest common divisor",
    "levenshtein": "edit distance between strings",
    "max_sublist_sum": "maximum sum contiguous sublist",
    "quicksort": "quick sort duplicate values",
    "sieve": "prime numbers sieve",
    "lis": "longest increasing subsequence",
    "find_first_in_sorted": "first index sorted array",
    "to_base": "integer base conversion",
}

RUNNER = """
import json,sys
source,name,cases=json.load(sys.stdin)
scope={}
exec(source,scope)
for inputs,expected in cases:
    actual=scope[name](*inputs)
    if name=="hanoi":
        actual=list(map(list,actual))
    if name=="sqrt" and abs(actual-expected)<=inputs[-1]:
        continue
    if name in ("kheapsort","flatten"):
        actual=list(actual)
    if actual!=expected:
        sys.exit(1)
"""


def passes(source, name, cases):
    try:
        return (
            subprocess.run(
                [sys.executable, "-I", "-S", "-c", RUNNER],
                input=json.dumps([source, name, cases]),
                text=True,
                capture_output=True,
                check=False,
                timeout=3,
            ).returncode
            == 0
        )
    except subprocess.TimeoutExpired:
        return False


def proposals(source):
    for pattern, replacement in [
        (r" > ", " >= "),
        (r" < ", " <= "),
        (r" <= ", " < "),
        (r"\bany\(", "all("),
        (r"return 1 \+ ", "return "),
        (r"\((\w+ % \w+), (\w+)\)", r"(\2, \1)"),
        (r"\((\w+), (\w+)\)", r"(\1 + 1, \2)"),
        (r"(\w+) = (\w+ \+ \w+)$", r"\1 = max(0, \2)"),
        (r"(\w+) = (\w+ \+ \w+)$", r"\1 = max(\1, \2)"),
        (r"= (\w+) \+ (\w+\[\w+\])$", r"= \2 + \1"),
    ]:
        for m in re.finditer(pattern, source.split('"""')[0], re.MULTILINE):
            if "def " in source[source.rfind("\n", 0, m.start()) + 1 : m.start()]:
                continue
            yield source[: m.start()] + m.expand(replacement) + source[m.end() :]


def select(db, query, filtered=False):
    """Choose and execute at most two compact retrieval tools and a digest-bound read."""
    from benchmarks.benchmark_tool_choice import choose

    tools = engine.dispatch(db, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, compact=True)["result"][
        "tools"
    ]
    remaining = tools.copy()
    if filtered:
        remaining = [
            t
            for t in tools
            if "query" in t["inputSchema"]["properties"]
            and set(t["inputSchema"]["required"]) <= {"query"}
            and t["name"] in ("search_code", "locate_code", "list_symbols")
        ]
    calls = []

    def call(name, **args):
        calls.append(name)
        reply = engine.dispatch(
            db,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
            compact=True,
        )["result"]
        if reply.get("isError"):
            raise ValueError("Unexpected tool error")
        return json.loads(reply["content"][0]["text"])

    for _ in range(2):
        name = choose(["Where is the implementation of " + query + "?"], remaining)[0]
        remaining = [t for t in remaining if t["name"] != name]
        if name not in ("list_symbols", "search_code", "locate_code", "index_status"):
            return {}, calls
        args = {} if name == "index_status" else {"query": query, "limit": 3}
        if name == "locate_code":
            args["kind"] = "planned"
        matches = call(name, **args).get("matches", [])
        if not matches:
            continue
        read = choose(["Read source lines from a file at the given revision"], tools)[0]
        if read != "file_at":
            return {}, calls
        snippets = {}
        for hit in matches:
            if hit.get("digest") and hit["path"] not in snippets:
                page = call(read, path=hit["path"], revision_id=hit["digest"], line=1, count=25)
                if not page["clipped"]:
                    snippets[hit["path"]] = "\n".join(page["untrusted_lines"])
        if snippets:
            return snippets, calls
    return {}, calls


def index_programs(repo, root, db):
    for file in (
        git(repo, "--no-replace-objects", "ls-tree", "--name-only", PIN + ":python_programs")
        .decode()
        .splitlines()
    ):
        if re.fullmatch(r"\w+\.py", file):
            (root / file).write_bytes(
                git(repo, "--no-replace-objects", "show", PIN + ":python_programs/" + file)
            )
    engine.index(db, root, code=True, region_chunks=True)


def trial(repo, autonomous=False):
    rows = {}
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        root = Path(tmp)
        index_programs(repo, root, db)
        for name, query in TASKS.items():
            terms = query.split()
            lexical = sorted(
                root.glob("*.py"), key=lambda p: (-sum(t in p.read_text().lower() for t in terms), p.name)
            )
            reply = engine.dispatch(
                db,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "locate_code",
                        "arguments": {"kind": "planned", "query": query, "limit": 3},
                    },
                },
                compact=True,
            )
            planned = json.loads(reply["result"]["content"][0]["text"])["matches"]
            cases = list(
                map(
                    json.loads,
                    git(
                        repo, "--no-replace-objects", "show", PIN + ":json_testcases/" + name + ".json"
                    ).splitlines(),
                )
            )
            source = (root / (name + ".py")).read_text()
            if passes(source, name, cases):
                raise ValueError(name)
            rows[name] = {"cases": len(cases)}
            arms = [
                ("lexical", [p.name for p in lexical[:3]]),
                ("planned", [p["path"] for p in planned]),
            ]
            if autonomous:
                selections = {
                    arm: select(db, query, filtered)
                    for arm, filtered in (("selector", False), ("filtered", True))
                }
                arms.extend((arm, list(pair[0])) for arm, pair in selections.items())
            for arm, paths in arms:
                row = rows[name][arm] = {"paths": paths, "attempts": 0, "passed": False}
                if arm in ("selector", "filtered"):
                    snippets, calls = selections[arm]
                    row["calls"] = calls
                # Only an edit to the imported module can affect these single-file tests.
                if name + ".py" not in paths:
                    continue
                editable = source
                if arm in ("selector", "filtered"):
                    snippet = snippets[name + ".py"]
                    if not source.startswith(snippet):
                        raise ValueError("Source changed")
                    editable = snippet.split('"""')[0]
                for edit in list(proposals(editable))[:12]:
                    candidate = edit + source[len(editable) :]
                    row["attempts"] += 1
                    if passes(candidate, name, cases[::2]):
                        row["passed"] = passes(candidate, name, cases)
                        ref = git(
                            repo,
                            "--no-replace-objects",
                            "show",
                            PIN + ":correct_python_programs/" + name + ".py",
                        ).decode()
                        row["reference_ast"] = executable(candidate) == executable(ref)
                        break
    return {"revision": PIN, "results": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument(
        "--run",
        action="store_true",
        required=True,
        help="Execute pinned third-party programs and mutations on a disposable worker",
    )
    parser.add_argument("--autonomous", action="store_true")
    args = parser.parse_args()
    print(json.dumps(trial(args.repo, args.autonomous), indent=2))
