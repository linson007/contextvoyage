"""Replay first MCP answers with disposable inputs, fresh sessions and exact source labels.

With no arguments this exercises only the local Explore profile on synthetic code.
See architecture/CODEGRAPH.md for the pinned comparison commands and scoring rules.
"""

import argparse
import hashlib
import io
import json
import os
import re
import selectors
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from statistics import median
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
BASE = "c0c6efc0fa08f84e62b74ef152a2ff8fcdef8d17"
CROSS_FILE_BASE = "d97c779353255fad83e0bcffd2179dedecc3104d"
CODEGRAPH = "1.6.7"
# Committed source trees only. Rust source also contains conditional test code.
PET = "src/main/java/org/springframework/samples/petclinic/owner/"
GLOB = "crates/globset/src/"
CHECK_PROJECTS = {"flask", "petclinic", "ripgrep"}
FINAL_PROJECTS = {"httpx", "chi", "axios", "bstr"}
FROZEN_PROJECTS = {"click", "cobra", "immer", "humanizer", "commons-io", "itoa"}
CROSS_FILE_PROJECTS = {"werkzeug", "yup", "mux", "commons-csv", "json-net", "serde-json"}
REPOSITORIES = {
    "requests": "psf/requests",
    "ky": "sindresorhus/ky",
    "gin": "gin-gonic/gin",
    "express": "expressjs/express",
    "petclinic": "spring-projects/spring-petclinic",
    "ripgrep": "BurntSushi/ripgrep",
    "flask": "pallets/flask",
    "httpx": "encode/httpx",
    "chi": "go-chi/chi",
    "axios": "axios/axios",
    "bstr": "BurntSushi/bstr",
    "click": "pallets/click",
    "cobra": "spf13/cobra",
    "immer": "immerjs/immer",
    "humanizer": "Humanizr/Humanizer",
    "commons-io": "apache/commons-io",
    "itoa": "dtolnay/itoa",
    "werkzeug": "pallets/werkzeug",
    "yup": "jquense/yup",
    "mux": "gorilla/mux",
    "commons-csv": "apache/commons-csv",
    "json-net": "JamesNK/Newtonsoft.Json",
    "serde-json": "serde-rs/json",
}
PROJECTS = {
    "requests": ("c184a0aa7339f34552864ca8adcd1b9b5191e9ea", r"src/requests/.*\.py"),
    "ky": ("1feef4d0774c3704a5bf1e36f3c9f4e10367b72a", r"source/.*\.ts"),
    "gin": ("151065a00ee345545a7017968d1eedcf3c4cd8dc", r"(?!.+_test\.go)(?:[^/]+\.go|go\.mod)"),
    "express": ("2b40687138943154feb41dbf378b3c795db54c72", r"lib/.*\.js"),
    "petclinic": ("3be767b4d6ebde5e331302c546d31a3e6884737c", r"src/main/java/.*\.java"),
    "ripgrep": ("496a9db8afade4e21334133af92fabff15f7cf4e", r"crates/globset/src/.*\.rs"),
    "flask": ("49943b5a94413a530761350f04e896f76e8d620e", r"src/flask/.*\.py"),
    "httpx": ("e347fb5e93b91f7cf63a575f595f33db8d90fe20", r"httpx/.*\.py"),
    "chi": ("7a71d40988a63728d8a700c0667325ed29fd3933", r"(?!.+_test\.go)(?:[^/]+\.go|go\.mod)"),
    "axios": ("e9c14fc86c19d0ae803f6b4f0cb318e6c94b1787", r"lib/.*\.js"),
    "bstr": ("cb7e1d40741ce6415233d1cd4e211c0cae179165", r"src/.*\.rs"),
    "click": ("fb0a8e1a6283e5267478120a6cc0a01909fff3b0", r"src/click/.*\.py"),
    "cobra": ("7e347144575b042e329f09a3d14110197f6d293a", r"(?!.+_test\.go)(?:[^/]+\.go|go\.mod)"),
    "immer": ("06364d1444eb72619418154391762dc589c65890", r"src/.*\.ts"),
    "humanizer": ("087e1b924ae9e71368d20634a1c05d19d9862414", r"src/Humanizer/.*\.cs"),
    "commons-io": ("3b7d3babba6a946fff1deb9187233f41de822a5f", r"src/main/java/.*\.java"),
    "itoa": ("9339ca99a43c550b5ee36e2afe524d1c90413461", r"src/.*\.rs"),
    "werkzeug": ("8c997aa1b7b7ebdf837be46896f26e1ac5d57ef9", r"src/werkzeug/.*\.py"),
    "yup": ("ff31eee8a2b10c938bb3a22544d9e33957a8cf01", r"src/.*\.ts"),
    "mux": ("db9d1d0073d27a0a2d9a8c1bc52aa0af4374d265", r"(?!.+_test\.go)(?:[^/]+\.go|go\.mod)"),
    "commons-csv": ("8541db44cf5453f0d990b9dccb52e7a57f738911", r"src/main/java/.*\.java"),
    "json-net": ("aa5337a19beb99e513d36c7a8c0b17fff4f4ad26", r"Src/Newtonsoft\.Json/.*\.cs"),
    "serde-json": ("718f0a6065a20e3fc9a8a20de02e09c74cd27ac4", r"src/.*\.rs"),
}
FLAGS = {
    "barrel": "--typescript",
    "jsx": "--typescript",
    "ky": "--typescript",
    "express": "--typescript",
    "go": "--go",
    "gin": "--go",
    "java": "--java",
    "petclinic": "--java",
    "chi": "--go",
    "axios": "--typescript",
    "cobra": "--go",
    "immer": "--typescript",
    "commons-io": "--java",
    "yup": "--typescript",
    "mux": "--go",
    "commons-csv": "--java",
}
SAMPLES = {
    "python": {
        "pricing.py": "def compute_fee(total):\n    return total * 0.04",
        "orders.py": "from pricing import compute_fee\n\ndef checkout(total):\n    return total + compute_fee(total)",
        "test_orders.py": "from orders import checkout\n\ndef test_total():\n    assert checkout(100) == 104",
        "unrelated.py": "def compute_fee(total):\n    return 1",
    },
    "barrel": {
        "quota.ts": "export function checkQuota(n: number) { return n < 10 }",
        "index.ts": 'export { checkQuota as allowed } from "./quota"',
        "submit.ts": 'import { allowed } from "./index"\nexport function submit(n: number) { return allowed(n) }',
        "upload.ts": 'import { submit } from "./submit"\nexport function handleUpload(n: number) { return submit(n) }',
    },
    "rust": {
        "pricing.rs": "pub fn fee(amount: u32) -> u32 { amount / 5 }",
        "main.rs": 'mod pricing;\nfn main() { println!("{}", pricing::fee(25)); }',
    },
    "jsx": {
        "pricing.js": "export const fee = n => n * 0.05",
        "checkout.jsx": 'import {fee} from "./pricing"\nexport function Checkout({n}) {return <p>{fee(n)}</p>}',
    },
    "go": {
        "go.mod": "module example.org/store\n\ngo 1.20",
        "pricing.go": "package store\nfunc Charge(n int) int { return n * 2 }",
        "api.go": "package store\nfunc Submit(n int) int { return Charge(n) }",
    },
    "java": {
        "Price.java": "class Price {\n static int tax(int amount) { return amount / 10; }\n}",
        "Cart.java": "class Cart {\n int total(int amount) { return amount + Price.tax(amount); }\n}",
    },
    "events": None,
}


def sites(path, *numbers):
    return [f"{path}:{number}" for number in numbers]


TERMUI = "src/click/termui.py"
VOCABULARY = "src/Humanizer/Inflections/Vocabulary.cs"
FILENAME = "src/main/java/org/apache/commons/io/FilenameUtils.java"
WERKZEUG = "src/werkzeug/"
CSV = "src/main/java/org/apache/commons/csv/"
DOTNET = "Src/Newtonsoft.Json/"

# Each group is a set of indispensable source lines. The anchors are defined
# independently of either tool's spelling of graph nodes or edges.
CASES = {
    "python": [("Who calls compute_fee?", ["pricing.py:1", "orders.py:4"])],
    "barrel": [("How does handleUpload reach checkQuota?", ["upload.ts:2", "submit.ts:2", "quota.ts:1"])],
    "rust": [("Who calls fee?", ["pricing.rs:1", "main.rs:2"])],
    "jsx": [("Who calls fee?", ["pricing.js:1", "checkout.jsx:2"])],
    "go": [("Who calls Charge?", ["pricing.go:2", "api.go:2"])],
    "java": [("Who calls tax?", ["Price.java:2", "Cart.java:2"])],
    "events": [("Who consumes order.cancelled?", ["fulfilment/warehouse.py:1", "shipping/carrier.py:1"])],
    "requests": [
        ("Who calls rewind_body?", ["src/requests/utils.py:1148", "src/requests/sessions.py:284"]),
        (
            "How does rebuild_proxies reach should_bypass_proxies?",
            ["src/requests/sessions.py:353", "src/requests/utils.py:941", "src/requests/utils.py:819"],
        ),
        (
            "Where does a 301 redirect change a POST request to GET?",
            ["src/requests/sessions.py:389", "src/requests/sessions.py:390"],
        ),
    ],
    "ky": [
        ("Who calls hasSearchParameters?", ["source/utils/options.ts:32", "source/core/Ky.ts:576"]),
        (
            "How does mergeHooks reach newHookValue?",
            ["source/utils/merge.ts:222", "source/utils/merge.ts:198"],
        ),
        ("Where is the Retry-After delay capped by maxRetryAfter?", ["source/core/Ky.ts:766"]),
    ],
    "gin": [
        ("Who calls resolveAddress?", ["utils.go:147", "gin.go:639"]),
        (
            "How does IndentedJSON reach bodyAllowedForStatus?",
            ["context.go:1283", "context.go:1252", "context.go:1149"],
        ),
        ("Where is a temporary redirect chosen for a non-GET request?", ["gin.go:945", "gin.go:946"]),
    ],
    "express": [
        ("Who calls setCharset?", ["lib/utils.js:211", "lib/response.js:140"]),
        ("How does normalizeType reach acceptParams?", ["lib/utils.js:62", "lib/utils.js:87"]),
        (
            "Where are Content-Type and Content-Length removed for 304 responses?",
            ["lib/response.js:199", "lib/response.js:200", "lib/response.js:201"],
        ),
    ],
    "flask": [
        (
            "How does wsgi_app reach process_response?",
            [
                "src/flask/app.py:1658",
                "src/flask/app.py:1054",
                "src/flask/app.py:1080",
                "src/flask/app.py:1441",
            ],
        ),
        ("Who calls get_expiration_time?", ["src/flask/sessions.py:223", "src/flask/sessions.py:372"]),
        (
            "When will a permanent session refresh a cookie even without modifications?",
            ["src/flask/sessions.py:245", "src/flask/sessions.py:246"],
        ),
    ],
    "petclinic": [
        (
            "Who calls findPaginatedForOwnersLastName?",
            [PET + "OwnerController.java:107", PET + "OwnerController.java:142"],
        ),
        (
            "Where is a duplicate pet name rejected when a pet is created?",
            [PET + "PetController.java:111", PET + "PetController.java:112"],
        ),
        (
            "When does an owner search redirect directly to the owner page?",
            [PET + "OwnerController.java:122", PET + "OwnerController.java:125"],
        ),
    ],
    "ripgrep": [
        (
            "Who calls new_regex?",
            [GLOB + "lib.rs:282", GLOB + "glob.rs:297", GLOB + "glob.rs:313", GLOB + "lib.rs:1128"],
        ),
        ("Who calls new_regex_set?", [GLOB + "lib.rs:298", GLOB + "lib.rs:1089"]),
        (
            "Where can an unclosed character class be treated as a literal instead of an error?",
            [GLOB + "glob.rs:1058", GLOB + "glob.rs:1060", GLOB + "glob.rs:1062"],
        ),
    ],
    # Fixed before the first run on these four source slices. Keep these
    # answers separate when improving a later version against their failures.
    "httpx": [
        (
            "Who calls peek_filelike_length?",
            ["httpx/_utils.py:95", "httpx/_content.py:121", "httpx/_multipart.py:177"],
        ),
        (
            "How does _build_redirect_request reach _is_https_redirect?",
            ["httpx/_client.py:482", "httpx/_client.py:553", "httpx/_client.py:62"],
        ),
        (
            "When does a redirect strip Content-Length and Transfer-Encoding?",
            ["httpx/_client.py:561", "httpx/_client.py:564", "httpx/_client.py:565"],
        ),
    ],
    "chi": [
        ("Who calls updateRouteHandler?", ["mux.go:246", "mux.go:437", "mux.go:525"]),
        ("How does Match reach FindRoute?", ["mux.go:374", "mux.go:388", "tree.go:383"]),
        (
            "Where does the router choose method not allowed over not found?",
            ["mux.go:494", "mux.go:495", "mux.go:497"],
        ),
    ],
    "axios": [
        (
            "Who calls throwIfCancellationRequested?",
            ["lib/core/dispatchRequest.js:" + str(n) for n in (19, 73, 103, 123)],
        ),
        (
            "How does getUri reach combineURLs?",
            ["lib/core/Axios.js:326", "lib/core/buildFullPath.js:84", "lib/helpers/combineURLs.js:11"],
        ),
        (
            "When does a response resolve without a validateStatus function?",
            ["lib/core/settle.js:16", "lib/core/settle.js:17"],
        ),
    ],
    "bstr": [
        (
            "Who calls char_to_hexdigit?",
            ["src/escape_bytes.rs:346", "src/escape_bytes.rs:251", "src/escape_bytes.rs:252"],
        ),
        (
            "How does decode_last_lossy reach decode?",
            ["src/utf8.rs:830", "src/utf8.rs:771", "src/utf8.rs:631"],
        ),
        (
            "Where do valid non-ASCII characters pass through without escaping?",
            ["src/escape_bytes.rs:42", "src/escape_bytes.rs:44"],
        ),
    ],
    "click": [
        ("Who calls _build_prompt?", sites(TERMUI, 108, 250, 258, 321)),
        ("How does confirm reach _format_default?", sites(TERMUI, 321, 124, 128)),
        ("When does confirm abort after a negative answer?", sites(TERMUI, 335, 336, 343, 344)),
    ],
    "cobra": [
        ("Who calls findSuggestions?", ["command.go:781", "args.go:36", "args.go:61"]),
        ("How does Traverse reach hasNameOrAliasPrefix?", sites("command.go", 849, 805, 1571)),
        ("When is a command prefix accepted only for a single match?", sites("command.go", 805, 810, 813)),
    ],
    "immer": [
        (
            "Who calls processResult?",
            ["src/core/finalize.ts:31", "src/core/immerClass.ts:118", "src/core/immerClass.ts:177"],
        ),
        (
            "How does finishDraft reach freezeDraftCopies?",
            ["src/core/immerClass.ts:177", "src/core/finalize.ts:59", "src/core/finalize.ts:107"],
        ),
        (
            "When does a replacement result conflict with a modified draft?",
            sites("src/core/finalize.ts", 34, 36, 37, 38, 39),
        ),
    ],
    "humanizer": [
        ("Who calls IsUncountable?", sites(VOCABULARY, 266, 242)),
        (
            "How does FromPascalCase reach CapitalizeFirstLetter?",
            sites("src/Humanizer/StringHumanizeExtensions.cs", 128, 68, 71),
        ),
        ("When does the vocabulary leave an uncountable word unchanged?", sites(VOCABULARY, 242, 244, 245)),
    ],
    "commons-io": [
        ("Who calls doGetPath?", sites(FILENAME, 327, 746, 775)),
        ("How does getPathNoEndSeparator reach indexOfLastSeparator?", sites(FILENAME, 775, 335, 1004)),
        ("When does concat ignore the base path for a prefixed filename?", sites(FILENAME, 231, 235, 236)),
    ],
    "itoa": [
        ("Who calls divmod100?", sites("src/lib.rs", 231, 285, 302, 371, 388, 423, 437)),
        ("How does div_rem_1e16 reach mulhi?", ["src/lib.rs:469", "src/u128_ext.rs:7"]),
        (
            "When does div_rem_1e16 return a zero quotient without multiplication?",
            sites("src/lib.rs", 457, 459, 460),
        ),
    ],
    # Separate challenge set. Each caller and path requires at least two files.
    "werkzeug": [
        (
            "Who calls iri_to_uri?",
            sites(WERKZEUG + "urls.py", 116)
            + sites(WERKZEUG + "test.py", 274, 277)
            + sites(WERKZEUG + "wrappers/response.py", 653, 680, 685),
        ),
        (
            "How does send_from_directory reach wrap_file?",
            sites(WERKZEUG + "utils.py", 596, 492) + sites(WERKZEUG + "wrappers/request.py", 923),
        ),
        (
            "When does send_from_directory raise NotFound for a missing file?",
            sites(WERKZEUG + "utils.py", 593, 594),
        ),
    ],
    "yup": [
        ("Who calls sortFields?", ["src/util/sortFields.ts:9", "src/object.ts:367"]),
        (
            "How does partial reach sortFields?",
            ["src/object.ts:409", "src/object.ts:367", "src/util/sortFields.ts:9"],
        ),
        (
            "Where are excluded dependency edges skipped before the topological sort?",
            sites("src/util/sortFields.ts", 15, 21, 34),
        ),
    ],
    "mux": [
        ("Who calls newRouteRegexp?", ["regexp.go:41", "route.go:259"]),
        (
            "How does Route#Path reach newRouteRegexp?",
            ["route.go:427", "route.go:259", "regexp.go:41"],
        ),
        ("When does a cleaned request path cause a permanent redirect?", sites("mux.go", 195, 196, 197)),
    ],
    "commons-csv": [
        ("Who calls nextToken?", [CSV + "Lexer.java:349", CSV + "CSVParser.java:1046"]),
        (
            "How does nextRecord reach parseEncapsulatedToken?",
            [CSV + "CSVParser.java:1046"] + sites(CSV + "Lexer.java", 415, 511),
        ),
        (
            "When is trailing data after a closing quote appended or rejected?",
            sites(CSV + "Lexer.java", 540, 541, 542, 544),
        ),
    ],
    "json-net": [
        (
            "Who calls ToCamelCase?",
            [DOTNET + "Utilities/StringUtils.cs:155", DOTNET + "Serialization/CamelCaseNamingStrategy.cs:84"],
        ),
        (
            "How does SnakeCaseNamingStrategy#ResolvePropertyName reach ToSeparatedCase?",
            [DOTNET + "Serialization/SnakeCaseNamingStrategy.cs:84"]
            + sites(DOTNET + "Utilities/StringUtils.cs", 206, 218),
        ),
        (
            "When does the naming strategy leave dictionary keys unchanged?",
            sites(DOTNET + "Serialization/NamingStrategy.cs", 90, 92),
        ),
    ],
    "serde-json": [
        ("Who calls to_writer?", ["src/ser.rs:2177", "src/ser.rs:2218", "src/value/mod.rs:280"]),
        (
            "How does src/value/mod.rs:222 reach to_writer_pretty?",
            ["src/value/mod.rs:277", "src/ser.rs:2197"],
        ),
        ("Where does serializing a non-finite f64 write null?", sites("src/ser.rs", 169, 171, 173)),
    ],
}


def populate(name, folder, public):
    if name == "events":
        shutil.copytree(ROOT / "example", folder)
    elif name in SAMPLES:
        folder.mkdir()
        for path, source in SAMPLES[name].items():
            (folder / path).write_text(source + "\n", encoding="utf-8")
    else:
        commit, pattern = PROJECTS[name]
        data = subprocess.check_output(["git", "-C", str(public / name), "archive", commit], timeout=60)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for item in archive:
                if item.isfile() and re.fullmatch(pattern, item.name):
                    path = PurePosixPath(item.name)
                    if path.is_absolute() or ".." in path.parts:
                        raise ValueError("Unexpected archive path")
                    target = folder / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.extractfile(item).read())


def labels(root, sites):
    expected = {}
    for site in sites:
        path, number = site.rsplit(":", 1)
        line = (root / path).read_text(encoding="utf-8").splitlines()[int(number) - 1].strip()
        if not line:
            raise ValueError("Empty gold line " + site)
        expected[site] = line
    return expected


def source_lines(answer, *, codegraph):
    """Map numbered, file-qualified source to stripped text, ignoring empty lines."""
    lines = {}
    if codegraph:
        path = None
        for line in answer.splitlines():
            if header := re.match(r"^\*\*\x60([^\x60]+)\x60\*\*", line):
                path = header[1]
            elif path and (match := re.match(r"^ *(\d+)\t(.*)$", line)):
                lines[f"{path}:{match[1]}"] = match[2].strip()
    else:
        for page in json.loads(answer).get("snippets", []):
            for n, line in enumerate(page["untrusted_lines"], page["line"]):
                lines[f"{page['path']}:{n}"] = line.strip()
    return {k: v for k, v in lines.items() if v}


def overlap(first, second, *, codegraph):
    previous = source_lines(first, codegraph=codegraph)
    current = source_lines(second, codegraph=codegraph)
    return dict(
        first_lines=len(previous),
        second_lines=len(current),
        reused_lines=len(previous.items() & current.items()),
    )


def score(answer, expected, *, codegraph=False):
    """Count only the actual target line in a file-qualified, line-numbered source block."""
    lines = source_lines(answer, codegraph=codegraph)
    cited = set()
    if codegraph:
        for site in expected:
            file, number = site.rsplit(":", 1)
            if re.search(re.escape(file) + r":(?: \w+:)?" + number + r"(?!\d)", answer):
                cited.add(site)
    else:
        decoded = json.loads(answer)
        for item in pointers(decoded):
            cited.add(f"{item['path']}:{item['line']}")
    shown = [site for site, text in expected.items() if lines.get(site) == text]
    missing = {site.rsplit(":", 1)[0] for site in expected if site not in shown}
    return dict(
        shown=shown,
        cited_only=sorted(cited - set(shown) & expected.keys()),
        complete=len(shown) == len(expected),
        missing_files=len(missing),
    )


def pointers(decoded):
    for row in decoded.get("matches", []):
        yield row
        yield from row.get("evidence", [])
    yield from decoded.get("evidence", [])


def follow(client, answer, expected, tokenizer):
    """Give the older profiles four actual reads, in result order without consulting gold."""
    pages = []
    costs = []
    for item in pointers(json.loads(answer)):
        path, line = item["path"], item["line"]
        if any(
            p["path"] == path and p["line"] <= line < p["line"] + len(p["untrusted_lines"]) for p in pages
        ):
            continue
        args = dict(path=path, revision_id=item["digest"], line=max(1, line - 2), count=16)
        result = client.send(4 + len(pages), "tools/call", dict(name="file_at", arguments=args))
        text = result["content"][0]["text"]
        pages.append(json.loads(text))
        costs.append(measure(text, tokenizer))
        if len(pages) == 4:
            break
    checked = score(json.dumps(dict(snippets=pages)), expected)
    return dict(
        reads=len(pages),
        complete=checked["complete"],
        shown=checked["shown"],
        **{k: sum(item[k] for item in costs) for k in measure("", tokenizer)},
    )


class Session:
    """Line-delimited stdio. Keep the pipe open until the MCP reply arrives."""

    def __init__(self, process):
        self.process = process
        self.pending = b""

    def send(self, number, method, params):
        request = dict(jsonrpc="2.0", method=method, params=params)
        if number:
            request["id"] = number
        self.process.stdin.write((json.dumps(request) + "\n").encode())
        self.process.stdin.flush()
        if not number:
            return
        deadline = monotonic() + 90
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while monotonic() < deadline:
                if b"\n" not in self.pending:
                    if not selector.select(deadline - monotonic()):
                        break
                    block = os.read(self.process.stdout.fileno(), 65536)
                    if not block:
                        raise EOFError("MCP stopped before sending a reply")
                    self.pending += block
                    continue
                line, self.pending = self.pending.split(b"\n", 1)
                reply = json.loads(line)
                if reply.get("id") == number:
                    if "error" in reply or reply["result"].get("isError"):
                        raise RuntimeError("MCP error on " + method)
                    return reply["result"]
        raise TimeoutError(method)


@contextmanager
def session(command, cwd, env, root):
    with subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as process:
        try:
            client = Session(process)
            hello = client.send(
                1,
                "initialize",
                dict(
                    protocolVersion="2025-06-18",
                    rootUri=root.as_uri(),
                    capabilities={},
                    clientInfo={"name": "ContextVoyage comparison", "version": "1"},
                ),
            )
            client.send(None, "notifications/initialized", {})
            yield client, hello["serverInfo"]["version"]
        finally:
            process.stdin.close()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def measure(text, tokenizer):
    size = dict(bytes=len(text.encode()))
    if tokenizer:
        size["tokens"] = len(tokenizer.encode_ordinary(text))
    return size


def private_environment(home):
    home.mkdir(mode=0o700)
    return dict(
        os.environ,
        HOME=str(home),
        DO_NOT_TRACK="1",
        CODEGRAPH_TELEMETRY="0",
        CODEGRAPH_NO_DAEMON="1",
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_CACHE_HOME=str(home / "cache"),
    )


def summary(result, only=None):
    """Report exact coverage and cost in each cohort. Retain task-level misses."""
    cases = [c for c in result["cases"] if only is None or c["group"] == only]
    if not cases:
        raise ValueError("No cases selected")
    manifest = [(c["project"], c["query"], c["required"]) for c in cases]
    report = {k: v for k, v in result.items() if k != "cases"}
    if "projects" in report:
        names = {c["project"] for c in cases}
        report["projects"] = {k: v for k, v in report["projects"].items() if k in names}
        if "index_errors" in report:
            report["index_errors"] = {k: v for k, v in report["index_errors"].items() if k in names}
    report["labels_sha256"] = hashlib.sha256(json.dumps(manifest).encode()).hexdigest()
    report["groups"] = {}
    for group in dict.fromkeys([c["group"] for c in cases] + ([] if only else ["all"])):
        selected = [c for c in cases if group == "all" or c["group"] == group]
        scores = report["groups"][group] = dict(
            questions=len(selected), lines=sum(len(c["required"]) for c in selected)
        )
        for arm in result["profiles"]:
            answers = [c["answers"][arm] for c in selected]
            scores[arm] = dict(
                complete=sum(a["complete"] for a in answers),
                shown=sum(len(a["shown"]) for a in answers),
                cited_only=sum(len(a["cited_only"]) for a in answers),
                missing_files=sum(a["missing_files"] for a in answers),
                median_bytes=median(a["bytes"] for a in answers),
            )
            if "tokens" in answers[0]:
                scores[arm]["median_tokens"] = median(a["tokens"] for a in answers)
            if "repeat" in answers[0]:
                repeat = scores[arm]["repeat"] = dict(
                    first_bytes=sum(a["bytes"] for a in answers),
                    second_bytes=sum(a["repeat"]["bytes"] for a in answers),
                    shorter=sum(a["repeat"]["bytes"] < a["bytes"] for a in answers),
                    second_shown=sum(len(a["repeat"]["shown"]) for a in answers),
                )
                for key in ("first_lines", "second_lines", "reused_lines"):
                    repeat[key] = sum(a["repeat"][key] for a in answers)
                if "tokens" in answers[0]:
                    repeat.update(
                        first_tokens=sum(a["tokens"] for a in answers),
                        second_tokens=sum(a["repeat"]["tokens"] for a in answers),
                        second_median_tokens=median(a["repeat"]["tokens"] for a in answers),
                    )
            if "truncated" in answers[0]:
                scores[arm]["truncated"] = sum(a["truncated"] for a in answers)
                scores[arm]["status"] = dict(Counter(a["status"] for a in answers))
            if "followup" in answers[0]:
                scores[arm].update(
                    reads=sum(a["followup"]["reads"] for a in answers),
                    complete_after_reads=sum(a["followup"]["complete"] for a in answers),
                    shown_after_reads=sum(len(a["followup"]["shown"]) for a in answers),
                )
                if "tokens" in answers[0]:
                    scores[arm]["median_tokens_with_reads"] = median(
                        a["tokens"] + a["followup"]["tokens"] for a in answers
                    )
    # Each bit follows the order of the required lines in CASES. Counts
    # alone cannot tell readers which hop or consumer was missed.
    report["lines_by_task"] = []
    for c in cases:
        bits = {}
        for arm, answer in c["answers"].items():
            shown = set(answer.get("followup", answer)["shown"])
            bits[arm] = "".join("1" if k in shown else "0" for k in c["required"])
        entry = dict(project=c["project"], question=c["query"], hits=bits)
        if "explore" in c["answers"]:
            entry["explore_status"] = c["answers"]["explore"]["status"]
        report["lines_by_task"].append(entry)
    return report


def selection(frozen_only=False, cross_file_only=False):
    if cross_file_only:
        return CROSS_FILE_PROJECTS
    if frozen_only:
        return FROZEN_PROJECTS
    return CASES.keys() - CROSS_FILE_PROJECTS


def run(args):
    tokenizer = None
    if args.tokens:
        import tiktoken

        tokenizer = tiktoken.get_encoding("o200k_base")
    if args.codegraph:
        args.codegraph = str(Path(args.codegraph).resolve(strict=True))
    results = dict(profiles={}, cases=[])
    selected = selection(args.frozen_only, args.cross_file_only)
    if args.tokens:
        results["tokenizer"] = "o200k_base"
    if args.public_sources:
        results["projects"] = {k: v[0] for k, v in PROJECTS.items() if k in selected}
    if args.inspect:
        args.inspect.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        env = private_environment(work / "home")
        for name, cases in CASES.items():
            if name not in selected:
                continue
            if name in PROJECTS and not args.public_sources:
                continue
            print("Evaluating", name, file=sys.stderr, flush=True)
            root = work / name
            populate(name, root, args.public_sources)
            entries = []
            for question, sites in cases:
                entry = dict(
                    project=name,
                    query=question,
                    group="cross_file"
                    if name in CROSS_FILE_PROJECTS
                    else "frozen"
                    if name in FROZEN_PROJECTS
                    else "final"
                    if name in FINAL_PROJECTS
                    else "check"
                    if name in CHECK_PROJECTS
                    else "behavior"
                    if question.startswith("Where")
                    else "public"
                    if name in PROJECTS
                    else "synthetic",
                    required=sites,
                    answers={},
                )
                entries.append((entry, labels(root, sites)))
                results["cases"].append(entry)

            def evaluate(arm, command, settings, tool, *, compare=False):
                for pos, (entry, expected) in enumerate(entries):
                    with session(command, root if compare else work, settings, root) as (client, version):
                        if compare and version != CODEGRAPH:
                            raise ValueError(f"Expected CodeGraph {CODEGRAPH}, received {version}")
                        if arm not in results["profiles"]:
                            tools = client.send(2, "tools/list", {})["tools"]
                            if tool not in [t["name"] for t in tools]:
                                raise ValueError("Missing MCP tool " + tool)
                            results["profiles"][arm] = dict(
                                version=version,
                                tools=len(tools),
                                **measure(json.dumps(tools, separators=(",", ":")), tokenizer),
                            )
                        arguments = {"query": entry["query"]}
                        if tool == "locate_code":
                            arguments["kind"] = "planned" if arm == "main_planned" else "context"
                        result = client.send(3, "tools/call", dict(name=tool, arguments=arguments))
                        answer = "\n".join(block["text"] for block in result["content"])
                        if args.inspect:
                            (args.inspect / f"{name}-{pos}-{arm}.txt").write_text(answer)
                        entry["answers"][arm] = dict(
                            **score(answer, expected, codegraph=compare), **measure(answer, tokenizer)
                        )
                        if args.repeat and tool != "locate_code":
                            repeated = client.send(4, "tools/call", dict(name=tool, arguments=arguments))
                            second = "\n".join(block["text"] for block in repeated["content"])
                            entry["answers"][arm]["repeat"] = dict(
                                **score(second, expected, codegraph=compare),
                                **measure(second, tokenizer),
                                **overlap(answer, second, codegraph=compare),
                            )
                            if args.inspect:
                                (args.inspect / f"{name}-{pos}-{arm}-repeat.txt").write_text(second)
                        if tool == "contextvoyage_explore":
                            decoded = json.loads(answer)
                            entry["answers"][arm].update(
                                status=decoded["status"], truncated=decoded["truncated"], gaps=decoded["gaps"]
                            )
                        elif tool == "locate_code":
                            entry["answers"][arm]["followup"] = follow(client, answer, expected, tokenizer)

            def contextvoyage(checkout, enhanced, prefix):
                settings = dict(env, PYTHONPATH=str(checkout.resolve()))
                # The pinned comparison checkout predates the project rename.
                module = "contextvoyage"
                if prefix == "main":
                    (module,) = [p.parent.name for p in checkout.glob("*/__main__.py") if (p.parent / "engine.py").is_file()]
                cli = [sys.executable, "-m", module, "--db", str(work / f"{name}-{prefix}.sqlite")]
                flags = [FLAGS[name]] if enhanced and name in FLAGS else []
                raw = subprocess.check_output(
                    [*cli, "index", str(root), "--code", "--region-chunks", *flags],
                    cwd=work,
                    env=settings,
                    timeout=240,
                )
                errors = json.loads(raw)["errors"]
                if errors:
                    results.setdefault("index_errors", {}).setdefault(name, {})[prefix] = len(errors)
                return [*cli, "serve"], settings

            if args.baseline:
                command, settings = contextvoyage(args.baseline, True, "main")
                evaluate("main_compact", [*command, "--compact"], settings, "locate_code")
                evaluate("main_full", command, settings, "locate_code")
                evaluate("main_planned", [*command, "--compact"], settings, "locate_code")
            if args.syntax:
                command, settings = contextvoyage(ROOT, False, "syntax")
                evaluate("syntax", [*command, "--explore"], settings, "contextvoyage_explore")
            command, settings = contextvoyage(ROOT, True, "explore")
            evaluate("explore", [*command, "--explore"], settings, "contextvoyage_explore")
            if args.codegraph:
                subprocess.run(
                    [args.codegraph, "init", "--local-only"],
                    cwd=root,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    check=True,
                    timeout=180,
                )
                evaluate(
                    "codegraph",
                    [args.codegraph, "serve", "--mcp", "--no-watch", "--no-telemetry", "--path", str(root)],
                    env,
                    "codegraph_explore",
                    compare=True,
                )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codegraph", type=Path, help="Path to the pinned CodeGraph executable")
    parser.add_argument(
        "--baseline",
        type=Path,
        help=f"Trusted baseline checkout at {BASE}, or {CROSS_FILE_BASE} for cross-file",
    )
    parser.add_argument(
        "--syntax", action="store_true", help="Also measure Explore without optional compilers"
    )
    parser.add_argument(
        "--tokens",
        action="store_true",
        help="Use tiktoken o200k_base. The first use may fetch the vocabulary.",
    )
    parser.add_argument(
        "--public-sources", type=Path, help="Directory with local Git clones for all pinned public projects"
    )
    parser.add_argument(
        "--inspect", type=Path, help="New private directory for raw answers. Never commit these files."
    )
    parser.add_argument("--summary", action="store_true", help="Aggregate the measurements by cohort")
    parser.add_argument(
        "--repeat",
        action="store_true",
        help="Repeat each Explore request once in its session and separately measure the second reply",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--frozen-only", action="store_true", help="Run only the original frozen 18 questions")
    group.add_argument("--cross-file-only", action="store_true", help="Run the separate cross-file challenge")
    args = parser.parse_args()
    if (args.frozen_only or args.cross_file_only) and not args.public_sources:
        parser.error("The selected public projects require --public-sources")
    result = run(args)
    print(json.dumps(summary(result) if args.summary else result, indent=2))
