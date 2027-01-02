"""Opt-in Kotlin/JVM direct calls for self-contained, trusted source sets.

Compile only private copies of .kt bytes. Neither project builds, compiler
plugins, scripts, class paths nor generated classes are executed. An invocation
must agree with a visible source call, a real line table and a unique local
declaration. A profile is not a proof of runtime dispatch.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from contextvoyage import languages

READER = Path(__file__).resolve().with_name("compiler") / "KotlinCalls.java"
COMPILER = "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler"
SETUP = (
    "Kotlin analysis needs JDK 17 or 21 and kotlinc on PATH. "
    "Use a complete Kotlin distribution with kotlin-compiler.jar and kotlin-stdlib.jar "
    "together under lib/ or libexec/lib/."
)
FAILURE = (
    "Kotlin compilation failed. Check that each selected unit builds with just the JDK and Kotlin "
    "standard library. Omit --kotlin or refresh with --no-kotlin for syntax only."
)


def run(java, root, *options, version=False):
    # In particular, never inherit CLASSPATH, JAVA_TOOL_OPTIONS or JDK_JAVA_OPTIONS.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    try:
        result = subprocess.run(
            [java, "-Xmx1g", "-Duser.home=.", "-Djava.io.tmpdir=.", "-Dfile.encoding=UTF-8", *options],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if version else subprocess.DEVNULL,
            check=False,
            timeout=15 if version else 120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Kotlin analysis could not start or timed out. " + SETUP) from exc
    if result.returncode:
        raise ValueError(FAILURE if COMPILER in options else SETUP)
    return result.stdout


def java_executable():
    jdk = Path(os.environ.get("JAVA_HOME", ""))
    java = shutil.which("java", path=str(jdk / "bin") if jdk.is_absolute() else None)
    return java if java and Path(java).is_absolute() else None


def compiler_home():
    """Locate one complete distribution without running or parsing the launcher."""
    kotlin = shutil.which("kotlinc")
    if not kotlin or not Path(kotlin).is_absolute():
        return None
    try:
        prefix = Path(kotlin).resolve(strict=True).parent.parent
    except (OSError, RuntimeError):
        return None
    # Homebrew links to a wrapper in bin/ and keeps the distribution in
    # libexec/. Never mix JARs between the two layouts or search the project.
    for home in (prefix, prefix / "libexec"):
        lib = home / "lib"
        if os.pathsep not in str(lib) and all(
            (lib / name).is_file() for name in ("kotlin-compiler.jar", "kotlin-stdlib.jar")
        ):
            return home
    return None


def toolchain():
    java, home = java_executable(), compiler_home()
    if not java or not home:
        raise ValueError(SETUP)
    jar = home / "lib" / "kotlin-compiler.jar"
    with TemporaryDirectory() as root:
        fingerprint = hashlib.sha256(run(java, root, "-version", version=True))
    for path in (jar, jar.with_name("kotlin-stdlib.jar"), READER):
        if not path.is_file():
            raise ValueError(SETUP)
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                fingerprint.update(chunk)
    return (java, home, jar), "kotlin1-" + fingerprint.hexdigest()


class Function(NamedTuple):
    path: str
    name: str
    owner: str
    first: int
    last: int

    @property
    def node(self):
        return f"kotlin:{self.path}.{self.owner}{self.name}"


def source_calls(path, data):
    """Map only plain top-level functions and direct members of ordinary classes."""
    from contextvoyage.syntax_retry import retry

    grammar = languages.parser("kotlin")
    tree = grammar.parse(data)
    if tree.root_node.has_error:
        tree = retry(grammar, tree, "kotlin", path, data)
    if tree.root_node.has_error:
        raise ValueError("Kotlin source could not be parsed. Check the syntax or disable --kotlin.")
    declarations, names, calls, aliases = [], set(), [], {}
    for part in tree.root_node.named_children:
        if part.type == "import":
            match = re.fullmatch(r"import\s+(?:\w+\.)*(\w+)\s+as\s+(\w+)\s*;?", languages.text(part))
            if match:
                aliases[match[2]] = match[1]
    todo = [(tree.root_node, None)]
    while todo:
        node, caller = todo.pop()
        if node.type == "function_declaration":
            name = languages.text(languages.field(node, "name"))
            names.add(name)
            parent = node.parent
            owner = None
            if parent.type == "source_file":
                owner = ""
            elif (
                parent.type == "class_body"
                and parent.parent.type == "class_declaration"
                and parent.parent.parent.type == "source_file"
            ):
                owner = languages.text(languages.field(parent.parent, "name")) + "."
            caller = None
            if owner is not None and re.fullmatch(r"\w+", name):
                caller = Function(path, name, owner, node.start_point.row + 1, node.end_point.row + 1)
                declarations.append(caller)
        elif node.type in ("lambda_literal", "object_literal", "anonymous_function"):
            caller = None
        elif node.type == "call_expression" and node.named_children:
            callee = node.named_children[0]
            if callee.type == "navigation_expression":
                callee = callee.named_children[-1]
            if callee.type == "identifier":
                name = languages.text(callee)
                calls.append((caller, callee.start_point.row + 1, name, aliases.get(name)))
        todo.extend((child, caller) for child in reversed(node.named_children))
    return declarations, names, calls


def decode(value):
    return base64.b64decode(value, validate=True).decode("utf8")


def correlate(sources, definitions, references, names, output, diagnostics):
    """Match exact JVM owner, method and descriptor, then check the source occurrence."""
    methods, invocations = {}, []
    occurrences = Counter()
    for record in output.decode("ascii").splitlines():
        kind, owner, name, descriptor, raw, *args = record.split("\t")
        method = tuple(map(decode, (owner, name, descriptor)))
        line = int(raw)
        if kind == "C" and len(args) == 3:
            invocations.append((method, line, tuple(map(decode, args))))
            continue
        if kind != "D" or len(args) != 2 or args[1] not in ("true", "false"):
            raise ValueError("Unexpected Kotlin bytecode record")
        source = decode(args[0])
        if source not in sources:
            continue
        path = sources[source]
        container = method[0].rsplit("/", 1)[-1]
        owner = "" if container == source[:-3] + "Kt" else container + "."
        choices = definitions.get((path, owner, method[1]), [])
        if len(choices) == 1 and choices[0].first <= line <= choices[0].last:
            methods[method] = (choices[0], args[1] == "true")
            occurrences[choices[0]] += 1
    methods = {m: v for m, v in methods.items() if occurrences[v[0]] == 1}
    result = defaultdict(list)
    for definition, _ in methods.values():
        result[definition.path].append(
            (definition.name, "kotlin_definition", definition.node, definition.first)
        )
    candidates = defaultdict(list)
    for method, line, target in invocations:
        if method in methods and target in methods:
            source = methods[method][0]
            dest, closed = methods[target]
            if closed:
                candidates[source, line, dest.name].append(dest)
    for path, sites in references.items():
        gaps, groups = [], Counter()
        for source, line, name, alias in sites:
            options = {name, alias} & names
            if not options:
                continue
            matches = [key for key in options if (source, line, key) in candidates]
            if source and len(matches) == 1:
                groups[source, line, matches[0]] += 1
            else:
                gaps.append({"line": line, "reason": "unverified_local_call"})
        # A line table has no column. Require as many closed invocations
        # as matching source calls before claiming the targets on that line.
        # Mixed virtual and closed receivers stay explicitly unverified.
        for (source, line, name), count in groups.items():
            found = candidates[source, line, name]
            if len(found) == count:
                for dest in dict.fromkeys(found):
                    result[path].append((source.node, "kotlin_calls", dest.node, line))
            else:
                gaps.extend({"line": line, "reason": "unverified_local_call"} for _ in range(count))
        if gaps and diagnostics is not None:
            gaps.sort(key=lambda gap: gap["line"])
            diagnostics[path] = {"count": len(gaps), "samples": gaps[:25]}
    return result


def compile_files(files, *, tools, diagnostics=None):
    if not files:
        return {}
    java, home, jar = tools
    sources, definitions, references, names = {}, defaultdict(list), {}, set()
    with TemporaryDirectory() as tmp:
        directory = Path(tmp) / "src"
        directory.mkdir()
        for index, (path, data) in enumerate(sorted(files.items())):
            # Never interpret a workspace path as a compiler argument or an output path.
            if not path.endswith(".kt"):
                raise ValueError("Expected Kotlin sources only")
            filename = f"Cv{index}.kt"
            sources[filename] = path
            body = data.decode("utf8").replace("\r\n", "\n").replace("\r", "\n").encode()
            (directory / filename).write_bytes(body)
            declarations, labels, calls = source_calls(path, body)
            for func in declarations:
                definitions[path, func.owner, func.name].append(func)
            names.update(labels)
            references[path] = calls
        run(java, tmp, "-cp", jar, COMPILER, "-kotlin-home", home, "-no-reflect", "-d", "classes", "src")
        rows = run(java, tmp, "-cp", jar, READER)
    return correlate(sources, definitions, references, names, rows, diagnostics)
