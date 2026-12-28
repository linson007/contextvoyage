"""Plan a single local Java reactor without evaluating build scripts or downloading artifacts."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from depvoyage import java_context, java_libraries
from depvoyage.java_libraries import MIB, snapshot
from depvoyage.json_util import unique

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


def maven(root, gaps):
    models = {}
    queue = [root]
    while queue:
        folder = queue.pop()
        if folder in models or len(models) >= 256:
            raise ValueError("Repeated or excessive reactor modules")
        file = local(root, folder / "pom.xml")
        model = java_context.pom(snapshot(file, MIB).decode())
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
            if relative and re.fullmatch(r"[\w./-]+", relative) and not relative.startswith("/"):
                # Normalize .. lexically. Never open or follow an unlisted parent.
                import posixpath

                path = Path(posixpath.normpath(folder / relative))
                parent = path.parent if path.name == "pom.xml" else path
            if parent in models:
                gav, context, defaults, inherited = inherit(parent, trail | {folder})
                expected = coordinate(
                    {k.removeprefix("parent."): v for k, v in project.items() if k.startswith("parent.")},
                    model["properties"],
                )
                if gav != expected or not COORD.fullmatch(gav):
                    raise ValueError("Parent POM coordinates do not match")
                props.update(context)
                managed.update(defaults)
                dependencies.update(inherited)
            else:
                gaps.append([str(folder.relative_to(root)), "parent unavailable"])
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
                    gaps.append([str(folder.relative_to(root)), "unsupported artifact type or classifier"])
                    continue
                key = coordinate(row, props).rsplit(":", 1)[0]
                if not re.fullmatch(r"[\w.-]+:[\w.-]+", key):
                    gaps.append([str(folder.relative_to(root)), "unresolved coordinates"])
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
        if COORD.fullmatch(gav):
            by_id[gav].append(folder)
    for folder in models:
        _, props, managed, dependencies = effective[folder]
        for key, row in dependencies.items():
            entry = {**managed.get(key, {}), **row}
            scope = java_context.interpolate(entry.get("scope", "compile"), props)
            if scope in ("runtime", "test", "system", "import"):
                continue
            gav = coordinate(entry, props)
            if scope not in ("compile", "provided") or not COORD.fullmatch(gav):
                gaps.append([str(folder.relative_to(root)), "unresolved compile dependency " + key])
            elif len(by_id[gav]) > 1:
                raise ValueError("Ambiguous reactor dependency")
            else:
                yield folder, by_id[gav][0] if by_id[gav] else gav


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
                    r"(?:api|implementation|compileOnly|compileOnlyApi)\b\s*(.*)", item.strip()
                )
                if not match:
                    continue
                arg = match[1].strip()
                if arg.startswith("(") and arg.endswith(")"):
                    arg = arg[1:-1].strip()
                target = re.fullmatch(r"""project\(\s*(?:path\s*[:=]\s*)?['"](:[\w.:-]+)['"]\s*\)""", arg)
                value = aliases.get(arg, arg[1:-1] if re.fullmatch(r"""['"][\w.:-]+['"]""", arg) else "")
                if target and target[1] in modules:
                    yield folder, modules[target[1]]
                elif isinstance(value, str) and COORD.fullmatch(value):
                    yield folder, value
                else:
                    gaps.append([str(folder.relative_to(root)), "unresolved Gradle compile dependency"])
        if depth:
            gaps.append([str(folder.relative_to(root)), "unbalanced Gradle block"])


def plan(workspace, project, inventory):
    if Path(project).is_absolute() or ".." in Path(project).parts:
        raise ValueError("Expected a workspace-relative project path")
    root = local(workspace, workspace / project)
    if not root.is_dir() or not isinstance(inventory, dict):
        raise ValueError("Expected project directory and coordinate inventory")
    gaps, links = [], []
    sources, libraries = defaultdict(set), defaultdict(dict)
    resolver = maven if local(root, root / "pom.xml").is_file() else gradle
    for folder, target in resolver(root, gaps):
        if not local(root, folder / SOURCE).is_dir():
            continue
        unit = str((folder / SOURCE).relative_to(workspace))
        if isinstance(target, Path):
            dep = str((target / SOURCE).relative_to(workspace))
            if not local(root, target / SOURCE).is_dir() or unit.partition("/")[0] != dep.partition("/")[0]:
                gaps.append([unit, "missing or out-of-scope source root " + dep])
                continue
            sources[unit].add(dep)
            links.append([unit, dep])
        else:
            links.append([unit, target])
            if target not in inventory:
                gaps.append([unit, "no trusted JAR for " + target])
                continue
            _, artifact, version = target.split(":")
            name = f"{artifact}-{version}.jar"
            if name in libraries[unit]:
                raise ValueError("Ambiguous JAR filename")
            libraries[unit][name] = inventory[target]
    manifest = {
        "format": "java-build-1",
        "sources": {k: sorted(v) for k, v in sources.items()},
        "libraries": dict(libraries),
    }
    return manifest, dict(build=resolver.__name__, dependencies=sorted(links), unresolved=sorted(gaps))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("project", help="Build directory relative to the workspace")
    parser.add_argument(
        "--inventory", type=Path, help="Trusted JSON mapping group:artifact:version to SHA-256"
    )
    parser.add_argument("--output", type=Path, help="Create a new classpath file beside the approved JARs")
    args = parser.parse_args()
    root = args.workspace.resolve()
    inventory = {}
    if args.inventory:
        if root in args.inventory.resolve().parents:
            raise ValueError("Keep the trusted inventory outside indexed source")
        inventory = json.loads(snapshot(args.inventory, MIB), object_pairs_hook=unique)
    manifest, report = plan(root, args.project, inventory)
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
