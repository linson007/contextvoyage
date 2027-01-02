"""Compare inferred ordinary C# static links with .NET 8 SDK symbol binding, offline.

Requires the local mcr.microsoft.com/dotnet/sdk:8.0 Docker image. Only the
probe file and generated source enter the unprivileged container.
No fixture assembly, user checkout, package download or service is involved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

from contextvoyage import engine
from tests.test_csharp_static import CLASS, POSITIVES, USE

IMAGE = "mcr.microsoft.com/dotnet/sdk:8.0"
OTHER = "public class Other { public int Fee(int n) => n-1; }"
SCOPE = "namespace Features; "
METHOD = "int Total() => Pricing.Fee(10);"
CASES = {
    "caller parameter": "int Total(Other Pricing) => Pricing.Fee(10);",
    "escaped parameter": "int Total(Other @Pricing) => Pricing.Fee(10);",
    "field": "Other Pricing = new(); " + METHOD,
    "escaped field": "Other @Pricing = new(); " + METHOD,
    "read only property": "Other Pricing => new(); " + METHOD,
    "local": "int Total() { var Pricing = new Other(); return Pricing.Fee(10); }",
    "deconstruction": "int Total() { var (Pricing, _) = (new Other(), 1); return Pricing.Fee(10); }",
    "typed deconstruction": "int Total() { (Other Pricing, _) = (new Other(), 1); return Pricing.Fee(10); }",
    "for loop": "int Total() { for (var Pricing = new Other();;) return Pricing.Fee(10); }",
    "enumerator": "int Total(Other[] xs) { foreach(var Pricing in xs) return Pricing.Fee(10); return 0; }",
    "lambda": "int Total() { System.Func<Other,int> f = Pricing => Pricing.Fee(10); return f(new()); }",
    "typed lambda": "int Total() { System.Func<Other,int> f = (Other Pricing) => Pricing.Fee(10); return f(new()); }",
    "pattern": "int Total(object o) => o is Other Pricing ? Pricing.Fee(10) : 0;",
    "out variable": "static void Assign(out Other x) { x = new(); } int Total() { Assign(out var Pricing); return Pricing.Fee(10); }",
    "catch": "int Total() { try { return 0; } catch(Other Pricing) { return Pricing.Fee(10); } }",
    "nested receiver": "class Pricing { public static int Fee(int n) => 4; } " + METHOD,
    "different owner": METHOD.replace("Pricing", "Taxes"),
    "alternate namesake": METHOD.replace("Pricing", "Alternate.Pricing"),
    "literal": 'int Total() => "Pricing.Fee(10)".Length;',
    "comment": "int Total() => 0; // Pricing.Fee(10)\n",
}


def samples():
    manifest = {k: {"Pricing.cs": p, "Checkout.cs": u} for k, (p, u) in POSITIVES.items()}
    for name, method in CASES.items():
        other = OTHER
        if name == "catch":
            other = OTHER.replace("Other {", "Other : System.Exception {")
        if name == "different owner":
            other = CLASS.replace("Pricing", "Taxes")
        if name == "alternate namesake":
            other = "namespace Alternate { " + CLASS + " }"
        manifest[name] = {
            "Pricing.cs": CLASS,
            "Checkout.cs": "class Checkout { " + method + " }",
            "Other.cs": other,
        }
    manifest["global type alias"] = {
        "Pricing.cs": "namespace Catalog; " + CLASS,
        "Checkout.cs": "using Catalog; " + SCOPE + USE,
        "Global.cs": "global using Pricing = Alternate; " + CLASS.replace("Pricing", "Alternate"),
    }
    manifest["inherited field"] = {
        "Pricing.cs": CLASS,
        "Checkout.cs": USE.replace("Checkout {", "Checkout : Base {"),
        "Other.cs": OTHER + " class Base { protected Other Pricing = new(); }",
    }
    manifest["primary constructor"] = {
        "Pricing.cs": CLASS,
        "Checkout.cs": USE.replace("Checkout {", "Checkout(Other Pricing) {"),
        "Other.cs": OTHER,
    }
    return manifest


def binding_variants():
    """A second, independent set of locals, symbols and pattern scopes."""
    tests = {
        "postfix parameter": "int Total(int x, Other Pricing) => Pricing.Fee(x);",
        "var pattern": "int Total(Other x) => x is var Pricing ? Pricing.Fee(5) : 0;",
        "property pattern": "int Total(Other x) => x is { } Pricing ? Pricing.Fee(3) : 0;",
        "escaped property pattern": "int Total(Other x) => x is { } @Pricing ? Pricing.Fee(3) : 0;",
        "typed property pattern": "int Total(object x) => x is Other { } Pricing ? Pricing.Fee(5) : 0;",
        "property default": "int Total(Other x) => x switch { { } Pricing => Pricing.Fee(1), _ => 0 };",
        "typed switch": "int Total(object x) => x switch { Other Pricing => Pricing.Fee(1), _ => 0 };",
        "switch branch": "int Total(object x) { switch(x) { case Other Pricing: return Pricing.Fee(3); default: return 0; } }",
        "nested designation": "int Total() { var ((Pricing, _), _) = ((new Other(), 2), 3); return Pricing.Fee(1); }",
        "foreach tuple": "int Total((Other,int)[] xs) { foreach(var (Pricing,_) in xs) return Pricing.Fee(2); return 0; }",
        "foreach explicit tuple": "int Total((Other,int)[] xs) { foreach((Other Pricing, int j) in xs) return Pricing.Fee(j); return 0; }",
        "positional pattern": "int Total((Other,int) t) => t is (var Pricing, _) ? Pricing.Fee(2) : 0;",
        "array pattern": "int Total(Other[] xs) => xs is [var Pricing] ? Pricing.Fee(2) : 0;",
        "anonymous": "int Total(){ System.Func<Other,int> f = delegate (Other Pricing){return Pricing.Fee(9);};return f(new()); }",
        "lambda block": "int Total(){ System.Func<Other,int> f = @Pricing => { return Pricing.Fee(3); };return f(new()); }",
        "anonymous discard": "int Total() { System.Func<int> f = () => { Other @Pricing = new(); return Pricing.Fee(7); }; return f(); }",
        "local method": "int Total() { int Get(Other Pricing) => Pricing.Fee(6); return Get(new()); }",
        "nested conditional": "int Total(Other x) { if (x is { } Pricing && Pricing.Fee(1)>0) return 1; return 0; }",
        "property value": "Other @Pricing { get; } = new(); " + METHOD,
        "static property": "static Other Pricing => new(); " + METHOD,
        "unicode parameter": r"int Total(Other Pr\u0069cing) => Pricing.Fee(10);",
        "unicode escaped field": r"Other @Pr\u0069cing = new(); " + METHOD,
        "unicode local": r"int Total() { var Pr\u0069cing = new Other(); return Pricing.Fee(5); }",
        "unicode nested type": r"class Pr\u0069cing { public static int Fee(int n)=>1; } " + METHOD,
        "unicode nonbmp escape": r"int Total(Other Pr\U00000069cing) => Pricing.Fee(10);",
        "field with inferred initializer": "readonly Other @Pricing = new(); " + METHOD,
        "positive caller": "int Total(Other current) => Pricing.Fee(current.Fee(1));",
        "positive local": "int Total() { var local = new Other(); return Pricing.Fee(local.Fee(1)); }",
        "positive pattern": "int Total(Other x) => x is { } value ? Pricing.Fee(value.Fee(4)) : 0;",
        "positive nested": "int Total() => Pricing.Fee(Pricing.Fee(1));",
        "positive method chain": "int Total() => Pricing.Fee(3) + Pricing.Fee(2);",
        "positive disjoint": "int Total() => Pricing.Fee(3);\n int More() => Pricing.Fee(4);",
        "positive different method": "int Total() { var Pricing = new Other(); return Pricing.Fee(5); }\n int OtherTotal() => Pricing.Fee(4);",
        "positive constructor delegation": "public Checkout():this(0){} public Checkout(int x){ var next=Pricing.Fee(x); }",
    }
    cases = {
        name: {"Pricing.cs": CLASS, "Checkout.cs": "class Checkout { " + method + " }", "Other.cs": OTHER}
        for name, method in tests.items()
    }
    return cases


def bind(cases):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        shutil.copyfile(Path(__file__).parent / "containers/Bindings.cs", folder / "Bindings.cs")
        (folder / "Bindings.cs").chmod(0o644)
        folder.chmod(0o755)
        source = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--read-only",
            "--network=none",
            "--user=65534:65534",
            "--cap-drop=ALL",
            "--tmpfs=/tmp:exec,size=256m,mode=1777",
            "--interactive",
            "--env=HOME=/tmp/cli",
            "--env=DOTNET_CLI_TELEMETRY_OPTOUT=1",
            "--env=DOTNET_NOLOGO=1",
            "--mount",
            f"type=bind,source={folder},target=/source,readonly",
            IMAGE,
            "sh",
            "-ec",
            """cd /tmp
            bin=$(echo /usr/share/dotnet/sdk/8.*/Roslyn/bincore)
            cp "$bin/Microsoft.CodeAnalysis.dll" "$bin/Microsoft.CodeAnalysis.CSharp.dll" .
            for ref in /usr/share/dotnet/packs/Microsoft.NETCore.App.Ref/8.*/ref/net8.0/*.dll ./*.dll
            do echo "-r:$ref"; done > refs.rsp
            dotnet "$bin/csc.dll" -nologo -noconfig -out:Bindings.dll @refs.rsp /source/Bindings.cs </dev/null >&2
            dotnet exec --runtimeconfig "$bin/csc.runtimeconfig.json" Bindings.dll""",
        ]
        return json.loads(subprocess.check_output(source, input=json.dumps(cases), text=True, timeout=180))


def run(*, patterns=False):
    cases = binding_variants() if patterns else samples()
    baseline = bind(cases)
    observed = {}
    for name, files in cases.items():
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            for path, text in files.items():
                (root / path).write_text(text)
            stats = engine.index(db, root)
            assert not stats["errors"], (name, stats)
            observed[name] = [
                line
                for (line,) in db.execute(
                    "SELECT line FROM edges WHERE path='Checkout.cs' AND rel='cs_calls' "
                    "AND dst LIKE 'csharp:Pricing.cs.%.Fee' ORDER BY line"
                )
            ]
    expected = baseline["sites"]
    assert set(expected) == set(observed)
    # The graph stores a single caller / target / line, even for two uses
    # of the same method on one line. Preserve the raw occurrences as well.
    mismatch = [name for name, sites in expected.items() if sorted(set(sites)) != observed[name]]
    repeated = [name for name, sites in expected.items() if len(sites) != len(set(sites))]
    return dict(
        image=IMAGE,
        sdk_runtime=baseline["runtime"],
        roslyn=baseline["roslyn"],
        manifest_sha256=hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest(),
        cases=len(cases),
        positives=sum(bool(sites) for sites in expected.values()),
        controls=sum(not sites for sites in expected.values()),
        mismatches=mismatch,
        repeated_on_one_line=repeated,
        compiler=expected,
        inferred=observed,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patterns", action="store_true", help="Check additional receiver bindings")
    result = run(patterns=parser.parse_args().patterns)
    print(json.dumps(result, indent=2))
    if result["mismatches"]:
        raise SystemExit(1)
