"""Audit Directus literal route labels against the application's own mount table.

This is a post-run check. It cannot replace the frozen results.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def mounts(source):
    controllers = dict(re.findall(r"(?m)^import (\w+) from '\./controllers/([\w-]+)\.js';", source))
    table = {}
    for line, statement in enumerate(source.splitlines(), 1):
        match = re.fullmatch(r"\s*app\.use\('(/[^']*)', (\w+)\);", statement)
        if match and match[2] in controllers:
            path = f"api/src/controllers/{controllers[match[2]]}.ts"
            if path in table:
                raise ValueError(f"Ambiguous mount for {path}")
            table[path] = (line, match[1])
    return table


def audit(spec, recorded, source):
    if spec["revision"] != recorded["revision"]:
        raise ValueError("Revision mismatch")
    table = mounts(source)
    gaps = {(g["path"], g["line"], g["role"]): g for g in recorded["gaps"]}
    rows = []
    for path, sites in spec["files"].items():
        for line, role, expected in sites:
            if role != "handles" or not expected or expected == "unresolved":
                continue
            if path not in table:
                raise ValueError(f"No unambiguous application mount for {path}")
            location, prefix = table[path]
            verb, route = expected.split(" ", 1)
            target = verb + " " + (prefix.rstrip("/") + route).rstrip("/")
            # The frozen report encodes set differences against a singleton label.
            gap = gaps.get((path, line, role), {})
            actual = ({expected} - set(gap.get("missing", []))) | set(gap.get("extra", []))
            rows.append(dict(path=path, line=line, mount_line=location, target=target, actual=sorted(actual)))
    if not rows or len(rows) != recorded["expected"]:
        raise ValueError("Incomplete set of literal registrations")
    return dict(
        scope="Post-run Directus literal registration audit, excluding middleware and nonliteral routes.",
        revision=spec["revision"],
        matched=sum(row["actual"] == [row["target"]] for row in rows),
        expected=len(rows),
        sites=rows,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--repo", type=Path, required=True, help="Local Directus Git repository at the pinned revision"
    )
    args = cli.parse_args()
    labels = Path(__file__).with_name("frozen_sites.json").read_bytes()
    results = json.loads(Path(__file__).with_name("frozen_results.json").read_bytes())
    if hashlib.sha256(labels).hexdigest() != results["labels_sha256"]:
        raise ValueError("Labels differ from the recorded run")
    spec = json.loads(labels)["directus"]
    source = subprocess.check_output(
        ["git", "cat-file", "blob", spec["revision"] + ":api/src/app.ts"], cwd=args.repo
    )
    print(json.dumps(audit(spec, results["projects"]["directus"], source.decode()), indent=2))


if __name__ == "__main__":
    main()
