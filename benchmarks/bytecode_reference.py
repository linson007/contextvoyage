"""Derive a blind call sample from published Java bytecode, without importing ContextVoyage."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

PROJECTS = Path(__file__).with_name("bytecode_projects.json")
SITES = PROJECTS.with_name("bytecode_sites.json")
SEED = "published-call-sites-v1"


def filename(coordinate):
    _, name, version = coordinate.split(":")
    return f"{name}-{version}.jar"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root, name, spec):
    repo = root / name
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo).decode().strip() != spec[
        "revision"
    ] or subprocess.check_output(
        ["git", "status", "--porcelain", "--ignored", "--untracked-files=all"], cwd=repo
    ):
        raise ValueError(f"Expected clean pinned checkout of {name}")
    for coordinate, expected in spec["sha256"].items():
        if digest(root / "jars" / filename(coordinate)) != expected:
            raise ValueError(f"Unexpected bytes for {coordinate}")


def instructions(dump):
    """Use the most recent line table entry at each program counter, per method."""
    for method in re.split(r"(?m)^    Code:\s*$", dump)[1:]:
        code, _, table = method.partition("LineNumberTable:")
        locations = sorted(
            (int(pc), int(line)) for line, pc in re.findall(r"(?m)^\s+line (\d+): (\d+)$", table)
        )
        for pc, target in re.findall(r"(?m)^\s*(\d+): invoke\w+\s+.*?// (.+)$", code):
            active = [line for offset, line in locations if offset <= int(pc)]
            if active:
                yield active[-1], target


def classes(jar):
    with ZipFile(jar) as z:
        return sorted(
            n[:-6]
            for n in z.namelist()
            if n.endswith(".class") and not n.startswith("META-INF/") and n != "module-info.class"
        )


def reference(root, name, spec):
    verify(root, name, spec)
    jar = root / "jars" / filename(spec["artifact"])
    libraries = {}
    for dep in spec["libraries"]:
        for cls in classes(root / "jars" / filename(dep)):
            if cls in libraries:
                raise ValueError("Duplicate dependency class")
            libraries[cls] = spec["sha256"][dep]
    source = root / name / spec["source"]
    names = [cls for cls in classes(jar) if (source / (cls.split("$", 1)[0] + ".java")).is_file()]
    calls = defaultdict(list)
    for start in range(0, len(names), 60):
        chunk = names[start : start + 60]
        dump = subprocess.check_output(
            [
                "javap",
                "-J-Duser.language=en",
                "-c",
                "-p",
                "-l",
                "-classpath",
                str(jar),
                *(c.replace("/", ".") for c in chunk),
            ],
            text=True,
        )
        units = re.split(r'(?m)^Compiled from "', dump)[1:]
        if len(units) != len(chunk):
            raise ValueError("Missing compiled source records")
        for cls, unit in zip(chunk, units):
            path = cls.split("$", 1)[0] + ".java"
            if unit.partition('"')[0] != Path(path).name:
                raise ValueError("Source file mismatch")
            for line, instruction in instructions(unit):
                calls[path, line].append(instruction)
    positives, controls = [], []
    for (path, line), ops in calls.items():
        # Single-instruction lines only, with the named invocation visible in source.
        if len(ops) != 1:
            continue
        match = re.fullmatch(r"(?:InterfaceMethod|Method) ([\w$/]+)\.(\w+):(\(.*)", ops[0])
        if not match:
            continue
        owner, method, desc = match.groups()
        lines = (source / path).read_text(encoding="utf-8").splitlines()
        if not 1 <= line <= len(lines) or not re.search(
            r"\b" + re.escape(method) + r"\s*\(", lines[line - 1]
        ):
            continue
        src = f"{spec['source']}/{path}"
        if owner in libraries:
            target = f"java-jar:{libraries[owner]}:{owner.replace('/', '.')}#{method}{desc}"
            positives.append([src, line, target])
        elif owner.startswith("java/"):
            controls.append([src, line, None])

    def rank(row):
        return hashlib.sha256(f"{SEED}|{spec['revision']}|{row[0]}|{row[1]}".encode()).hexdigest()

    if not positives or not controls:
        raise ValueError(f"No eligible sites for {name}")
    files = defaultdict(list)
    for path, line, target in sorted(positives, key=rank)[:30] + sorted(controls, key=rank)[:10]:
        files[path].append([line, "java_external_calls", target])
    return dict(revision=spec["revision"], eligible=[len(positives), len(controls)], files=files)


def generate(root):
    return {name: reference(root, name, spec) for name, spec in json.loads(PROJECTS.read_bytes()).items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    print(json.dumps(generate(cli.parse_args().root.resolve()), indent=2, sort_keys=True))
