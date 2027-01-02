"""Check a team's private pilot observations against its own objectives. No deployment actions."""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from client_pilot import load, require

LIMITS = (
    "min_clients",
    "min_requests",
    "max_p95_ms",
    "max_freshness_s",
    "max_restore_s",
    "max_data_loss_s",
    "max_timeouts",
)
MEASURES = ("clients", "requests", "p95_ms", "freshness_s", "restore_s", "data_loss_s", "timeouts")
COUNTS = ("decisions", "logged", "withheld_without_log", "unexplained", "unauthorized", "wrong_denials")
DRILLS = (
    "release_verified",
    "failed_publication_preserved_prior",
    "stale_replica_rejected",
    "key_rotation_verified",
    "revocation_verified",
    "audit_failure_withheld",
    "every_decision_reconciled",
    "representative_load_during_refresh",
    "independent_restore_verified",
    "private_edits_stayed_local",
    "local_review_verified",
    "service_owner_reviewed",
)
OFFLINE = (
    "approved_fields_and_retention",
    "digest_verified",
    "expired_copy_rejected",
    "old_pin_rejected",
    "revoked_reader_denied_new_copy",
    "publication_and_local_separate",
    "commerce_two_one_zero_verified",
)
ONLINE = ("downloads_disabled", "online_scoped_review_verified")


def template():
    return dict.fromkeys(("downloads", "immediate_withdrawal", *LIMITS))


def numbers(data, keys, positive=()):
    for k in keys:
        require(type(data[k]) is int and int(k in positive) <= data[k] <= 10**12, f"Check {k}")


def prepare(plan):
    require(isinstance(plan, dict) and plan.keys() == template().keys(), "Use the original plan fields")
    require(
        type(plan["downloads"]) is bool and type(plan["immediate_withdrawal"]) is bool,
        "Choose the download and withdrawal policy before the pilot",
    )
    require(
        not (plan["immediate_withdrawal"] and plan["downloads"]),
        "Offline copies cannot be recalled. Choose downloads off for immediate withdrawal.",
    )
    numbers(plan, LIMITS, ("min_clients", "min_requests", "max_p95_ms", "max_restore_s"))
    require(
        plan["min_requests"] >= plan["min_clients"], "Include every concurrent client in the request count"
    )
    digest = sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    extra = OFFLINE if plan["downloads"] else ONLINE
    return dict(plan_sha256=digest, **dict.fromkeys((*MEASURES, *COUNTS, *DRILLS, *extra)))


def assess(plan, observed):
    expected = prepare(plan)
    require(
        isinstance(observed, dict)
        and observed.keys() == expected.keys()
        and observed["plan_sha256"] == expected["plan_sha256"],
        "Use the unmodified plan and the corresponding observations",
    )
    numbers(observed, (*MEASURES, *COUNTS), ("requests", "clients", "p95_ms", "restore_s"))
    require(observed["clients"] <= observed["requests"], "Check concurrent client count")
    require(observed["timeouts"] < observed["requests"], "Check the request sample before reporting p95")
    checks = DRILLS + (OFFLINE if plan["downloads"] else ONLINE)
    require(all(type(observed[k]) is bool for k in checks), "Record every drill outcome as true or false")
    failed = [k for k in checks if not observed[k]]
    for k, objective in zip(MEASURES, LIMITS, strict=True):
        measured, limit = observed[k], plan[objective]
        missed = measured < limit if objective.startswith("min_") else measured > limit
        if missed:
            failed.append(objective)
    failed.extend(k for k in ("unexplained", "unauthorized", "wrong_denials") if observed[k])
    if observed["logged"] + observed["withheld_without_log"] != observed["decisions"]:
        failed.append("request_count")
    if observed["decisions"] < observed["requests"] - observed["timeouts"]:
        failed.append("missing_read_decisions")
    if not observed["withheld_without_log"]:
        failed.append("missing_audit_outage_control")
    if not observed["logged"]:
        failed.append("missing_audited_requests")
    return {
        "mode": "offline_pilot" if plan["downloads"] else "online_only",
        "checks_met": not failed,
        "failed": failed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--template", action="store_true")
    choice.add_argument("--prepare", type=Path, metavar="PLAN")
    choice.add_argument("--check", nargs=2, type=Path, metavar=("PLAN", "OBSERVATIONS"))
    args = parser.parse_args()
    try:
        if args.template:
            answer = template()
        elif args.prepare:
            answer = prepare(load(args.prepare))
        else:
            answer = assess(*(load(path) for path in args.check))
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        parser.error("Could not open the private worksheet")
    print(json.dumps(answer, indent=2))
    if answer.get("checks_met") is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
