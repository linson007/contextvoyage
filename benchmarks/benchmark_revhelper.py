"""Audit explicit published review labels without importing comments or identities."""

import argparse
import csv
import json
from pathlib import Path

from contextvoyage.git_sources import git
from contextvoyage.review_policy import propose, shadow, verify

REVISION = "3ec57ddf8ff5c387bf60e09feab948057a5c4d05"


def replay(repo, by_question=False, holdout=False):
    events = []
    rules = {}
    for path in ("evaluation/modeldata-training-and-testing.csv", "validation/model-validation-data.csv"):
        name = path.split("/")[0]
        if not by_question:
            rules[name] = {}
        rows = csv.DictReader(git(repo, "show", REVISION + ":" + path).decode().splitlines())
        for i, row in enumerate(rows):
            if row["className"] not in ("u", "nu"):
                raise ValueError("Unknown label")
            key = name
            if by_question:
                key += "-question" if float(row["QuestionRatio"]) > 0 else "-other"
                rules[key] = {}
            events.append({"rule": key, "id": f"{name}-{i}", "useful": row["className"] == "u"})
    if holdout:
        groups = {"question": {}, "other": {}}
        for event in events:
            event["rule"] = event["rule"].split("-")[-1]
        train = [e for e in events if e["id"].startswith("evaluation-")]
        test = [e for e in events if e["id"].startswith("validation-")]
        report = shadow(groups, train, test)
        return {"revision": REVISION, **report, "verification": verify(report, groups, train, test)}
    return {"revision": REVISION, "metrics": propose(rules, events)["metrics"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--by-question", action="store_true")
    parser.add_argument("--holdout", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.repo, args.by_question or args.holdout, args.holdout), indent=2))
