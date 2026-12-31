"""Compare frozen injection sites with network-isolated application containers."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import benchmark_injections as injections
from benchmarks import container_runtime as runtime
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import __version__, engine, graph, web


def framework(repo, name, spec, observations, dashboard):
    labels = injections.PROJECTS[name]
    if labels["revision"] != spec["revision"] or labels["repo"] != spec["repo"]:
        raise ValueError("Revision differs from the source benchmark")
    result = injections.check(repo, labels, dashboard)
    rows = result["cases"]
    if len(observations) != len(rows) or result["errors"]:
        raise ValueError("Incomplete observations or source errors")
    for row, observed in zip(rows, observations):
        if len(observed) != 3 or observed[:2] != ["DV", row["source"]]:
            raise ValueError("Unexpected runtime consumer")
        row["runtime"] = observed[2]
        row["source_match"] = row["matched"]
        row["matched"] = row["source_match"] and row["target"] == row["runtime"]
    return result


def bindings(spec, case, observations):
    if not observations or observations[0] != ["BOOT", spec["boot"], case["profile"]]:
        raise ValueError("Unexpected Boot version or effective profile")
    rows = iter(observations[1:])
    results = {}
    for site in [*spec["sites"], *spec.get("controls", [])]:
        present = site.partition(":")[0] in case["active"]
        owner = next(rows, [])
        if not present:
            if owner != ["ABSENT", site]:
                raise ValueError("Expected an absent bean: " + site)
            results[site] = None
            continue
        if len(owner) != 3 or owner[:2] != ["PRESENT", site]:
            raise ValueError("Missing active bean: " + site)
        if site not in spec["sites"]:
            results[site] = owner[2]
            continue
        row = next(rows, [])
        if len(row) != 6 or row[:2] != ["DV", site] or not all(row[2:]):
            raise ValueError("Missing dependency: " + site)
        results[site] = {"bean": row[2], "type": row[3], "factory_class": row[4], "factory_method": row[5]}
    if next(rows, None) is not None:
        raise ValueError("Unexpected extra observations")
    return results


def factory_citation(root, groups, actual):
    """Map the runtime factory to one source method. Bean names alone cannot identify its configuration."""
    from contextvoyage.languages import field, parser, text

    owner = actual["factory_class"]
    if not re.fullmatch(r"(?:\w+\.)*\w+(?:\$\w+)*", owner):
        raise ValueError("Unexpected factory name")
    package, _, nested = owner.rpartition(".")
    classes = nested.split("$")
    relative = owner.partition("$")[0].replace(".", "/") + ".java"
    matches = [group + "/" + relative for group in groups if (root / group / relative).is_file()]
    if len(matches) != 1:
        raise ValueError("Expected one factory file for " + owner)
    path = matches[0]
    data = (root / path).read_bytes()
    tree = parser("java").parse(data)
    scope = tree.root_node
    declared = [
        text(item.named_children[-1]) for item in scope.named_children if item.type == "package_declaration"
    ]
    if scope.has_error or declared != ([package] if package else []):
        raise ValueError("Check factory package and syntax")
    for name in classes:
        choices = [
            c
            for c in scope.named_children
            if c.type == "class_declaration" and text(field(c, "name")) == name
        ]
        if len(choices) != 1:
            raise ValueError("Missing or ambiguous factory class")
        scope = field(choices[0], "body")
    methods = [
        m
        for m in scope.named_children
        if m.type == "method_declaration" and text(field(m, "name")) == actual["factory_method"]
    ]
    if len(methods) != 1:
        raise ValueError("Missing or overloaded factory method")
    return {"path": path, "line": methods[0].start_point.row + 1, "digest": hashlib.sha256(data).hexdigest()}


def outcome(actual, info, citation):
    positive = info.get("status") == "matched"
    if not actual:
        return "inactive_prediction" if positive else "inactive_unselected"
    if not positive:
        return "unresolved"
    if (
        info.get("bean") != actual["bean"]
        or info.get("origin") != "factory"
        or info.get("provider") != citation
    ):
        return "wrong"
    return "matched"


def call(db, path, line, method):
    rows = db.execute(
        """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
        WHERE rel='java_calls' AND path=? AND line=?""",
        (path, line),
    )
    facts = [
        graph.fact(db, row, {})
        for row in rows
        if row[2].split(".java.", 1)[-1].partition("(")[0].rsplit(".", 1)[-1] == method
    ]
    return facts[0] if len(facts) == 1 else {}


def factory_inventory(root, groups, registrations, profile, flags):
    """Attach only the registry's class and method names to unambiguous local source files."""
    from collections import defaultdict
    from contextvoyage.languages import field, parser, text

    owners = defaultdict(set)
    for row in registrations:
        if len(row) != 3 or row[0] != "FACTORY" or not all(row[1:]):
            raise ValueError("Expected a factory registration")
        owners[row[1]].add(row[2])
    packages = {owner.rpartition(".")[0] for owner in owners}
    paths = defaultdict(list)

    def collect(scope, prefix, path):
        for item in scope.named_children:
            if item.type == "class_declaration":
                owner = prefix + text(field(item, "name"))
                if owner in owners:
                    paths[owner].append(path)
                collect(field(item, "body"), owner + "$", path)

    grammar = parser("java")
    for group in groups:
        for path in sorted((root / group).rglob("*.java")):
            package = ".".join(path.relative_to(root / group).parent.parts)
            if package not in packages:
                continue
            tree = grammar.parse(path.read_bytes())
            declared = [
                text(t.named_children[-1])
                for t in tree.root_node.named_children
                if t.type == "package_declaration"
            ]
            if not tree.root_node.has_error and declared == ([package] if package else []):
                collect(tree.root_node, package + "." if package else "", path)
    files = {}
    for owner, choices in sorted(paths.items()):
        if len(choices) != 1:
            continue
        path = choices[0]
        record = files.setdefault(
            path.relative_to(root).as_posix(),
            dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), classes={}),
        )
        record["classes"][owner] = sorted(owners[owner])
    if not files:
        raise ValueError("No matching source registrations")
    return dict(
        profile=profile, properties_sha256=hashlib.sha256(flags.read_bytes()).hexdigest(), files=files
    )


def spring(name, spec, work, runs, dashboard, assisted=False, closed=False):
    if len(runs) != len(spec["runs"]):
        raise ValueError("Missing Spring configurations")
    root = work / "source"
    home = work / "home"
    groups = [name + "/" + m + "/src/main/java" for m in spec["modules"]]
    prefix = groups[0] + "/" + spec["package"]
    options = dict(java_modules=True, java_groups=[",".join(groups)] if len(groups) > 1 else [])
    key = web.Workspace(home, demo=False).add(root, {}, **options)["key"]
    report = dict(revision=spec["revision"], boot=spec["boot"], runs=[])
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        for case, observations in zip(spec["runs"], runs):
            actual = bindings(spec, case, [row for row in observations if row[0] != "FACTORY"])
            flags = work / "flags.json"
            flags.write_text(json.dumps(case["properties"]))
            inventory = None
            if assisted:
                rows = [row for row in observations if row[0] == "FACTORY"]
                data = factory_inventory(root, groups, rows, case["profile"], flags)
                inventory = work / "registrations.json"
                inventory.write_text(json.dumps(data, sort_keys=True))
            engine.index(
                db,
                root,
                profile=case["profile"],
                spring_properties=flags,
                spring_factories=inventory,
                spring_closed_world=closed,
                code=True,
                **options,
            )
            status = graph.index_status(db)
            if status["parse_errors"]:
                raise ValueError("Source errors")
            browser = pending = None
            results = []
            for site, (file, line, method, declaration, n) in spec["sites"].items():
                path = prefix + file
                if "." + method + "(" not in (root / path).read_text().splitlines()[line - 1]:
                    raise ValueError("Check frozen source line: " + path)
                fact = call(db, path, line, method)
                info = fact.get("spring_injection", {})
                citation = factory_citation(root, groups, actual[site]) if actual[site] else None
                result = outcome(actual[site], info, citation)
                results.append(
                    dict(
                        site=site,
                        runtime=actual[site],
                        factory_source=citation,
                        original_label_agrees=(
                            citation["path"] == prefix + declaration and citation["line"] == n
                        )
                        if citation
                        else None,
                        predicted=info.get("bean"),
                        factory_inventory=info.get("factory_inventory", False),
                        closed_world=info.get("closed_world", False),
                        status=info.get("status", "no_injection" if fact else "no_call"),
                        outcome=result,
                    )
                )
                if result == "unresolved" and info.get("status") == "conditional" and not pending:
                    pending = (
                        path,
                        line,
                        dict(
                            spring=dict(
                                start=fact["source"],
                                end=fact["target"],
                                conditional=True,
                                **info["injection"],
                            )
                        ),
                    )
                if result == "matched" and not browser:
                    browser = (
                        path,
                        line,
                        dict(
                            spring=dict(
                                start=fact["source"],
                                end=fact["target"],
                                bean=info["bean"],
                                inventory=assisted,
                                closed=closed,
                                dynamic=info["implementation"] == "dynamic",
                                **citation,
                            )
                        ),
                    )
            widths = []
            if dashboard:
                file, line, *_ = next(iter(spec["sites"].values()))
                file, line, attribution = browser or pending or (prefix + file, line, None)
                widths = enterprise.dashboard(root, home, key, {"files": {file: [[line]]}}, attribution)
            report["runs"].append(
                dict(
                    profile=case["profile"],
                    properties=case["properties"],
                    files=status["files"],
                    inventory_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest()
                    if inventory
                    else None,
                    unresolved_calls=status["java_unresolved_calls"]["count"],
                    results=results,
                    controls={s: actual[s] for s in spec.get("controls", [])},
                    dashboard_widths=widths,
                    provider_checked=bool(dashboard and browser),
                    conditional_checked=bool(dashboard and not browser and pending),
                )
            )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing sources and server archive")
    parser.add_argument(
        "--run", action="store_true", required=True, help="Build and run third-party applications with Docker"
    )
    parser.add_argument("--dashboard", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--closed-world",
        action="store_true",
        help="Assume a complete source context without runtime registrations",
    )
    modes.add_argument(
        "--with-factories",
        action="store_true",
        help="Assist Spring inference with the context's factory registrations",
    )
    parser.add_argument("--strict", action="store_true", help="Fail for unresolved or incorrect selections")
    args = parser.parse_args()
    cache = args.root.resolve()
    if args.fetch:
        cache.mkdir(parents=True, exist_ok=True)
    before = fingerprint()
    projects = {}
    gaps = False
    for name, spec in runtime.manifest().items():
        print(name, file=sys.stderr)
        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            repo, image = runtime.prepare(cache, name, spec, work, args.fetch)
            if "modules" in spec:
                runs = [runtime.observe(image, runtime.arguments(spec, case)) for case in spec["runs"]]
                project = spring(
                    name, spec, work, runs, args.dashboard, args.with_factories, args.closed_world
                )
                gaps |= any(
                    r["outcome"] not in ("matched", "inactive_unselected")
                    for run in project["runs"]
                    for r in run["results"]
                )
            else:
                project = framework(repo, name, spec, runtime.observe(image), args.dashboard)
                gaps |= not all(row["matched"] for row in project["cases"])
            if args.dashboard and any(
                r["dashboard_widths"] != [1350, 390] for r in project.get("runs", [project])
            ):
                raise ValueError("Missing desktop or mobile check")
            projects[name] = project
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    print(
        json.dumps(
            dict(
                version=__version__,
                analyzer_sha256=before,
                inputs_sha256=runtime.INPUTS,
                with_factories=args.with_factories,
                closed_world=args.closed_world,
                projects=projects,
            ),
            indent=2,
        )
    )
    if args.strict and gaps:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
