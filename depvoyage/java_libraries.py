"""Prepare explicit, hash-pinned Java libraries. Never pass an original JAR to javac."""

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from depvoyage.json_util import unique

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


def prepare(manifest, root, directory):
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
    if not isinstance(config, dict) or not 1 <= len(config) <= 256:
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
    return units, hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
