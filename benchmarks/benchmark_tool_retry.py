"""Compare prompt-only second passes on all 31 QuixBugs JSON tasks without executing programs."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.benchmark_mutations import TASKS, index_programs, select
from benchmarks.benchmark_repairs import EDITS, PIN, git
from benchmarks.benchmark_verified_repairs import ADDITIONAL, FIXES, REMAINING


def alternatives(query):
    words = re.findall("[a-z0-9]+", query.lower())
    return {"words": query, "joined": "_".join(words), "initials": "".join(w[0] for w in words)}


def replay(repo):
    prompts = {
        **TASKS,
        **{name: data[0] for name, data in {**EDITS, **FIXES, **ADDITIONAL, **REMAINING}.items()},
    }
    listed = (
        git(repo, "--no-replace-objects", "ls-tree", "--name-only", PIN + ":json_testcases")
        .decode()
        .splitlines()
    )
    if set(prompts) != {p[:-5] for p in listed if p.endswith(".json")}:
        raise ValueError("Unexpected benchmark inventory")
    rows = {}
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        index_programs(repo, Path(tmp), db)
        for name, prompt in prompts.items():
            responses = {key: select(db, q, True) for key, q in alternatives(prompt).items()}
            rows[name] = {
                key: {"calls": calls, "files": len(found), "hit": name + ".py" in found}
                for key, (found, calls) in responses.items()
            }
    summary = {}
    for key in ("words", "joined", "initials"):
        arms = list(dict.fromkeys(["words", key]))
        summary[key] = {
            "hits": sum(any(row[a]["hit"] for a in arms) for row in rows.values()),
            "calls": sum(len(row[a]["calls"]) for a in arms for row in rows.values()),
        }
    return {"revision": PIN, "summary": summary, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    print(json.dumps(replay(parser.parse_args().repo), indent=2))
