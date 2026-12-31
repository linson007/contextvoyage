"""Run the JDK helper with base64 framed UTF-8 source records."""

import hashlib
import json
import re
import subprocess
from base64 import b64decode, b64encode
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve().with_name("compiler") / "AnalyzeJava.java"


def source_groups(groups):
    """Map explicitly grouped source roots to a canonical member inside one ACL boundary."""
    mapping = {}
    for group in groups:
        roots = group.split(",")
        if len(roots) < 2 or len({root.partition("/")[0] for root in roots}) != 1:
            raise ValueError("Group at least two Java source sets under one top-level directory")
        for root in roots:
            parts = root.split("/")
            if (
                len(parts) < 3
                or parts[-3] != "src"
                or parts[-1] != "java"
                or any(p in ("", ".", "..") for p in parts)
                or root in mapping
            ):
                raise ValueError(f"Invalid or repeated Java source set: {root}")
            mapping[root] = min(roots)
    return mapping


def attribution_gaps(sources, diagnostics):
    """Only syntax evidence survives a failed attribution. Count calls in the entire unit."""
    from contextvoyage.grpc_links import nodes
    from contextvoyage.languages import field, parser, text

    if diagnostics is None:
        raise ValueError("Java attribution failed in javac Types.sideCast")
    for path, data in sources.items():
        if path.endswith("/module-info.java"):
            continue
        root = parser("java").parse(data).root_node
        if root.has_error:
            continue  # The ordinary file parser reports this separately.
        samples = []
        count = 0
        for call in nodes(root, "method_invocation"):
            count += 1
            if len(samples) < 25:
                name = text(field(call, "name"))
                row, column = call.start_point
                start = call.start_byte - column
                samples.append(
                    dict(
                        line=row + 1,
                        column=len(data[start : call.start_byte].decode().encode("utf-16-le")) // 2 + 1,
                        reason="attribution_failed",
                        name=name if len(name) <= 80 else None,
                    )
                )
        if count:
            diagnostics[path] = {
                "count": count,
                "samples": sorted(samples, key=lambda s: (s["line"], s["column"])),
            }


BRIDGE = b"(java.lang.Object)"


def receiver_casts(data):
    """Bridge only ((Type) variable).method(...) in the source that crashed javac.

    The outer cast still determines the receiver type. Never change a call
    argument, target type or overload by replacing a cast with its operand.
    """
    from contextvoyage.grpc_links import nodes
    from contextvoyage.languages import field, parser

    root = parser("java").parse(data).root_node
    if root.has_error or b"\\u" in data:
        return []
    sites = []
    for call in nodes(root, "method_invocation"):
        obj = field(call, "object")
        if obj is None or obj.type != "parenthesized_expression" or obj.named_child_count != 1:
            continue
        cast = obj.named_children[0]
        if cast.type != "cast_expression" or cast.named_child_count != 2:
            continue
        target, value = cast.named_children
        if target.type != "type_identifier" or value.type != "identifier":
            continue
        sites.append(value.start_byte)
        if len(sites) > 16:
            return []
    return sorted(sites)


def bridge(data, sites):
    # javac reports UTF-16 offsets for annotation hints and columns for calls.
    # Map both back to the input. No newlines or source files are introduced.
    pieces, positions = [], []
    prev = offset = 0
    for start in sites:
        chunk = data[prev:start]
        pieces.extend([chunk, BRIDGE])
        offset += len(chunk.decode().encode("utf-16-le")) // 2
        line = data.count(b"\n", 0, start) + 1
        column = len(data[data.rfind(b"\n", 0, start) + 1 : start].decode().encode("utf-16-le")) // 2 + 1
        positions.append((offset, line, column))
        prev = start
    return b"".join([*pieces, data[prev:]]), positions


def original(number, insertions):
    for start in insertions:
        if number >= start:
            number -= len(BRIDGE)
    return number


def spring_properties(root, properties):
    """Read explicit conditions once so the inventory and compiler use the same bytes."""
    from contextvoyage.java_libraries import snapshot

    if properties is None:
        return b""
    path = Path(properties)
    if root in path.resolve().parents or path.parent.is_symlink():
        raise ValueError("Keep Spring property selections outside indexed source")
    return snapshot(path, 65536)


def spring_inputs(root, profile, properties, factories=None):
    """Frame the selected simulation inputs separately from Java sources. Never read environment settings."""
    from contextvoyage.java_libraries import snapshot
    from contextvoyage.json_util import unique

    data = b"!profile\t" + b64encode(profile.encode()) + b"\n" if profile else b""
    raw = spring_properties(root, properties)
    if factories is not None:
        path = Path(factories)
        if root in path.resolve().parents or path.parent.is_symlink():
            raise ValueError("Keep Spring factory selections outside indexed source")
        inventory = json.loads(snapshot(path, 1048576), object_pairs_hook=unique)
        data += factory_records(inventory, profile, hashlib.sha256(raw).hexdigest())
    if properties is None:
        return data
    settings = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(settings, dict) or not 1 <= len(settings) <= 256:
        raise ValueError("Expected a JSON object with 1 to 256 Spring property selections")
    for key, value in sorted(settings.items()):
        if not re.fullmatch(r"[\w.-]{1,160}", key):
            raise ValueError("Expected a literal Spring property key")
        if isinstance(value, bool):
            value = str(value).lower()
        data += b"!property\t" + b64encode(key.encode())
        if value is not None:
            if not isinstance(value, str) or not re.fullmatch(r"[\w.-]{1,160}", value):
                raise ValueError("Expected boolean, simple string or null for a Spring property")
            data += b"\t" + b64encode(value.encode())
        data += b"\n"
    return data


def factory_records(inventory, profile, properties_hash):
    """An inventory contains complete, nonempty method sets for individual configuration classes."""
    if (
        not isinstance(inventory, dict)
        or set(inventory) != {"profile", "properties_sha256", "files"}
        or inventory["profile"] != (profile or "")
        or inventory["properties_sha256"] != properties_hash
        or not isinstance(inventory["files"], dict)
        or not 1 <= len(inventory["files"]) <= 1024
    ):
        raise ValueError("Check Spring factory inventory format, profile and properties digest")
    records = []
    for path, item in sorted(inventory["files"].items()):
        if (
            not path.endswith(".java")
            or len(path) > 1024
            or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))
            or not isinstance(item, dict)
            or set(item) != {"sha256", "classes"}
            or not isinstance(item["sha256"], str)
            or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
            or not isinstance(item["classes"], dict)
            or not 1 <= len(item["classes"]) <= 256
        ):
            raise ValueError("Expected a source path, SHA-256 and Spring factory classes")
        for owner, methods in sorted(item["classes"].items()):
            if (
                len(owner) > 512
                or not re.fullmatch(r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*", owner)
                or not isinstance(methods, list)
                or not 1 <= len(methods) <= 256
                or not all(isinstance(m, str) and re.fullmatch(r"[A-Za-z_$][\w$]{0,159}", m) for m in methods)
                or len(methods) != len(set(methods))
            ):
                raise ValueError("Expected Spring binary class name and unique factory method names")
            fields = (path, item["sha256"], owner, ",".join(sorted(methods)))
            records.append(b"!factory\t" + b"\t".join(b64encode(v.encode()) for v in fields) + b"\n")
    return b"".join(records)


def verify_factories(db, inputs):
    """Reject stale, excluded or missing sources inside the same index transaction."""
    checked = set()
    for row in inputs.splitlines():
        if row.startswith(b"!factory\t"):
            _, path, digest, *_ = row.split(b"\t")
            if path not in checked:
                checked.add(path)
                found = db.execute(
                    "SELECT digest FROM files WHERE path=?", (b64decode(path).decode(),)
                ).fetchone()
                if not found or found[0] != b64decode(digest).decode():
                    raise ValueError("Spring factory inventory does not match indexed Java sources")


def spring_record(value, sources, assisted=False, closed=False):
    """Keep compiler locations and selection reasons. Property values stay out of the index."""
    kind, site, line, *fields = value.split("\t")

    def location(encoded, number):
        path = b64decode(encoded, validate=True).decode()
        if path not in sources or int(number) < 1:
            raise ValueError("Unexpected Java bean citation")
        return dict(path=path, line=int(number))

    result = dict(kind=kind, injection=location(site, line))
    if closed:
        result["closed_world"] = True
    if assisted:
        result["factory_inventory"] = True
    if fields:
        reason, name, provider, n, origin, implementation = fields
        result.update(
            reason=reason,
            bean=b64decode(name, validate=True).decode(),
            provider=location(provider, n),
            origin=origin,
            implementation=implementation,
        )
    return json.dumps(result, separators=(",", ":"))


def compile_files(files, *, diagnostics=None, helper=None, libraries=(), spring=b""):
    sources = {}
    for path, data in files.items():
        try:
            sources[path] = data.decode().replace("\r\n", "\n").replace("\r", "\n").encode()
        except UnicodeError:
            continue
    # Do not send registrations across compiler units or access boundaries.
    if b"!factory\t" in spring:
        spring = b"".join(
            row
            for row in spring.splitlines(keepends=True)
            if not row.startswith(b"!factory\t") or b64decode(row.split(b"\t", 2)[1]).decode() in sources
        )
    paths = sorted(path for path in sources if not path.endswith("/module-info.java"))
    result = defaultdict(list)
    if not paths:
        return result
    with TemporaryDirectory() as temp:
        command = ["java", "--class-path", temp, str(SCRIPT)]
        if helper is not None:
            # Compile only the bundled analyzer once per refresh. Each batch still
            # runs in a fresh VM without access to application sources on disk.
            if not (Path(helper) / "AnalyzeJava.class").exists():
                subprocess.run(
                    ["javac", "-proc:none", "-classpath", temp, "-d", helper, str(SCRIPT)],
                    cwd=temp,
                    check=True,
                    timeout=120,
                )
            command = ["java", "-cp", helper, "AnalyzeJava"]

        # Only the bundled analyzer sees these arguments. Library files
        # are never part of the JVM launcher's executable classpath.
        command.extend(libraries)

        def run(replace=None, data=None):
            payload = spring + b"".join(
                b64encode(path.encode())
                + b"\t"
                + b64encode(data if path == replace else sources[path])
                + b"\n"
                for path in paths
            )
            return subprocess.run(
                command, cwd=temp, input=payload, stdout=subprocess.PIPE, check=True, timeout=120
            ).stdout.splitlines()

        retried, positions = None, []
        output = run()
        if len(output) == 1 and output[0].startswith(b"attribution_failed\t"):
            path = b64decode(output[0].split(b"\t")[1], validate=True).decode()
            if path not in paths:
                raise ValueError("Unexpected Java retry source")
            sites = receiver_casts(sources[path])
            if sites:
                retried = path
                data, positions = bridge(sources[path], sites)
                output = run(path, data)
        if len(output) == 1 and output[0].partition(b"\t")[0] == b"attribution_failed":
            attribution_gaps(sources, diagnostics)
            return result
    # A per-unit gaps record terminates its bounded sequence of site records.
    samples = []
    for record in output:
        if record.startswith(b"site\t"):
            _, line, column, reason, name = record.split(b"\t")
            samples.append(
                {
                    "line": int(line),
                    "column": int(column),
                    "reason": reason.decode(),
                    "name": b64decode(name).decode() or None,
                }
            )
            continue
        if record.startswith(b"gaps\t"):
            _, file, count = record.split(b"\t")
            path = b64decode(file).decode()
            if path not in sources or len(samples) != min(25, int(count)):
                raise ValueError("Unexpected Java diagnostics")
            if path == retried:
                for site in samples:
                    site["column"] = original(
                        site["column"], (col for _, row, col in positions if row == site["line"])
                    )
            if diagnostics is not None:
                diagnostics[path] = {"count": int(count), "samples": samples}
            samples = []
            continue
        file, src, relation, dst, line = record.split(b"\t")
        path = b64decode(file).decode()
        if path not in files or not relation.startswith(b"java_") or int(line) < 1:
            raise ValueError("Unexpected Java compiler output")
        source = b64decode(src).decode()
        if path == retried and relation == b"java_path_hint":
            source = str(original(int(source), (offset for offset, _, _ in positions)))
        target = b64decode(dst).decode()
        if relation.startswith(b"java_spring_"):
            target = spring_record(target, sources, b"!factory\t" in spring, b"!closed\n" in spring)
        result[path].append((source, relation.decode(), target, int(line)))
    # Storage collapses calls with identical endpoints on one line. A hint
    # for one receiver must not be applied to another such call.
    for path, rows in result.items():
        if any(role.startswith(("java_receiver_", "java_spring_")) for _, role, _, _ in rows):
            counts = Counter(
                (src + "\n" + dst, line) for src, role, dst, line in rows if role == "java_calls"
            )
            result[path] = [
                row
                for row in rows
                if not row[1].startswith(("java_receiver_", "java_spring_")) or counts[row[0], row[3]] == 1
            ]
    if retried and diagnostics is not None:
        diagnostics.setdefault(retried, {})["cast_retry"] = [(row, col) for _, row, col in positions]
    return result
