# 07 · Can someone trust the answer?

**Best supported use** — Start an investigation with a cited dependency, verify the actual source and compare revisions before removing a contract. The most serious observed error is disagreement between the summary and the full report when a shared baseline is supplied.

## Evidence by workflow

| Probe | Observed | What the result supports |
|---|---|---|
| [Seven first answers](evidence/explore.json) | 15/15 required lines shown. One ambiguous result, one found, five matched. | On these labels an ambiguous answer can still contain all lines. Completeness and unique resolution are independent. |
| [Nine paraphrases](evidence/journey.json) | All included the exact test caller. Four routed to caller intent, five to ordinary lookup. | Good resilience for a distinctive name in a very small graph. Try similar symbols and larger fan-out before generalizing. |
| [Ambiguity controls](evidence/abstention.json) | 100 recovered relationships in 100 generated services. Zero wrong pairs, unknown-host links or ambiguous-import links reported. | Useful negative controls for these patterns. Dynamic dispatch and real framework resolution remain separate. |
| [Incident replay](evidence/incidents.json) | 23/23 positives located and classified, 12/12 negative abstentions | Good scenario regression. One quiet false-alarm case is insufficient to estimate production alert rates. |
| [Three contract changes](evidence/agent_review.json) | Four previous witnesses, one current changed-path witness, four teams and one test suggestion. Each old exact contract lost its current link. | Current file impact, old contract links and remaining literal references answer different questions. Inspect `unknown_start` before claiming a complete comparison. |
| [Signed replica](evidence/shared.json) | Old published event reaches Shipping and Warehouse. Granted subset reaches Shipping. Private renamed event reaches neither. | All three traversals reported complete within scope. Correct results can differ without a defect. |
| [Staleness](evidence/journey.json) | Newly added subscriber missing with empty gaps. Changing a cited subscriber adds `working_tree_changed`. Refresh replaces the removed citation and discovers the new one. | Citation verification cannot establish that every new file has been seen. |
| [Review summary](11-hybrid-indexing.md) | Top-level gaps include baseline differences. Summary and snapshot limitations omit them. | A reproducible implementation defect for readers that rely just on summaries. |

## How to interpret a removal

The [paired change](evidence/paired-review.json) deliberately retains subscriber source. Shipping and Warehouse still mention `order.cancelled`, Billing still reads `shop/orders.amount` and Finance still imports the old export. Their links to the original publisher, declaration or writer disappear. An agent that reads only current outgoing links could report “no impact”. The correct action is to list the previous witnesses, specify the changed contract, distinguish surviving references and name unverified runtime behavior. Confirm test execution separately.

## Recommended response rules

1. Always label the snapshot, observation time and visibility. Treat a named generation as scoped to that index. Repeat or restart a read if the expected generation changes.
2. Report missing parsers, disabled compilers, parse errors, paging, unresolved targets and approximate evidence beside the conclusion. Preserve unknown when a side cannot be parsed. Distinguish “zero visible” from “verified absent”.
3. Use the same finalization function for summaries, snapshot limitations and formatted reports. Add the independent [baseline controls](evidence/journey.py) beside the existing team workflow tests.
4. Freeze labels before evaluating changes. Include positive witnesses, plausible distractors, missing data, renames, deletion, reintroduction, fan-out above page size and authorization changes. Record precision and recall separately with numerator, denominator and a confidence interval. Never pool synthetic fixtures and unseen public code into a single accuracy claim.

## Verification still needed

The [historical cross-file set](../../architecture/CODEGRAPH.md#cross-file-challenge) shows a material gap between small fixtures and unseen library questions. Product decisions should use newly held-out services. This review exercised the repository's fixed tests and synthetic replays. New production holdouts remain unmeasured. Reproduce compiler settings, selected files, release pins, parser versions and source retention with each result.
