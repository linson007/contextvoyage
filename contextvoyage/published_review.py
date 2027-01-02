"""Short-lived, source-free release evidence. No network client or proposal upload."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from contextvoyage import evidence, graph, json_util

FORMAT = "contextvoyage-published-v1"
MAX_BYTES = 1024 * 1024
DASHBOARD_BYTES = 32 * 1024
TTL = timedelta(minutes=15)
DIGEST = re.compile(r"[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
REPOSITORY = re.compile(r"[A-Za-z0-9_][\w.-]{0,99}")


def require(condition):
    if not condition:
        raise ValueError(
            "Invalid or unavailable published evidence. Check the grant and download a fresh copy."
        )


def label(value, length=512, *, empty=False):
    require(isinstance(value, str) and value.isprintable() and len(value) <= length and (empty or value))
    return value


def instant(value):
    date = datetime.fromisoformat(label(value, 64).replace("Z", "+00:00"))
    require(date.tzinfo is not None)
    return date


def relative(path, allowed):
    parts = label(path).split("/")
    require(
        len(parts) > 1
        and parts[0] in allowed
        and not {"", ".", ".."}.intersection(parts)
        and "\\" not in path
    )
    return path


def keys(row, expected):
    require(isinstance(row, dict) and row.keys() == set(expected.split()))


def validate(data, now):
    """Validate the exact protocol on both sides, including every path's grant."""
    keys(
        data,
        "format issuer version environment generation synced captured expires repositories paths groups gaps",
    )
    require(data["format"] == FORMAT and type(data["version"]) is int and 0 < data["version"] < 2**53)
    require(re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?", label(data["issuer"])))
    label(data["environment"], empty=True)
    label(data["generation"], 256)
    synced, captured, expires = (instant(data[k]) for k in ("synced", "captured", "expires"))
    require(synced <= captured <= now and captured < expires <= captured + TTL)
    repos = data["repositories"]
    require(isinstance(repos, dict) and 1 <= len(repos) <= 10000)
    for name, item in repos.items():
        keys(item, "revision publication")
        require(REPOSITORY.fullmatch(name))
        require(REVISION.fullmatch(label(item["revision"])) and DIGEST.fullmatch(label(item["publication"])))
    paths = data["paths"]
    require(isinstance(paths, dict) and 1 <= len(paths) <= 100)
    for path, digest in paths.items():
        relative(path, repos)
        require(DIGEST.fullmatch(label(digest)))
    require(len({p.partition("/")[0] for p in paths}) == 1)
    require(isinstance(data["gaps"], list) and len(data["gaps"]) <= 100)
    for gap in data["gaps"]:
        require(re.fullmatch(r"[a-z0-9_]+", label(gap, 80)))
    groups = data["groups"]
    require(isinstance(groups, list) and len(groups) <= 200)
    for group in groups:
        keys(group, "service owners citations")
        label(group["service"])
        require(isinstance(group["owners"], list) and len(group["owners"]) <= 100)
        for owner in group["owners"]:
            label(owner)
        require(isinstance(group["citations"], list) and 1 <= len(group["citations"]) <= 200)
        for site in group["citations"]:
            keys(site, "path line digest relation")
            relative(site["path"], repos)
            require(type(site["line"]) is int and 0 < site["line"] < 2**31)
            require(DIGEST.fullmatch(label(site["digest"])))
            require(re.fullmatch(r"[a-zA-Z0-9_]+", label(site["relation"], 100)))
    return now < expires


def export(db, plan, repos, summary, issuer, request):
    """Issue only the registered path set from the caller's already restricted read transaction."""
    from contextvoyage import change_evidence, governance

    if not issuer or not change_evidence.restricted(db) or plan["change"] not in repos:
        raise PermissionError
    keys(request, "version generation")
    generation = evidence.token(db)
    require(
        generation
        and type(request["version"]) is int
        and request["version"] == plan["version"]
        and request["generation"] == generation
    )
    now = datetime.now(timezone.utc)
    synced = instant(summary["synced"])
    age = (now - synced).total_seconds()
    require(0 <= age < plan["max_sync_age_seconds"])
    expires = now + timedelta(seconds=min(TTL.total_seconds(), plan["max_sync_age_seconds"] - age))
    published = governance.bundles(db, plan)
    applied = {r["name"]: r for r in summary["repositories"]}
    repositories = {}
    for name, item in repos.items():
        row = applied.get(name, {})
        require(
            row.get("status") == "indexed"
            and not row.get("uncertain")
            and row.get("revision") == item["revision"]
            and name in published
        )
        repositories[name] = dict(revision=item["revision"], publication=published[name])
    paths = {}
    for path in plan["paths"]:
        row = db.execute("SELECT digest FROM files WHERE path=? AND error IS NULL", (path,)).fetchone()
        require(row)
        paths[path] = row[0]
    impact = graph.run(db, "impact_summary", paths=sorted(paths), limit=200)
    require(impact["snapshot_info"]["generation"] == generation)
    gaps = list(impact["analysis"]["warnings"])
    if impact["next_offset"] is not None:
        gaps.append("more_services")
    groups = []
    for group in impact["groups"]:
        sites = {}
        for fact in group["evidence"]:
            # No symbols, chain, excerpts, proposal data, or unscoped metadata.
            key = fact["path"], fact["line"], fact["digest"], fact["relation"]
            sites[key] = dict(zip(("path", "line", "digest", "relation"), key))
        if group.get("citations", {}).get("omitted"):
            gaps.append("sampled_citations")
        groups.append(dict(service=group["service"], owners=group["owners"], citations=list(sites.values())))
    data = dict(
        format=FORMAT,
        issuer=issuer,
        version=plan["version"],
        environment=plan["environment"],
        generation=generation,
        synced=summary["synced"],
        captured=now.isoformat(),
        expires=expires.isoformat(),
        repositories=repositories,
        paths=paths,
        groups=groups,
        gaps=sorted(set(gaps)),
    )
    require(validate(data, datetime.now(timezone.utc)))
    body = json.dumps(data, sort_keys=True, indent=2) + "\n"
    require(len(body) <= MAX_BYTES)
    return dict(document=body, sha256=hashlib.sha256(body.encode()).hexdigest(), expires=data["expires"])


def dashboard_input(value):
    """Only accept inline bytes. No path lookup or network access from a dashboard request."""
    keys(value, "body sha256")
    encoded = value["body"]
    require(isinstance(encoded, str) and 0 < len(encoded) <= 4 * ((DASHBOARD_BYTES + 2) // 3))
    try:
        content = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        raise ValueError("Choose an unmodified JSON download from the portal.") from exc
    require(0 < len(content) <= DASHBOARD_BYTES)
    return content, value["sha256"]


def read(path, digest):
    """The expected checksum must come independently from the authenticated portal."""
    require(isinstance(digest, str) and DIGEST.fullmatch(digest))
    if isinstance(path, bytes):
        raw = path
    else:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Choose a regular published evidence file up to 1 MiB.")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Published evidence checksum mismatch. Verify the independent portal value.")
    try:
        data = json.loads(raw.decode("utf8"), object_pairs_hook=json_util.unique)
        valid = validate(data, datetime.now(timezone.utc))
    except (RecursionError, TypeError, OverflowError, ValueError) as exc:
        raise ValueError("Invalid published evidence. Download a new copy from the portal.") from exc
    return data if valid else None


def attach(result, source, base, artifact, digest):
    """Keep the offline witnesses separate. Never add an export to a private graph."""
    from contextvoyage import worktrees

    data = read(artifact, digest)
    local = result["consumer_comparison"]
    side = dict(
        mode=result["mode"],
        paths=result["paths"],
        base_revisions=result["base_revisions"],
        current_consumers=local["current_count"],
        partial="current" in local["incomplete_sides"],
        deleted=result["deleted_paths"],
        added=result["added_paths"],
    )
    comparison = dict(
        offline=True,
        checked_at=datetime.now(timezone.utc).isoformat(),
        local_proposal=side,
        published=None,
        status="expired",
    )
    result["published_comparison"] = comparison
    if data is None:
        result["gaps"].append("published_evidence_expired")
        return
    comparison["published"] = data
    # A matching commit proves the base for the registered files. It says nothing
    # about other paths included only in the private selection.
    side["additional_paths"] = sorted(set(result["paths"]) - data["paths"].keys())
    if side["additional_paths"]:
        result["gaps"].append("published_scope_differs")
    name = next(iter(data["paths"])).partition("/")[0]
    checkout = worktrees.load(source).get(name, {})
    if checkout.get("active") != name or not set(data["paths"]).issubset(result["paths"]):
        state = "unmapped"
    elif result["base_revisions"].get(name) != data["repositories"][name]["revision"]:
        state = "different_base"
    elif any(base.get(path) != (fingerprint, None) for path, fingerprint in data["paths"].items()):
        state = "different_files"
    else:
        state = "matched_base"
    comparison["status"] = state
    if state != "matched_base":
        result["gaps"].append("published_" + state)
    if data["gaps"]:
        result["gaps"].append("published_evidence_partial")
    # A snapshot is never a live entitlement or a receipt of release approval.
    for info in (result["snapshot_info"], result["impact"]["snapshot_info"]):
        if "offline_published_snapshot" not in info["limitations"]:
            info["limitations"].append("offline_published_snapshot")


def markdown(comparison):
    from contextvoyage.pr_report import code

    yield ""
    yield "## Published callers and local proposal"
    yield ""
    yield "Offline snapshot · verify current access and revisions in the portal. Keep the two lists separate."
    data = comparison["published"]
    if data is None:
        yield "Published evidence expired. Only the local review is available."
    else:
        yield f"Published · {code(data['issuer'])} · {code(data['environment'] or 'default')} · policy {data['version']}"
        yield f"Captured {code(data['captured'])} · expires {code(data['expires'])} · generation {code(data['generation'])}"
        yield f"Base check · {code(comparison['status'])}"
        yield "Published paths · " + ", ".join(code(path, 512) for path in data["paths"])
        if comparison["status"] != "matched_base":
            yield "The published snapshot cannot be matched to this proposal. Verify the checkout and Git base."
        if data["gaps"]:
            yield "Published evidence is limited · " + ", ".join(code(gap) for gap in data["gaps"])
        yield f"Published services shown · {len(data['groups'])} within the granted snapshot"
        for group in data["groups"]:
            owners = ", ".join(code(owner) for owner in group["owners"]) or "owner unknown"
            yield f"- {code(group['service'])} · {owners}"
            for site in group["citations"]:
                revision = data["repositories"][site["path"].partition("/")[0]]["revision"]
                yield f"  - {code(site['path'] + ':' + str(site['line']), 540)} · {code(site['relation'])} · {code(revision)}"
    local = comparison["local_proposal"]
    if local.get("additional_paths"):
        yield "Additional paths in the local proposal only · " + ", ".join(
            code(path, 512) for path in local["additional_paths"]
        )
        yield "The selected paths differ. Verify the additional files separately."
    current = local["current_consumers"]
    count = "unavailable" if current is None else str(current)
    yield f"Local proposal · {local['mode']} · current visible consumers {count}" + (
        " · partial" if local["partial"] else ""
    )
    yield ""
