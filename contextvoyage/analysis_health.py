"""Revision coverage and parser health are independent, scoped observations."""

from collections import defaultdict
import re

from contextvoyage import change_evidence
from contextvoyage.test_selection import CODE

CONTRACTS = frozenset(
    {
        "defines_operation",
        "declares_rpc",
        "declares_avro",
        "declares_field",
        "declares_type",
        "declared_publish",
        "declared_consume",
        "declared_call",
        "declared_read",
        "declared_write",
        "implements",
        "supports",
        "blocks",
        "defines_table",
        "defines_column",
        "maps_table",
        "reads_table",
        "writes_table",
        "declares_job",
        "declares_step",
        "declared_export",
        "declared_import",
        "schedules",
    }
)


def contract_paths(db):
    marks = ",".join("?" * len(CONTRACTS))
    return db.execute(f"SELECT DISTINCT path FROM edges WHERE rel IN ({marks})", tuple(CONTRACTS))


def coverage_kind(source, contract):
    return "source" if source else "contract_only" if contract else "metadata_only"


def health(kind, errors):
    if errors:
        return "degraded"
    return "ok" if kind in ("source", "contract_only") else "unknown"


METADATA_REASON = "Metadata only. Check skipped languages, repository selection and contract declarations."

SAMPLES = 8


def worker(revision, files, errors, kind=None):
    """A fallback summary contains no paths, source, or raw parser diagnostics."""
    return dict(
        revision=revision,
        origin="worker",
        files=files,
        parse_errors=errors if files else None,
        coverage=kind,
        status=health(kind, errors) if files else "unknown",
        examples=[],
        reason=METADATA_REASON
        if kind == "metadata_only"
        else "Worker totals only. File details are unavailable on this query host.",
    )


def measure(db, revisions):
    """Read through the visible files view. Never ascribe one commit's errors to another."""
    if not db or not revisions:
        return {}
    counts = dict()
    details = defaultdict(list)
    full_root = "." in revisions and len(revisions) == 1
    folder = "'.'" if full_root else "substr(path,1,instr(path,'/')-1)"
    code = " OR ".join(f"path GLOB '*{suffix}'" for suffix in CODE)
    for name, total, errors, sources in db.execute(
        f"""SELECT {folder}, count(*), sum(error IS NOT NULL), sum({code}) FROM files
            WHERE path NOT GLOB '@*' GROUP BY 1"""
    ):
        if name in revisions:
            counts[name] = (total, errors, sources)
    contracts = set()
    if any(not sources for _, _, sources in counts.values()):
        contracts = {"." if full_root else path.partition("/")[0] for (path,) in contract_paths(db)}
    if any(errors for _, errors, _ in counts.values()):
        for name, path, digest, error in db.execute(
            f"""SELECT {folder},path,digest,error FROM files WHERE error IS NOT NULL
                AND path NOT GLOB '@*' ORDER BY path"""
        ):
            if name not in revisions or len(details[name]) >= SAMPLES:
                continue
            line = re.search(r"\bat line (\d{1,8})", error)
            details[name].append(dict(path=path, digest=digest, line=int(line[1]) if line else None))
    result = {}
    for name, revision in revisions.items():
        total, errors, sources = counts.get(name, (0, 0, 0))
        if not revision or not total:
            continue
        kind = coverage_kind(sources, name in contracts)
        result[name] = dict(
            coverage=kind,
            code_files=sources,
            reason=METADATA_REASON if kind == "metadata_only" else None,
            revision=revision,
            origin="graph",
            status=health(kind, errors),
            files=total,
            parse_errors=errors,
            examples=details[name],
            truncated=errors > len(details[name]),
        )
    return result


def resolve(revision, graph=None, last_job=None):
    if revision:
        for report in (graph, last_job):
            if report and report["revision"] == revision and report.get("origin"):
                return report
    return dict(
        revision=revision,
        status="unknown",
        files=None,
        parse_errors=None,
        examples=[],
        origin=None,
        reason=(
            "No visible file facts for this revision." if revision else "No applied revision to inspect."
        ),
    )


def summarize(rows):
    """Missing and stale describe publication. Degraded and unknown describe applied revisions."""
    rows = list(rows)
    issues = [
        dict(name=r["name"], revision=r.get("revision"), status=r["status"], analysis=r["analysis"])
        for r in rows
        if not r.get("revision") or r["status"] != "indexed" or r["analysis"]["status"] != "ok"
    ]
    return dict(
        indexed=sum(bool(r.get("revision")) for r in rows),
        missing=sum(not r.get("revision") for r in rows),
        stale=sum(r["status"] in ("stale", "pending", "rejected", "revision_mismatch") for r in rows),
        degraded=sum(r["analysis"]["status"] == "degraded" for r in rows),
        unknown=sum(bool(r.get("revision")) and r["analysis"]["status"] == "unknown" for r in rows),
        issues=issues[:50],
        truncated=len(issues) > 50,
    )


def coverage_gaps(summary):
    return [
        gap
        for count, gap in (
            ("missing", "missing_repositories"),
            ("stale", "stale_repositories"),
            ("degraded", "degraded_repositories"),
            ("unknown", "repository_health_unknown"),
        )
        if summary.get(count)
    ]


def coverage(db):
    """Attach a bounded explanation to maps and reviews, including visible absent registrations."""
    from contextvoyage.dashboard_views import freshness

    bound = db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='org_registered'").fetchone()
    shared = db.execute(
        "SELECT 1 FROM metadata WHERE key IN ('hub_manifest','organization_worker','shards')"
    ).fetchone()
    if not bound and not shared:
        return None
    applied = {row["name"]: row for row in freshness(db)["repositories"]}
    if bound:
        for (name,) in db.execute("SELECT name FROM org_registered"):
            applied.setdefault(name, dict(name=name, status="missing", revision=None, analysis=resolve(None)))
    if change_evidence.restricted(db):
        names = {p.rstrip("/") for (p,) in db.execute("SELECT prefix FROM permitted") if p.count("/") == 1}
        applied = {n: r for n, r in applied.items() if n in names}
    return summarize(applied[k] for k in sorted(applied))
