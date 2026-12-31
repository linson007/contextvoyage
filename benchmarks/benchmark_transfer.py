"""Compare planned lookup with and without compound matching on identical public parent indexes."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_context, benchmark_git_context
from contextvoyage import query_plan

PINS = {
    "commons-text": "a346c30d8881a8cf3895c8bf77e43ac5eea8cc7c",
    "commons-csv": "9b5eaf2acd645cd24d5a7cfa509cc3b87b76832b",
    "spring-data-commons": "c9a867ea9a6293ebe93f64cc27a6cb1ba2391dcf",
}


HELD_OUT = {
    "commons-codec": "f3c64a6736165042df130fb344330dd11a580a66",
    "commons-io": "ad45beb22d0434a849b9beb71645e62e61c96729",
    "gson": "e44a74aa314719656369f5f6773fe0d358f8a8cd",
}


FRESH = {
    "commons-cli": "bc5e8591eb97f6ec3234a6b7ac824eab7559d258",
    "commons-validator": "4e377788879a0ea0b5d716346fbd7e6e08506cac",
    "error-prone": "8033cb820eae4af2b5cd4ef5a07f1c0525d07b17",
}


OWNER_TRIAL = {
    "commons-lang": "79782e2663415042a360d8366b0ed873ba1eb9fe",
    "commons-compress": "2336ed171aad62d9ee93993b62149813912f9f84",
    "jsoup": "d90d57521d931db7bf7ee464a4c0a1a9293db088",
}


def measure(repo, sha, count, *, members=False, identifiers=False, owners=False):
    retrieve = benchmark_context.retrieve

    def paired(db, cases, strategies):
        yield from retrieve(db, cases, strategies)
        db.commit()
        signal, empty = ("compounds", set())
        if identifiers:
            signal, empty = "identifiers", ([], False)
        elif members:
            signal, empty = "qualified", ([], False)
        elif owners:
            signal, empty = "owner_hints", []
        with patch.object(query_plan, signal, return_value=empty):
            for row in retrieve(db, cases, ["planned"]):
                yield {**row, "system": "without_" + ("members" if members else signal)}

    with patch.object(benchmark_context, "retrieve", paired):
        return benchmark_git_context.measure(repo, sha, count, method_context=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--count", type=int, default=10)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--owners", action="store_true")
    mode.add_argument("--members", action="store_true")
    mode.add_argument("--identifiers", action="store_true")
    args = parser.parse_args()
    projects = FRESH if args.identifiers else {**PINS, **HELD_OUT} if args.members else PINS
    if args.owners:
        projects = {**FRESH, **OWNER_TRIAL}
    print(
        json.dumps(
            {
                name: measure(
                    args.root / name,
                    sha,
                    args.count,
                    members=args.members,
                    identifiers=args.identifiers,
                    owners=args.owners,
                )
                for name, sha in projects.items()
            },
            indent=2,
        )
    )
