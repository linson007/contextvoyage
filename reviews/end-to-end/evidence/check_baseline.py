"""Check a fresh journey JSON file. Use --expect-fixed during remediation."""

import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("record", type=Path)
parser.add_argument("--expect-fixed", action="store_true")
args = parser.parse_args()
report = json.loads(args.record.read_text())
for key in ("matched", "three"):
    row = report[key]
    assert row["summary_state"] == "REVIEW" and not row["gaps"] and not row["summary_gaps"], key
for key in ("two", "diverged", "unlisted", "edited", "refreshed"):
    row = report[key]
    gap = "baseline_differences"
    assert gap in row["gaps"], key
    assert (gap in row["summary_gaps"]) == args.expect_fixed, key
    assert (gap in row["limitations"]) == args.expect_fixed, key
    if args.expect_fixed:
        assert set(row["summary_gaps"]) == set(row["gaps"]), key
        assert row["summary_state"] == "UNKNOWN", key
    elif key in ("two", "diverged", "unlisted"):
        assert row["summary_state"] == "REVIEW", key
print(
    "Consistent summaries verified"
    if args.expect_fixed
    else "H1 reproduced with two matching controls and five mismatches"
)
