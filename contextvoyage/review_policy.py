"""Propose reversible review suppressions from explicit human labels. No policy writes."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from contextvoyage.json_util import unique


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def interval(labels):
    """Wilson score interval at 95 percent confidence."""
    n = len(labels)
    if not n:
        return None
    p = sum(labels) / n
    z = 1.96
    mid = p + z * z / (2 * n)
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return [max(0, (mid - half) / (1 + z * z / n)), min(1, (mid + half) / (1 + z * z / n))]


def propose(rules, events):
    grouped = defaultdict(list)
    seen = set()
    for event in events:
        key = event["id"]
        name = event["rule"]
        if not isinstance(key, str) or not key.strip() or key in seen or name not in rules:
            raise ValueError("Expected unique comments and known rules")
        seen.add(key)
        grouped[name].append(event)
    report = {}
    proposed = dict(rules)
    for name, rule in rules.items():
        metrics = {}
        for field in ("useful", "correct", "resolved"):
            votes = [e[field] for e in grouped[name] if field in e]
            if any(type(v) is not bool for v in votes):
                raise ValueError("Supply explicit boolean feedback")
            metrics[field] = {"votes": len(votes), "positive": sum(votes), "interval": interval(votes)}
        metrics["observations"] = len(grouped[name])
        metrics["unrated"] = len(grouped[name]) - metrics["useful"]["votes"]
        useful = metrics["useful"]
        # Even if every missing rating were positive, the upper bound must stay below half.
        conservative = interval([e.get("useful", True) for e in grouped[name]])
        metrics["optimistic_usefulness_interval"] = conservative
        if useful["votes"] >= 10 and conservative[1] < 0.5 and not rule.get("suppress"):
            proposed[name] = {**rule, "suppress": True}
        report[name] = metrics
    return {
        "approval_required": True,
        "current": digest(rules),
        "proposed": digest(proposed),
        "metrics": report,
        "rules": proposed,
        "rollback": rules,
    }


def shadow(rules, events, holdout):
    """Replay a frozen proposal without letting held-out rows influence the decision."""
    proposal = propose(rules, events)
    if {row["id"] for row in events}.intersection(row["id"] for row in holdout):
        raise ValueError("Feedback and holdout must be disjoint")
    # Reuse the same validation and label definitions, ignoring holdout proposals.
    metrics = propose(rules, holdout)["metrics"]
    suppressed = [
        key for key in rules if not rules[key].get("suppress") and proposal["rules"][key].get("suppress")
    ]
    affected = [metrics[k] for k in suppressed]
    proposal["feedback_sha256"] = digest(sorted(events, key=lambda row: row["id"]))
    proposal["holdout_sha256"] = digest(sorted(holdout, key=lambda row: row["id"]))
    proposal["shadow"] = {
        "observations": len(holdout),
        "additional_hidden": sum(m["observations"] for m in affected),
        "useful_hidden": sum(m["useful"]["positive"] for m in affected),
        "unrated_hidden": sum(m["unrated"] for m in affected),
        "no_coverage": sorted(k for k in suppressed if not metrics[k]["observations"]),
        "metrics": metrics,
    }
    return proposal


def verify(frozen, rules, events, holdout):
    """Recompute the entire proposal and assess new suppressions without writing rules."""
    expected = shadow(rules, events, holdout)
    if digest(frozen) != digest(expected):
        raise ValueError("Proposal or evidence changed. Regenerate before review.")
    blockers = {}
    for name, metrics in expected["shadow"]["metrics"].items():
        if rules[name].get("suppress") or not expected["rules"][name].get("suppress"):
            continue
        reasons = []
        if metrics["useful"]["votes"] < 10:
            reasons.append("insufficient_ratings")
        if metrics["unrated"]:
            reasons.append("missing_ratings")
        if metrics["useful"]["positive"]:
            reasons.append("useful_hidden")
        if reasons:
            blockers[name] = reasons
    return {
        "approval_required": True,
        "proposal_sha256": digest(expected),
        "status": "blocked"
        if blockers
        else "review_required"
        if expected["current"] != expected["proposed"]
        else "unchanged",
        "blockers": blockers,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rules", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("--holdout", type=Path)
    parser.add_argument("--verify", type=Path, help="Compare a saved shadow report with fresh evidence")
    args = parser.parse_args()
    if args.verify and not args.holdout:
        parser.error("--verify requires --holdout")

    def read(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique)

    rules, events = read(args.rules), read(args.events)
    if args.verify:
        result = verify(read(args.verify), rules, events, read(args.holdout))
    else:
        result = shadow(rules, events, read(args.holdout)) if args.holdout else propose(rules, events)
    print(json.dumps(result, indent=2))
    if result.get("status") == "blocked":
        raise SystemExit(1)
