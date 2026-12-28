"""Run the JDK helper with base64 framed UTF-8 source records."""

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
    from depvoyage.grpc_links import nodes
    from depvoyage.languages import field, parser, text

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
    from depvoyage.grpc_links import nodes
    from depvoyage.languages import field, parser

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


def compile_files(files, *, diagnostics=None, helper=None, libraries=()):
    sources = {}
    for path, data in files.items():
        try:
            sources[path] = data.decode().replace("\r\n", "\n").replace("\r", "\n").encode()
        except UnicodeError:
            continue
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
            payload = b"".join(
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
        result[path].append((source, relation.decode(), b64decode(dst).decode(), int(line)))
    # Storage collapses calls with identical endpoints on one line. A hint
    # for one receiver must not be applied to another such call.
    for path, rows in result.items():
        if any(role.startswith("java_receiver_") for _, role, _, _ in rows):
            counts = Counter(
                (src + "\n" + dst, line) for src, role, dst, line in rows if role == "java_calls"
            )
            result[path] = [
                row for row in rows if not row[1].startswith("java_receiver_") or counts[row[0], row[3]] == 1
            ]
    if retried and diagnostics is not None:
        diagnostics.setdefault(retried, {})["cast_retry"] = [(row, col) for _, row, col in positions]
    return result
