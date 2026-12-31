"""Facts shared by impact readers. Policy and access decisions stay with the caller."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal, TypedDict

from contextvoyage import analysis_health


class Assessment(TypedDict):
    generation: str | None
    traversal_complete: bool
    evidence: Literal["limited", "visible_index_only"]
    indexed_at: str | None
    working_tree: Literal["unchecked", "selected_files_checked", "changed_or_unavailable", "staged_only"]
    compiler_gaps: int
    enabled_compilers: list[str]
    warnings: list[str]


class UnindexedService(TypedDict):
    name: str
    calls: int
    callers: dict[str, int]


class UnresolvedCalls(TypedDict):
    total: int
    services: int
    not_indexed: list[UnindexedService]


class ImpactFacts(TypedDict):
    complete: bool
    search_incomplete: list[str]
    parse_errors: dict[str, int]
    unresolved_calls: UnresolvedCalls
    totals: dict[str, int]
    group_by: str
    groups: list[dict[str, Any]]
    own_service_evidence: list[dict[str, Any]]
    next_offset: int | None
    scope: str


class ImpactOptions(ImpactFacts, total=False):
    repository_coverage: dict[str, Any]
    own_citations: dict[str, int]
    selected_consumers: list[dict[str, Any]]
    unresolved_events: bool
    unresolved_batch: bool
    snapshot_info: dict[str, Any]
    removed_contracts: list[dict[str, Any]]
    tests: dict[str, Any]
    status: str
    seeds: int
    omitted_seeds: int
    unknown_nodes: list[str]
    unknown_paths: list[str]
    changed_services: list[str]
    changed_owners: list[str]


class ImpactResult(ImpactOptions):
    analysis: Assessment


class ReviewOptions(TypedDict, total=False):
    workspace_coverage: dict[str, Any]
    policy: dict[str, Any]
    effective_routes: list[dict[str, Any]]
    consumer_comparison: dict[str, Any]
    changes: list[dict[str, Any]]
    repository_coverage: dict[str, Any]
    summary: dict[str, Any]
    snapshot_info: dict[str, Any]
    snapshot: dict[str, Any]
    baseline: dict[str, Any]


class ReviewReport(ReviewOptions):
    removed_contracts: list[dict[str, Any]]
    product: str
    advisory: bool
    paths: list[str]
    gaps: list[str]
    impact: ImpactResult
    publication: dict[str, Any] | None
    skipped: dict[str, Any] | None


def assess(
    result: Mapping[str, Any],
    indexed: str | None,
    compilers: list[str],
    gaps: int,
    generation: str | None = None,
) -> Assessment:
    warnings = list(result["search_incomplete"])
    warnings.extend(analysis_health.coverage_gaps(result.get("repository_coverage", {})))
    if result["parse_errors"]["in_scope"]:
        warnings.append("parse_errors")
    if result["parse_errors"]["elsewhere"]:
        warnings.append("other_parse_errors")
    if result["unresolved_calls"]["total"] or result["unresolved_calls"].get("not_indexed"):
        warnings.append("unresolved_calls")
    if result.get("unresolved_events"):
        warnings.append("unresolved_events")
    if result.get("unresolved_batch"):
        warnings.append("unresolved_batch")
    if gaps:
        warnings.append("compiler_gaps")
    return {
        "generation": generation,
        "traversal_complete": result["complete"],
        "evidence": "limited" if warnings else "visible_index_only",
        "indexed_at": indexed,
        "working_tree": "unchecked",
        "compiler_gaps": gaps,
        "enabled_compilers": compilers,
        "warnings": warnings,
    }


def parse_warning(count: int) -> str:
    noun = "file" if count == 1 else "files"
    return f"{count} visible {noun} could not be parsed. Callers may be missing."
