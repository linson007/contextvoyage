"""Plan a single local Java reactor without evaluating build scripts or downloading artifacts."""

import argparse
import hashlib
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Union

from contextvoyage import java_context, java_libraries
from contextvoyage.java_libraries import MIB, snapshot
from contextvoyage.json_util import unique

COORD = re.compile(r"[\w.-]+:[\w.-]+:[\w.-]+")
SOURCE = Path("src/main/java")


def local(root, path):
    if path.resolve() != path or not (path == root or root in path.parents):
        raise ValueError("Build path escapes project or uses a symlink")
    return path


def subproject(root, folder, module):
    if not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", module) or {".", ".."} & set(module.split("/")):
        raise ValueError("Expected a literal subproject directory")
    return local(root, folder / module)


def coordinate(row, props):
    return ":".join(
        java_context.interpolate(row.get(key, ""), props) for key in ("groupId", "artifactId", "version")
    )


@dataclass(frozen=True)
class Dependency:
    target: Union[str, Path]
    exported: bool
    coordinate: str = ""
    exclusions: frozenset = frozenset()


def artifact(coordinate):
    _, name, version = coordinate.split(":")
    return f"{name}-{version}"


@dataclass(frozen=True)
class Managed:
    version: str
    scope: str
    exclusions: frozenset


def descriptors(lock, workspace):
    """Read only hash-verified POMs explicitly approved outside indexed source."""
    if not lock:
        return {}
    if workspace in lock.resolve().parents or lock.parent.is_symlink():
        raise ValueError("Keep the POM lock outside indexed source")
    pins = json.loads(snapshot(lock, MIB), object_pairs_hook=unique)
    if not isinstance(pins, dict) or len(pins) > 256:
        raise ValueError("Expected at most 256 approved POMs")
    remaining = 32 * MIB
    models = {}
    for gav, digest in pins.items():
        if not COORD.fullmatch(gav):
            raise ValueError("Expected group:artifact:version for each POM")
        data = snapshot(lock.parent / (artifact(gav) + ".pom"), min(MIB, remaining))
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Java dependency POM digest mismatch")
        remaining -= len(data)
        models[gav] = java_context.pom(java_context.xml_text(data))
    return models


def exclusions(entry, props):
    excluded = set()
    for row in entry.get("exclusions", ()):
        pair = tuple(
            "*" if row.get(k, "").strip() == "*" else java_context.interpolate(row.get(k, ""), props)
            for k in ("groupId", "artifactId")
        )
        if not all(pair):
            raise ValueError("Unresolved Maven exclusion")
        excluded.add(pair)
    return frozenset(excluded)


def maven(root, gaps, approved, management, *, reactor, transitive):
    models = dict(approved)
    queue = [root] if reactor else []

    def label(folder):
        return str(folder.relative_to(root)) if isinstance(folder, Path) else folder

    while queue:
        folder = queue.pop()
        if folder in models or len(models) - len(approved) >= 256:
            raise ValueError("Repeated or excessive reactor modules")
        file = local(root, folder / "pom.xml")
        model = java_context.pom(java_context.xml_text(snapshot(file, MIB)))
        models[folder] = model
        for module in model["modules"]:
            queue.append(subproject(root, folder, module.strip()))

    effective = {}

    def inherit(folder, trail):
        if folder in effective:
            return effective[folder]
        if folder in trail:
            raise ValueError("Cyclic Maven parents")
        model = models[folder]
        project = model["project"]
        props, managed, dependencies = {}, {}, {}
        if "parent.artifactId" in project:
            relative = project.get("parent.relativePath", "../pom.xml").strip()
            parent = None
            if (
                isinstance(folder, Path)
                and relative
                and re.fullmatch(r"[\w./-]+", relative)
                and not relative.startswith("/")
            ):
                # Normalize .. lexically. Never open or follow an unlisted parent.
                import posixpath

                path = Path(posixpath.normpath(folder / relative))
                parent = path.parent if path.name == "pom.xml" else path
            expected = coordinate(
                {k.removeprefix("parent."): v for k, v in project.items() if k.startswith("parent.")},
                model["properties"],
            )
            if parent not in models and expected in approved:
                parent = expected
            if parent in models:
                gav, context, defaults, inherited = inherit(parent, trail | {folder})
                if gav != expected or not COORD.fullmatch(gav):
                    raise ValueError("Parent POM coordinates do not match")
                props.update(context)
                managed.update(defaults)
                dependencies.update(inherited)
            else:
                gaps.append([label(folder), "parent unavailable"])
        props.update(model["properties"])
        for field in (
            "groupId",
            "artifactId",
            "version",
            "parent.groupId",
            "parent.artifactId",
            "parent.version",
        ):
            props["project." + field] = project.get(field, "")
        for target, rows in ((managed, model["managed"]), (dependencies, model["dependencies"])):
            seen = set()
            for row in rows:
                if row.get("type", "jar").strip() != "jar" or "classifier" in row:
                    gaps.append([label(folder), "unsupported artifact type or classifier"])
                    continue
                key = coordinate(row, props).rsplit(":", 1)[0]
                if not re.fullmatch(r"[\w.-]+:[\w.-]+", key):
                    gaps.append([label(folder), "unresolved coordinates"])
                    continue
                if key in seen:
                    raise ValueError("Duplicate Maven dependency")
                seen.add(key)
                target[key] = row
        effective[folder] = coordinate(project, props), props, managed, dependencies
        return effective[folder]

    by_id = defaultdict(list)
    for folder in models:
        gav = inherit(folder, set())[0]
        if isinstance(folder, str):
            if gav != folder:
                raise ValueError("Approved POM coordinates do not match")
        elif COORD.fullmatch(gav):
            by_id[gav].append(folder)
    for folder in models:
        _, props, managed, dependencies = effective[folder]
        if transitive and isinstance(folder, Path):
            management[folder] = {
                key: Managed(
                    java_context.interpolate(row.get("version", ""), props),
                    java_context.interpolate(row.get("scope", "compile"), props),
                    exclusions(row, props),
                )
                for key, row in managed.items()
            }
        for key, row in dependencies.items():
            entry = {**managed.get(key, {}), **row}
            scope = java_context.interpolate(entry.get("scope", "compile"), props)
            if scope in ("runtime", "test", "system", "import"):
                continue
            gav = coordinate(entry, props)
            if scope not in ("compile", "provided") or not COORD.fullmatch(gav):
                gaps.append([label(folder), "unresolved compile dependency " + key])
            elif len(by_id[gav]) > 1:
                raise ValueError("Ambiguous reactor dependency")
            else:
                optional = java_context.interpolate(entry.get("optional", "false"), props).lower()
                if optional not in ("true", "false"):
                    gaps.append([label(folder), "unresolved optional flag " + key])
                target = by_id[gav][0] if by_id[gav] and isinstance(folder, Path) else gav
                blocked = frozenset()
                if transitive:
                    blocked = exclusions(row, props) | exclusions(managed.get(key, {}), props)
                yield folder, Dependency(target, scope == "compile" and optional == "false", gav, blocked)


def script(root, folder, stem):
    paths = [local(root, folder / (stem + ext)) for ext in (".gradle", ".gradle.kts")]
    files = [p for p in paths if p.is_file()]
    if len(files) > 1:
        raise ValueError("Ambiguous Gradle build script")
    if not files:
        return ""
    source = snapshot(files[0], MIB).decode()
    # Ignore multiline strings even if they contain apparent build logic.
    source = re.sub(r"(?s)(\"{3}|'{3}).*?\1", lambda m: "\n" * m[0].count("\n"), source)
    if re.search(r"\"{3}|'{3}", source):
        raise ValueError("Unterminated Gradle string")
    # Strip comments while preserving quoted literals and source lines.
    return re.sub(
        r"""'[^'\n]*'|"[^"\n]*"|//[^\n]*|/\*.*?\*/""",
        lambda m: "\n" * m[0].count("\n") if m[0].startswith("/") else m[0],
        source,
        flags=re.S,
    )


def catalog(root, gaps):
    file = local(root, root / "gradle/libs.versions.toml")
    if not file.exists():
        return {}
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib
        except ImportError:
            gaps.append([".", "Gradle version catalog requires Python 3.11+ or tomli"])
            return {}
    data = tomllib.loads(snapshot(file, MIB).decode())
    entries = {}
    for key, value in data.get("libraries", {}).items():
        name = "libs." + re.sub("[-_]", ".", key)
        if name in entries:
            raise ValueError("Duplicate version catalog alias")
        if isinstance(value, dict):
            module = value.get("module", f"{value.get('group', '')}:{value.get('name', '')}")
            version = value.get("version", "")
            if isinstance(version, dict):
                version = data.get("versions", {}).get(version.get("ref"), "")
            value = f"{module}:{version}"
        entries[name] = value
    return entries


def gradle(root, gaps):
    settings = script(root, root, "settings")
    if re.search(r"\bprojectDir\b", settings):
        raise ValueError("Remapped Gradle projects are unsupported")
    modules = {":": root}
    for match in re.finditer(r"(?m)^\s*include\b\s*(?:\(([^)]*)\)|([^\n]+))", settings):
        for item in (match[1] or match[2]).split(","):
            name = re.fullmatch(r"""['"]:?(?P<path>[\w.:-]+)['"]""", item.strip())
            if not name:
                if item.strip():
                    gaps.append([".", "dynamic Gradle include skipped"])
                continue
            if len(modules) >= 256:
                raise ValueError("Too many Gradle modules")
            modules[":" + name["path"]] = subproject(root, root, name["path"].replace(":", "/"))
    aliases = catalog(root, gaps)
    for folder in modules.values():
        source = script(root, folder, "build")
        if re.search(r"""(?m)^apply\s+from:\s*['"]dependencies\.gradle['"]\s*$""", source):
            source += "\n" + script(root, folder, "dependencies")
        # Only literal, top-level dependency blocks. Nested closures and
        # conditional code cannot contribute dependencies to this source set.
        depth = 0
        inside = False
        for line in source.splitlines():
            plain = re.sub(r"""'[^']*'|["][^"]*["]""", "''", line)
            if not depth and re.match(r"^\s*dependencies\s*\{", plain):
                inside = True
                line = line.split("{", 1)[1]
                plain = plain.split("{", 1)[1]
                depth = 1
            take = inside and depth == 1 and "{" not in plain
            depth += plain.count("{") - plain.count("}")
            if not depth:
                inside = False
            if not take:
                continue
            for item in line.rstrip().removesuffix("}").split(";"):
                match = re.fullmatch(
                    r"(api|implementation|compileOnly|compileOnlyApi)\b\s*(.*)", item.strip()
                )
                if not match:
                    continue
                exported = match[1] in ("api", "compileOnlyApi")
                arg = match[2].strip()
                if arg.startswith("(") and arg.endswith(")"):
                    arg = arg[1:-1].strip()
                target = re.fullmatch(r"""project\(\s*(?:path\s*[:=]\s*)?['"](:[\w.:-]+)['"]\s*\)""", arg)
                value = aliases.get(arg, arg[1:-1] if re.fullmatch(r"""['"][\w.:-]+['"]""", arg) else "")
                if target and target[1] in modules:
                    yield folder, Dependency(modules[target[1]], exported)
                elif isinstance(value, str) and COORD.fullmatch(value):
                    yield folder, Dependency(value, exported, value)
                else:
                    gaps.append([str(folder.relative_to(root)), "unresolved Gradle compile dependency"])
        if depth:
            gaps.append([str(folder.relative_to(root)), "unbalanced Gradle block"])


def reachable(origin, graph, versions, *, maven_build):
    """Breadth first in declaration order. Exclusion sets belong to paths, not artifacts."""
    queue = deque((edge, (), frozenset()) for edge in graph[origin])
    if len(queue) > 4096:
        raise ValueError("Java dependency traversal limit exceeded")
    selected = set()
    seen = set()
    chosen = {}
    while queue:
        edge, via, blocked = queue.popleft()
        target = edge.target
        if edge.coordinate:
            group, name, version = edge.coordinate.split(":")
            key = f"{group}:{name}"
            if any(pair in blocked for pair in ((group, name), (group, "*"), ("*", name), ("*", "*"))):
                continue
            if via and key in versions:
                managed = versions[key]
                if managed.scope != "compile":
                    continue
                blocked = blocked | managed.exclusions
                if managed.version and managed.version != version:
                    if isinstance(target, Path):
                        raise ValueError("Review conflicting managed Java dependency " + key)
                    version = managed.version
                    target = key + ":" + version
            if chosen.setdefault(key, version) != version:
                if not maven_build:
                    raise ValueError("Resolve competing Gradle versions for " + key)
                continue
        if target == origin or target in via:
            continue
        blocked = blocked | edge.exclusions
        state = (target, blocked)
        if state in seen:
            continue
        if len(via) >= 32 or len(seen) >= 4096:
            raise ValueError("Java dependency traversal limit exceeded")
        seen.add(state)
        if target not in selected:
            selected.add(target)
            yield target, via
        for child in graph.get(target, ()):
            if child.exported:
                if len(queue) >= 4096:
                    raise ValueError("Java dependency traversal limit exceeded")
                queue.append((child, via + (target,), blocked))


def plan(workspace, project, inventory, *, transitive=False, poms=None):
    if Path(project).is_absolute() or ".." in Path(project).parts:
        raise ValueError("Expected a workspace-relative project path")
    root = local(workspace, workspace / project)
    if not root.is_dir() or not isinstance(inventory, dict):
        raise ValueError("Expected project directory and coordinate inventory")
    if poms and not transitive:
        raise ValueError("Use --transitive with --poms")
    approved = descriptors(poms, workspace)
    gaps, links, inherited = [], [], []
    sources, libraries = defaultdict(set), defaultdict(dict)
    maven_build = local(root, root / "pom.xml").is_file()
    graph = defaultdict(list)
    management = {}
    edges = maven(root, gaps, approved, management, reactor=maven_build, transitive=transitive)
    if not maven_build:
        edges = chain(edges, gradle(root, gaps))

    def label(item):
        return str((item / SOURCE).relative_to(workspace)) if isinstance(item, Path) else item

    for folder, edge in edges:
        if isinstance(folder, Path) and not local(root, folder / SOURCE).is_dir():
            continue
        if isinstance(edge.target, Path):
            if (
                not local(root, edge.target / SOURCE).is_dir()
                or label(folder).partition("/")[0] != label(edge.target).partition("/")[0]
            ):
                gaps.append([label(folder), "missing or out-of-scope source root " + label(edge.target)])
                continue
        graph[folder].append(edge)

    for folder, direct in graph.items():
        if not isinstance(folder, Path):
            continue
        unit = label(folder)
        paths = (
            reachable(folder, graph, management.get(folder, {}), maven_build=maven_build)
            if transitive
            else ((edge.target, ()) for edge in direct)
        )
        for target, via in paths:
            if via:
                inherited.append(dict(source=unit, target=label(target), via=[label(x) for x in via]))
            else:
                links.append([unit, label(target)])
            if isinstance(target, Path):
                sources[unit].add(label(target))
                continue
            if target not in inventory:
                gaps.append([unit, "no trusted JAR for " + target])
                continue
            if transitive and target not in approved:
                gaps.append([unit, "no approved POM for " + target])
            name = artifact(target) + ".jar"
            if name in libraries[unit]:
                raise ValueError("Ambiguous JAR filename")
            libraries[unit][name] = inventory[target]
    manifest = {
        "format": "java-build-1",
        "sources": {k: sorted(v) for k, v in sources.items()},
        "libraries": dict(libraries),
    }
    report = dict(
        build="maven" if maven_build else "gradle", dependencies=sorted(links), unresolved=sorted(gaps)
    )
    if transitive:
        report["transitive"] = inherited
    return manifest, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("project", help="Build directory relative to the workspace")
    parser.add_argument(
        "--inventory", type=Path, help="Trusted JSON mapping group:artifact:version to SHA-256"
    )
    parser.add_argument(
        "--transitive", action="store_true", help="Follow exported dependencies and report their paths"
    )
    parser.add_argument(
        "--poms", type=Path, help="Trusted JSON mapping external coordinates to POM SHA-256 digests"
    )
    parser.add_argument("--output", type=Path, help="Create a new classpath file beside the approved JARs")
    args = parser.parse_args()
    root = args.workspace.resolve()
    inventory = {}
    if args.inventory:
        if root in args.inventory.resolve().parents:
            raise ValueError("Keep the trusted inventory outside indexed source")
        inventory = json.loads(snapshot(args.inventory, MIB), object_pairs_hook=unique)
    manifest, report = plan(root, args.project, inventory, transitive=args.transitive, poms=args.poms)
    print(json.dumps(report, indent=2))
    if args.output:
        from tempfile import NamedTemporaryFile
        import os

        directory = args.output.parent.resolve()
        if directory == root or root in directory.parents or args.output.parent.is_symlink():
            raise ValueError("Keep the output outside indexed source")
        with TemporaryDirectory() as tmp, NamedTemporaryFile(dir=directory) as stream:
            stream.write(json.dumps(manifest, sort_keys=True, indent=2).encode())
            stream.flush()
            java_libraries.prepare(Path(stream.name), root, tmp, plans=True)
            os.link(stream.name, args.output)


if __name__ == "__main__":
    main()
