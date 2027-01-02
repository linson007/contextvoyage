"""Create a blank five-person worksheet or check one locally. Never save individual answers."""

import argparse
import json
from pathlib import Path
from statistics import median

ROLES = ("solo", "teammate", "agent_user", "platform", "reviewer")
CHECKS = ("verified_citation", "understood_scope", "permission_surprise", "needed_help")
FIELDS = (*CHECKS, "seconds", "failed_commands")


def template():
    return {role: dict.fromkeys(FIELDS) for role in ROLES}


def unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Repeated field or role")
    return result


def assess(data):
    if not isinstance(data, dict) or data.keys() != set(ROLES):
        raise ValueError("Supply exactly one observation per role")
    for row in data.values():
        if not isinstance(row, dict) or row.keys() != set(FIELDS):
            raise ValueError("Use only the fields in the template")
        if any(type(row[key]) is not bool for key in CHECKS):
            raise ValueError("Record every yes or no outcome as a JSON boolean")
        if type(row["seconds"]) is not int or row["seconds"] <= 0:
            raise ValueError("Record positive whole seconds for each attempt, including abandoned attempts")
        if type(row["failed_commands"]) is not int or row["failed_commands"] < 0:
            raise ValueError("Record failed commands as a nonnegative integer")
    times = [r["seconds"] for r in data.values() if r["verified_citation"]]
    timely = sum(t <= 300 for t in times)
    scopes = sum(r["understood_scope"] for r in data.values())
    return {
        "participants": len(ROLES),
        "citation_verified": len(times),
        "citation_in_five_minutes": timely,
        "unassisted_in_five_minutes": sum(
            r["verified_citation"] and r["seconds"] <= 300 and not r["needed_help"] for r in data.values()
        ),
        "median_verified_seconds": median(times) if times else None,
        "understood_scope": scopes,
        "permission_surprises": sum(r["permission_surprise"] for r in data.values()),
        "needed_help": sum(r["needed_help"] for r in data.values()),
        "failed_commands": sum(r["failed_commands"] for r in data.values()),
        "onboarding_threshold_met": timely >= 4 and scopes == 5,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group(required=True)
    choices.add_argument("--template", action="store_true")
    choices.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.template:
        result = template()
    else:
        try:
            with args.check.open("rb") as stream:
                body = stream.read(8193)
            if len(body) > 8192:
                raise ValueError("Expected a worksheet up to 8 KiB")
            result = assess(json.loads(body, object_pairs_hook=unique))
        except (OSError, RecursionError, ValueError) as exc:
            parser.error(f"Incomplete or invalid pilot worksheet ({type(exc).__name__})")
    print(json.dumps(result, indent=2))
    if result.get("onboarding_threshold_met") is False:
        raise SystemExit(1)
