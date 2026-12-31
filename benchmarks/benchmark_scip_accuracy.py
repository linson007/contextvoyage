"""Score native compiler call targets at independently resolved SCIP invocation lines."""

import argparse
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from contextvoyage import __version__, engine, languages, scip_calls, scip_manifest

MODES = {"java": (".java", "java_calls"), "typescript": (".ts", "ts_calls"), "go": (".go", "go_calls")}


def family(language, path, name):
    """Mirror the local compiler's qualified name, ignoring overload signatures."""
    parts = [languages.text(name)]
    parent = name.parent
    if language == "go" and parent.type == "method_declaration":
        receiver = languages.field(parent, "receiver")
        if not receiver or not receiver.named_children:
            return None
        param = receiver.named_children[0]
        typ = languages.field(param, "type")
        while typ and typ.type in ("pointer_type", "generic_type"):
            typ = typ.named_children[0]
        if not typ or typ.type != "type_identifier":
            return None
        parts.append(languages.text(typ))
    parent = parent.parent
    while parent:
        if parent.type in (
            "class_declaration",
            "interface_declaration",
            "record_declaration",
            "enum_declaration",
            "abstract_class_declaration",
            "method_definition",
            "function_declaration",
            "variable_declarator",
        ):
            owner = languages.field(parent, "name")
            if owner:
                parts.append(languages.text(owner))
        parent = parent.parent
    return language + ":" + path + "." + ".".join(reversed(parts))


def reference(db, language, head):
    suffix, _ = MODES[language]
    definitions = defaultdict(set)
    calls = set()
    paths = [p for (p,) in db.execute("SELECT DISTINCT path FROM occurrences") if p.endswith(suffix)]
    for path in paths:
        for caller, node, target in scip_calls.sites(db, "", head, path):
            if target is None:
                definitions[caller].add(family(language, path, node))
            else:
                # Compiler edges cite the start of the invocation, even for chained calls.
                calls.add((path, node.start_point[0] + 1, caller, target))
    resolved = {
        s: next(iter(names)) for s, names in definitions.items() if len(names) == 1 and None not in names
    }
    expected = {
        (path, line, resolved[target])
        for path, line, caller, target in calls
        if caller in resolved and target in resolved
    }
    return expected, {
        "covered_files": len(paths),
        "linked_calls": len(calls),
        "unmapped_calls": sum(a not in resolved or b not in resolved for _, _, a, b in calls),
    }


def metrics(tp, fp, fn):
    return {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
    }


def score(expected, predictions, details=False):
    if not expected:
        raise ValueError("No comparable SCIP calls with in-repository definitions")
    sites = {(p, n) for p, n, _ in expected}
    observed = {edge for edge in predictions if edge[:2] in sites}
    tp = len(expected & observed)
    fp = len(observed - expected)
    fn = len(expected - observed)
    result = {
        "scored_lines": len(sites),
        "excluded_predictions": len(predictions - observed),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        **metrics(tp, fp, fn),
    }

    if details:
        result["false_positives"] = sorted(observed - expected)[:25]
        result["false_negatives"] = sorted(expected - observed)[:25]
    return result


def normalize(language, dst):
    if language == "java":
        path, separator, method = dst.rpartition(".java.")
        return path + separator + method.partition("(")[0]
    return dst


def single_checkout(db):
    """Prefer path/line lookups to scanning one revision per imported occurrence."""
    db.execute("DROP INDEX occurrence_paths")


def benchmark(root, manifest, language, details=False):
    suffix, relation = MODES[language]
    with closing(sqlite3.connect(":memory:")) as db:
        result = engine.index(db, root, True, code=True, **{language: True})
        if result["errors"]:
            raise ValueError("Indexing errors prevent scoring")
        revisions = db.execute("SELECT prefix,head FROM revisions").fetchall()
        if len(revisions) != 1 or revisions[0][0]:
            raise ValueError("Expected one Git checkout")
        head = revisions[0][1]
        # Freeze native predictions before installing any compiler exports.
        predictions = {
            (path, line, normalize(language, dst))
            for path, line, dst in db.execute("SELECT path,line,dst FROM edges WHERE rel=?", (relation,))
        }
        single_checkout(db)
        with db:
            db.execute("BEGIN")
            scip_manifest.refresh(db, manifest)
        expected, coverage = reference(db, language, head)
        return dict(
            version=__version__,
            language=language,
            revision=head,
            indexed_files=sum(p.endswith(suffix) for (p,) in db.execute("SELECT path FROM files")),
            export_digest=dict(db.execute("SELECT prefix,digest FROM scip_imports")).get(""),
            **coverage,
            **score(expected, predictions, details),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--scip-manifest", type=Path, required=True)
    parser.add_argument("--language", choices=MODES, required=True)
    parser.add_argument(
        "--details", action="store_true", help="Include up to 25 local examples per error type"
    )
    args = parser.parse_args()
    try:
        print(json.dumps(benchmark(args.root, args.scip_manifest, args.language, args.details), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
