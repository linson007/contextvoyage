"""Matched small call, replacement and clean rebuild probes. No project code executed."""

import json
import sqlite3
import tempfile
from pathlib import Path

from contextvoyage import engine, graph

cases = {
    "Python": (
        "pricing.py",
        "checkout.py",
        "def quoteCost(x):\n    return x + 1",
        "from pricing import quoteCost\ndef checkout():\n    return quoteCost(10)",
        "10",
        {},
    ),
    "Java": (
        "Pricing.java",
        "Checkout.java",
        "class Pricing { static int quoteCost(int x){return x+1;} }",
        "class Checkout { int checkout(){return Pricing.quoteCost(10);} }",
        "10",
        {"java": True},
    ),
    "TypeScript": (
        "pricing.ts",
        "checkout.ts",
        "export function quoteCost(x:number){return x+1;}",
        "import {quoteCost} from './pricing';\nexport function checkout(){return quoteCost(10);}",
        "10",
        {"typescript": True},
    ),
    "JavaScript": (
        "pricing.js",
        "checkout.js",
        "export function quoteCost(x){return x+1;}",
        "import {quoteCost} from './pricing.js';\nexport function checkout(){return quoteCost(10);}",
        "10",
        {"typescript": True},
    ),
    "C#": (
        "Pricing.cs",
        "Checkout.cs",
        "public class Pricing { public static int quoteCost(int x){return x+1;} }",
        "public class Checkout { public int checkout(){return Pricing.quoteCost(10);} }",
        "10",
        {},
    ),
    "Go": (
        "pricing.go",
        "checkout.go",
        "package shop\nfunc quoteCost(x int) int {return x+1}",
        "package shop\nfunc checkout() int {return quoteCost(10)}",
        "10",
        {"go": True},
    ),
    "Rust": (
        "src/pricing.rs",
        "src/main.rs",
        "pub fn quoteCost(x: u32) -> u32 { x+1 }",
        "mod pricing;\nfn main(){ let _price = pricing::quoteCost(10); }",
        "10",
        {},
    ),
    "Kotlin": (
        "Pricing.kt",
        "Checkout.kt",
        "fun quoteCost(x: Int): Int { return x+1 }",
        "fun checkout(): Int { return quoteCost(10) }",
        "10",
        {},
    ),
}


def check(lang, data, flags):
    decl, caller, src, call, number, _ = data
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / decl).parent.mkdir(exist_ok=True)
        (root / decl).write_text(src + "\n")
        (root / caller).write_text(call + "\n")
        if lang == "Go":
            (root / "go.mod").write_text("module example.org/shop\n\ngo 1.22\n")
        if lang == "Rust":
            (root / "Cargo.toml").write_text('[package]\nname="shop"\nversion="0.1.0"\nedition="2021"\n')

        def index(db):
            result = engine.index(db, root, code=True, region_chunks=True, **flags)
            answer = graph.run(db, "contextvoyage_explore", query="Who calls quoteCost?")
            sites = [
                e
                for e in answer["evidence"]
                if e["path"] == caller
                and e["relation"]
                in (
                    "calls",
                    "py_calls",
                    "ts_calls",
                    "java_calls",
                    "go_calls",
                    "cs_calls",
                    "rust_calls",
                    "py_receiver",
                )
            ]
            return dict(
                errors=len(result["errors"]),
                status=answer["status"],
                gaps=answer["gaps"],
                declaration=any(m["path"] == decl for m in answer["matches"]),
                caller=any(e["line"] == call.count("\n") + 1 for e in sites),
                relations=sorted(set(e["relation"] for e in sites)),
                files=db.execute("SELECT count(*) FROM files").fetchone()[0],
            )

        db = sqlite3.connect(":memory:")
        before = index(db)
        replacement = (
            call.replace("Pricing.quoteCost(10)", number)
            .replace("pricing::quoteCost(10)", number)
            .replace("quoteCost(10)", number)
        )
        (root / caller).write_text(
            replacement + "\n" + ("#" if lang == "Python" else "//") + " quoteCost(10)\n"
        )
        after = index(db)
        clean = sqlite3.connect(":memory:")
        rebuilt = index(clean)
        edges = lambda con: sorted(con.execute("select * from edges"))
        result = dict(
            before=before, after=after, rebuild_equal=after == rebuilt and edges(db) == edges(clean)
        )
        db.close()
        clean.close()
        return result


original = cases["C#"]
cases["C# static class"] = (
    *original[:2],
    original[2].replace("class Pricing", "static class Pricing"),
    *original[3:],
)
for lang, data in cases.items():
    for flags in [{}, data[-1]] if data[-1] else [{}]:
        try:
            value = check(lang, data, flags)
        except Exception as e:
            value = {"error": type(e).__name__, "details": str(e)[:140]}
        print(json.dumps(dict(language=lang, compiler=list(flags), **value)), flush=True)
