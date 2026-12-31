"""Count build-plan coverage on pinned checkouts. These counts are not correctness labels."""

import argparse
import json
from pathlib import Path

from benchmarks import benchmark_bytecode, benchmark_enterprise, bytecode_reference
from contextvoyage import __version__, java_build, java_libraries


def measure(home, project, inventory):
    plan, report = java_build.plan(home, project, inventory)
    modules = sum(len(deps) for deps in plan["sources"].values())
    matched = {name for jars in plan["libraries"].values() for name in jars}
    java_libraries.source_plan(plan["sources"])
    return dict(
        build=report["build"],
        consumers_with_source_links=len(plan["sources"]),
        source_links=modules,
        matched_archives=sorted(matched),
        diagnostics=len(report["unresolved"]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("enterprise", type=Path)
    parser.add_argument("bytecode", type=Path)
    args = parser.parse_args()
    results = {}
    sites = benchmark_enterprise.LABELS
    labels = json.loads(sites.read_bytes()) | json.loads(
        sites.with_name("enterprise_holdout.json").read_bytes()
    )
    for key in ("fineract", "mall", "shopizer", "jhipster", "killbill"):
        spec = labels[key]
        root = args.enterprise.resolve()
        benchmark_enterprise.verify(root / key, spec)
        results[key] = dict(revision=spec["revision"], **measure(root, key, {}))
    projects, _ = benchmark_bytecode.locked()
    for key, project in projects.items():
        root = args.bytecode.resolve()
        bytecode_reference.verify(root, key, project)
        inventory = {k: project["sha256"][k] for k in project["libraries"]}
        results[key] = dict(revision=project["revision"], **measure(root, key, inventory))
    print(json.dumps(dict(version=__version__, projects=results), indent=2))


if __name__ == "__main__":
    main()
