"""Count executed Python statements on changed lines against the original review revision."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = "6e363ea9faefbf9de9ca36b3206d633dd726783b"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def source_lines():
    """Include new paths outside the Git index. Ignore deletions and non-Python files."""
    paths = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "contextvoyage").rglob("*.py")
        if "node_modules" not in p.parts
    )
    original = set(git("ls-tree", "-r", "--name-only", BASE, "--", "contextvoyage").splitlines())
    for name in paths:
        if name not in original:
            yield name, set(range(1, 1 + len((ROOT / name).read_bytes().splitlines())))
            continue
        patch = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", BASE, "--", name)
        yield (
            name,
            {
                int(start) + n
                for start, count in re.findall(r"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", patch, re.MULTILINE)
                for n in range(int(count or 1))
            },
        )


def measure(data):
    files = data["files"]
    changed = dict(source_lines())
    if set(changed) != set(files):
        raise ValueError("Run coverage from the repository root with --source=contextvoyage")
    modules = {}
    for path, lines in changed.items():
        sample = files[path]
        hits = set(sample["executed_lines"])
        missed = set(sample["missing_lines"])
        if hits & missed or len(hits | missed) != sample["summary"]["num_statements"]:
            raise ValueError("Unexpected statement totals")
        modules[path] = {
            "statements": len(hits | missed),
            "missed": len(missed),
            "changed_statements": sorted((hits | missed) & lines),
            "changed_missed": sorted(missed & lines),
        }
    return {"base": BASE, "coverage": data["meta"]["version"], "modules": modules}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Specify the JSON report from Python coverage.")
    print(json.dumps(measure(json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))), indent=2))
