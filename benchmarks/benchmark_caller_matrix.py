"""Cross-file call-site regression grid. Only generated inputs, never run the fixtures.

Twenty direct invocations, twenty unrelated declarations with convincing
lookalikes and one second workspace in each of eight languages. Use --syntax
to repeat the compiler-dependent cells without compilers. Family variants
are correlated, so this is a correctness check, not a population estimate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph

LANGUAGES = ("py", "java", "ts", "js", "go", "cs", "rs", "kt")
COMPILERS = {"java": "java", "ts": "typescript", "js": "typescript", "go": "go"}
EXPRS = ("@", "(@)", "@ + 1", "3 * @", "1 + @ * 2", "(@ + 2) * 3", "100 - @", "(@) + 0", "1 + (@)", "(@ * 4)")
RELATIONS = {
    "py": "py_calls",
    "java": "java_calls",
    "ts": "ts_calls",
    "js": "ts_calls",
    "go": "go_calls",
    "cs": "cs_calls",
    "kt": "kotlin_calls",
    "rs": "rust_calls",
}


def fixture(ext, holdout=False, edited=False):
    owner, use = ("Clock", "Calendar") if holdout else ("Rates", "Invoice")
    package = owner.lower()
    cfamily = ext in {"java", "cs"}
    names = (
        [("weekStart", "workDay")]
        if holdout
        else [(f"invoiceFee{i:02}", f"offerFee{i:02}") for i in range(20)]
    )
    decl, calls = [], []
    # Construct source locations while writing, independent of the index.
    if cfamily:
        decl.append(f"class {owner} {{")
        calls.append(f"class {use} {{")
    if ext == "go":
        decl.append("package billing")
        calls.append("package billing")
    if ext == "rs":
        calls.append(f"mod {package};")
    if ext == "py":
        calls.append(f"import {package} as ref")
    if ext in {"ts", "js"}:
        calls.append(f"import * as ref from './{package}" + (".js';" if ext == "js" else "';"))
    prefix = {
        "rs": package + "::",
        "java": owner + ".",
        "cs": owner + ".",
        "py": "ref.",
        "ts": "ref.",
        "js": "ref.",
    }.get(ext, "")
    target = (owner if cfamily or ext == "kt" else "src/" + package if ext == "rs" else package) + "." + ext
    origin = (use if cfamily or ext == "kt" else "src/lib" if ext == "rs" else use.lower()) + "." + ext

    def function(name, body, exported=False):
        if ext == "py":
            return [f"def {name}(x):", f"    return {body}"]
        if ext in {"java", "cs"}:
            return [f" public static int {name}(int x) {{", f"  return {body};", " }"]
        if ext == "rs":
            return [f"pub fn {name}(x: i32) -> i32 {{", f"    {body}", "}"]
        if ext == "go":
            return [f"func {name}(x int) int {{", f"    return {body}", "}"]
        if ext == "kt":
            return [f"fun {name}(x: Int): Int {{", f"    return {body}", "}"]
        return [
            ("export " if exported else "")
            + f"function {name}(x"
            + (": number" if ext == "ts" else "")
            + ") {",
            f"  return {body};",
            "}",
        ]

    answers = {}
    for i, (active, silent) in enumerate(names):
        for symbol in (active, silent, silent + "Extra"):
            answers[symbol] = dict(declaration=[target, len(decl) + 1], sites=[])
            decl.extend(function(symbol, "x + 1", True))
        del answers[silent + "Extra"]
        comment = "#" if ext == "py" else "//"
        calls.extend([""] * (i % 3) + [f"{comment} {prefix}{silent}(x) or {prefix}{active}(x)"])
        arg = "x + 1" if i >= 10 else "x"
        expr = "2 + (@ * 2)" if holdout else EXPRS[i % len(EXPRS)]
        if not edited:
            answers[active]["sites"].append([origin, len(calls) + 2])
        body = expr.replace("@", arg if edited else f"{prefix}{active}({arg})")
        calls.extend(function("charge" + str(i), body))
        calls.extend(function("preview" + str(i), f"{prefix}{silent}Extra(x)"))
    if cfamily:
        calls.append("}")
        decl.append("}")
    files = {target: "\n".join(decl) + "\n", origin: "\n".join(calls) + "\n"}
    if ext == "rs":
        files["Cargo.toml"] = '[package]\nname="billing"\nversion="0.1.0"\nedition="2021"\n'
    if ext == "go":
        files["go.mod"] = "module example.org/billing\n\ngo 1.22\n"
    return files, answers


def observe(db, ext, expected, sources):
    rows = {}
    for name, gold in expected.items():
        packet = graph.run(db, "contextvoyage_explore", query=f"Who calls {name}?")
        site = gold["declaration"]
        declaration = [[x["path"], x["line"]] for x in packet["matches"]] == [site]
        calls = [
            row
            for row in packet["evidence"]
            if row["relation"] in set(RELATIONS.values()) | {"calls", "py_receiver"}
        ]
        citations = sorted([[c["path"], c["line"]] for c in calls])
        digests = all(hashlib.sha256(sources[c["path"]].encode()).hexdigest() == c["digest"] for c in calls)
        rows[name] = {
            "declaration": declaration,
            "sites": citations,
            "exact": citations == gold["sites"] and declaration and digests,
            "extra": [v for v in citations if v not in gold["sites"]],
            "wrong_relation": [r["relation"] for r in calls if r["relation"] != RELATIONS.get(ext)],
            "source": all(
                any(
                    snippet["path"] == path
                    and 0 <= line - snippet["line"] < len(snippet["untrusted_lines"])
                    and snippet["untrusted_lines"][line - snippet["line"]]
                    == sources[path].splitlines()[line - 1]
                    for snippet in packet["snippets"]
                )
                for path, line in gold["sites"]
            ),
            "status": packet["status"],
            "gaps": packet["gaps"],
        }
    return rows


def run(ext, holdout, syntax, *, kotlin=False):
    options = {COMPILERS[ext]: True} if ext in COMPILERS and not syntax else {}
    if ext == "kt" and kotlin and not syntax:
        options["kotlin"] = True
    with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        root = Path(tmp)

        def index(conn, edited):
            files, gold = fixture(ext, holdout, edited)
            for name, content in files.items():
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(content, encoding="utf8")
            result = engine.index(conn, root, code=True, region_chunks=True, **options)
            if result["errors"]:
                raise ValueError((ext, result["errors"]))
            return observe(conn, ext, gold, files)

        def facts(conn):
            return sorted(conn.execute("SELECT * FROM edges"))

        before = index(db, False)
        after = index(db, True)
        with closing(sqlite3.connect(":memory:")) as fresh:
            rebuild_equal = index(fresh, True) == after and facts(db) == facts(fresh)
        sources, labels = fixture(ext, holdout)
        positive = [v for k, v in before.items() if labels[k]["sites"]]
        negative = [v for k, v in before.items() if not labels[k]["sites"]]
        return dict(
            language=ext,
            compiler=list(options),
            holdout=holdout,
            manifest=hashlib.sha256(json.dumps([sources, labels], sort_keys=True).encode()).hexdigest(),
            declarations=sum(r["declaration"] for r in before.values()),
            positive=len(positive),
            negative=len(negative),
            correct_positive=sum(r["exact"] for r in positive),
            correct_negative=sum(r["exact"] for r in negative),
            excerpt_covers_caller=sum(r["source"] for r in positive),
            extra_sites=sum(len(r["extra"]) for r in before.values()),
            unexpected_relations=sum(len(r["wrong_relation"]) for r in before.values()),
            warnings=sorted({g for r in positive for g in r["gaps"]}),
            failures=[k for k, r in before.items() if not r["exact"]],
            stale_sites=sum(len(r["sites"]) for r in after.values()),
            after_exact=sum(r["exact"] for r in after.values()),
            fresh_equal=rebuild_equal,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--syntax", action="store_true")
    parser.add_argument("--kotlin", action="store_true", help="Check Kotlin/JVM with the standalone compiler")
    parser.add_argument("--languages", nargs="+", choices=LANGUAGES, default=LANGUAGES)
    args = parser.parse_args()
    records = []
    for language in args.languages:
        if args.syntax and language not in COMPILERS and language != "kt":
            continue
        for secondary in (False, True):
            row = run(language, secondary, args.syntax, kotlin=args.kotlin)
            print(json.dumps(row), flush=True)
            records.append(row)
    for row in records:
        expected = (row["language"] != "kt" or args.kotlin) and not args.syntax
        n = row["positive"] + row["negative"]
        if (
            row["correct_positive"] != (row["positive"] if expected else 0)
            or row["correct_negative"] != row["negative"]
            or row["extra_sites"]
            or row["unexpected_relations"]
            or row["stale_sites"]
            or row["after_exact"] != n
            or not row["fresh_equal"]
            or (not expected and "call_path_unverified" not in row["warnings"])
        ):
            raise SystemExit("Unexpected result. Check the JSON rows before using them.")
