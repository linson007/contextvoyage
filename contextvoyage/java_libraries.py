"""Prepare explicit, hash-pinned Java libraries. Never pass an original JAR to javac."""

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from contextvoyage.json_util import unique

MIB = 1024 * 1024


def snapshot(path, limit):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("Expected a regular, size-limited Java classpath input")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Java classpath input exceeds size limit")
    return data


def classes(data, target, remaining):
    """Strip manifests (including Class-Path), sources, processors' registrations and resources."""
    size = 0
    seen = set()
    try:
        with ZipFile(io.BytesIO(data)) as src, ZipFile(target, "w") as dest:
            for item in src.infolist():
                name = item.filename
                if (
                    not name.endswith(".class")
                    or name.startswith("META-INF/")
                    or name.rsplit("/", 1)[-1] in ("module-info.class", "package-info.class")
                ):
                    continue
                size += item.file_size
                if size > remaining or item.file_size > 16 * MIB or len(seen) >= 100000:
                    raise ValueError("Java library class data exceeds limit")
                if not re.fullmatch(r"(?:[\w$]+/)*[\w$]+\.class", name) or name in seen:
                    raise ValueError("Invalid or duplicate Java class")
                seen.add(name)
                dest.writestr(name, src.read(item))
    except (BadZipFile, NotImplementedError, RuntimeError) as exc:
        raise ValueError("Invalid Java library archive") from exc
    if not seen:
        raise ValueError("Java library has no base class files")
    return seen, size


def source_plan(config):
    """Group invalidations by connected component, keep compiler visibility directional."""
    if not isinstance(config, dict) or len(config) > 256:
        raise ValueError("Invalid Java module plan")
    groups = {}
    for owner, dependencies in config.items():
        if not isinstance(dependencies, list) or not 1 <= len(dependencies) <= 64:
            raise ValueError("Expected direct Java source dependencies")
        roots = [owner, *dependencies]
        if any(
            not isinstance(r, str)
            or not re.fullmatch(r"(?:[\w.-]+/)*src/main/java", r)
            or set(r.split("/")) & {".", ".."}
            or r.split("/")[0] != owner.split("/")[0]
            for r in roots
        ):
            raise ValueError("Invalid or out-of-scope Java source dependency")
        if len(set(roots)) != len(roots):
            raise ValueError("Repeated Java source dependency")
        component = set(roots)
        for unit in roots:
            component.update(groups.get(unit, ()))
        if len(component) > 256 or len(groups) > 256:
            raise ValueError("Too many Java modules")
        for unit in component:
            groups[unit] = component
    if len(groups) > 256:
        raise ValueError("Too many Java modules")
    return {unit: min(members) for unit, members in groups.items()}


def prepare(manifest, root, directory, *, plans=False):
    """Return classpaths per exact source set. Resolve only JARs beside a trusted local manifest."""
    manifest = Path(manifest).absolute()
    # Canonicalize the directory (e.g. /tmp on macOS), never a JAR or lockfile symlink.
    if manifest.parent.is_symlink():
        raise ValueError("Expected a local Java classpath directory")
    manifest = manifest.parent.resolve() / manifest.name
    directory = Path(directory)
    if manifest.resolve() != manifest or root in manifest.parents:
        raise ValueError("Keep the Java classpath manifest outside indexed source and avoid symlinks")
    config = json.loads(snapshot(manifest, MIB), object_pairs_hook=unique)
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    sources, groups = {}, {}
    if plans and isinstance(config, dict) and config.get("format") == "java-build-1":
        if set(config) != {"format", "libraries", "sources"}:
            raise ValueError("Unexpected Java build plan")
        sources = config["sources"]
        groups = source_plan(sources)
        config = config["libraries"]
    if not isinstance(config, dict) or len(config) > 256 or not (groups or config):
        raise ValueError("Expected a Java classpath object keyed by source root")
    jars = {}
    names = {}
    units = {}
    remaining = 512 * MIB
    for unit, entries in config.items():
        if not re.fullmatch(r"(?:[\w.-]+/)*src/[\w.-]+/java", unit) or set(unit.split("/")) & {".", ".."}:
            raise ValueError("Expected a relative src/<set>/java root")
        if not isinstance(entries, dict) or not entries:
            raise ValueError("Expected JAR filenames mapped to SHA-256 digests")
        seen = set()
        units[unit] = []
        for name, digest in sorted(entries.items()):
            if (
                not re.fullmatch(r"[\w.+-]+\.jar", name)
                or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
            ):
                raise ValueError("Expected a local JAR filename and lowercase SHA-256")
            if name not in names:
                if len(names) >= 256:
                    raise ValueError("Too many Java libraries")
                data = snapshot(manifest.parent / name, 128 * MIB)
                names[name] = hashlib.sha256(data).hexdigest()
                if names[name] != digest:
                    raise ValueError("Java library digest mismatch")
                if digest not in jars:
                    target = directory / (digest + ".jar")
                    members, size = classes(data, target, remaining)
                    remaining -= size
                    jars[digest] = (target, members)
            if names[name] != digest:
                raise ValueError("Inconsistent Java library digest")
            target, members = jars[digest]
            if not seen.isdisjoint(members):
                raise ValueError("Overlapping Java library classes in a source set")
            seen.update(members)
            units[unit].append(str(target))
    if plans:
        return units, fingerprint, sources, groups
    return units, fingerprint


def compile_plan(compile_java, libraries, sources, files, *, diagnostics):
    from contextvoyage.engine import compilation_unit

    by_root = {}
    for path, data in files.items():
        unit = compilation_unit(path, True)[1]
        by_root.setdefault(unit, {})[path] = data
    results = {}
    for unit, owned in sorted(by_root.items()):
        inputs = owned.copy()
        for dependency in sources.get(unit, ()):
            inputs.update(by_root.get(dependency, {}))
        reports = {}
        facts = compile_java(inputs, diagnostics=reports, libraries=libraries.get(unit, ()))
        # Never install facts compiled under a consumer's classpath for a provider.
        results.update((p, facts[p]) for p in owned if p in facts)
        diagnostics.update((p, reports[p]) for p in owned if p in reports)
    return results
