"""Score all OPAL JCG VirtualCalls and Java8InterfaceMethods cases without running application code."""

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import __version__, engine, graph

REVISION = "4737aac8c2652acded1c4505961b6af52d06ceeb"
SUITES = {
    "VirtualCalls.md": "c1c12bc8aa2887e89294cbc79a3b30ef5d223388ba68bd864126e02105294686",
    "Java8InterfaceMethods.md": "47f017513b113c9a97a25731bdc9ba87ecadd987428ac1322f794051a45175a7",
}


def targets(annotation, field):
    group = re.search(rf'\b{field}\s*=\s*(\{{[^}}]+\}}|"[^"]+")', annotation)
    return sorted(re.findall(r'"L([^;]+);"', group[1])) if group else []


def cases(document):
    for case, path, source in re.findall(
        r"^## (\w+)\s.*?^```java\n// (\S+\.java)\n(.*?)^```", document, re.M | re.S
    ):
        if not re.fullmatch(r"\w+/\w+\.java", path):
            raise ValueError("Invalid fixture name")
        labels = []
        for annotation in re.findall(r"@DirectCall\((.*?)\)", source, re.S):
            line = int(re.search(r"\bline\s*=\s*(\d+)", annotation)[1])
            name = re.search(r'\bname\s*=\s*"(\w+)"', annotation)[1]
            required = targets(annotation, "resolvedTargets")
            if not required or f".{name}(" not in source.splitlines()[line - 1]:
                raise ValueError(f"Invalid site {case} {line}")
            labels.append((line, name, required, targets(annotation, "prohibitedTargets")))
        # Preserve line numbers, remove both annotation wrappers and their imports.
        clean = re.sub(
            r"import lib\.annotations\.[^\n]*|@DirectCalls?\(.*?\)(?=\s*(?:public|default|static|protected|private))",
            lambda m: "\n" * m[0].count("\n"),
            source,
            flags=re.S,
        )
        if not labels or "DirectCall" in clean or "Targets" in clean:
            raise ValueError("Unexpected upstream annotation")
        yield case, path, clean, labels


def measure(case, path, clean, labels):
    with TemporaryDirectory() as home, closing(sqlite3.connect(":memory:")) as db:
        file = Path(home, path)
        file.parent.mkdir()
        file.write_text(clean)
        if engine.index(db, Path(home), java=True)["errors"]:
            raise ValueError("Failed to parse fixture")
        for line, name, expected, prohibited in labels:
            found = set()
            for row in db.execute(
                """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                         WHERE rel='java_calls' AND path=? AND line=?""",
                (path, line),
            ):
                if not row[2].endswith("." + name):
                    continue
                fact = graph.fact(db, row, {})
                for node in fact.get("receiver_candidates") or fact.get("dispatch_candidates", [row[2]]):
                    owner = node.removeprefix(f"java:{path}.").rsplit(".", 1)[0]
                    found.add(path.split("/")[0] + "/" + owner)
            yield dict(
                case=case,
                line=line,
                method=name,
                expected=expected,
                prohibited=prohibited,
                predicted=sorted(found),
                missed=sorted(set(expected) - found),
                forbidden=sorted(found.intersection(prohibited)),
                extra=sorted(found - set(expected) - set(prohibited)),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()
    before = fingerprint()
    fixtures = []
    for name, digest in SUITES.items():
        data = (args.checkout / "jcg_testcases/src/main/resources/java" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("JCG fixture changed")
        fixtures.extend(cases(data.decode()))
    if len(fixtures) != 11 or sum(len(x[-1]) for x in fixtures) != 13:
        raise ValueError("Incomplete JCG suite")
    rows = [r for fixture in fixtures for r in measure(*fixture)]
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    print(
        json.dumps(
            dict(
                version=__version__,
                analyzer_sha256=before,
                jcg=REVISION,
                suites=SUITES,
                sites=len(rows),
                exact=sum(r["expected"] == r["predicted"] for r in rows),
                **{
                    k: sum(len(r[k]) for r in rows)
                    for k in ("expected", "missed", "prohibited", "forbidden", "extra")
                },
                results=rows,
            ),
            indent=2,
        )
    )
    if any(r["missed"] or r["forbidden"] for r in rows):
        raise SystemExit("Review required or forbidden target discrepancies")


if __name__ == "__main__":
    main()
