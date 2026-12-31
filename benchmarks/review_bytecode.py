"""Prepare a label-free packet or compare two independently returned JVM call-site reviews."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from benchmarks.benchmark_bytecode import locked
from contextvoyage.json_util import unique

# Use JVM binary owners and erased descriptors, without analyzer-specific JAR IDs.
TYPE = r"(?:\[*(?:[BCDFIJSZ]|L[\w$/]+;))"
MEMBER = re.compile(rf"[\w.$]+#[\w$]+\((?:{TYPE})*\)(?:V|{TYPE})")


def sites():
    projects, labels = locked()
    result = {}
    for name, spec in labels.items():
        repo, revision = projects[name]["repo"], projects[name]["revision"]
        for path, rows in spec["files"].items():
            for line, _, expected in rows:
                url = f"https://github.com/{repo}/blob/{revision}/{path}#L{line}"
                key = hashlib.sha256(url.encode()).hexdigest()[:16]
                if key in result:
                    raise ValueError("Duplicate review location")
                result[key] = url, expected.split(":", 2)[2] if expected else "JDK"
    return dict(sorted(result.items()))


def packet(sample):
    return dict(
        reviewer="",
        sites=[dict(id=key, source=url, target="", rationale="") for key, (url, _) in sample.items()],
    )


def validate(sample, review):
    reviewer = review["reviewer"]
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Missing reviewer pseudonym")
    answers = {}
    for row in review["sites"]:
        key, value = row["id"], row["target"]
        if key in answers or key not in sample or sample[key][0] != row["source"]:
            raise ValueError("Duplicate or unknown site")
        if not isinstance(value, str) or (value not in ("JDK", "abstain") and not MEMBER.fullmatch(value)):
            raise ValueError("Expected binary.Owner#method(descriptor)return, JDK or abstain")
        if not isinstance(row["rationale"], str) or not row["rationale"].strip():
            raise ValueError("Missing rationale")
        answers[key] = value
    if answers.keys() != sample.keys():
        raise ValueError("Incomplete review")
    return reviewer.strip().casefold(), answers


def reconcile(sample, first, second):
    one, a = validate(sample, first)
    two, b = validate(sample, second)
    if one == two:
        raise ValueError("Use two distinct reviewers")
    abstained = [k for k in sample if "abstain" in (a[k], b[k])]
    disagreed = [k for k in sample if a[k] != b[k] and k not in abstained]
    agreed = [k for k in sample if a[k] == b[k] and a[k] != "abstain"]
    conflicts = [k for k in agreed if a[k] != sample[k][1]]
    return dict(
        total=len(sample),
        jointly_labeled=len(sample) - len(abstained),
        agreement=len(agreed),
        abstentions=abstained,
        disagreements=disagreed,
        conflicts_with_bytecode=conflicts,
        needs_adjudication=sorted(abstained + disagreed + conflicts),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=Path, nargs=2)
    args = parser.parse_args()
    sample = sites()
    result = (
        reconcile(sample, *(json.loads(f.read_bytes(), object_pairs_hook=unique) for f in args.reviews))
        if args.reviews
        else packet(sample)
    )
    print(json.dumps(result, indent=2))
    if result.get("needs_adjudication"):
        raise SystemExit("Adjudication required before publication")


if __name__ == "__main__":
    main()
