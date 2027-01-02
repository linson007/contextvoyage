"""A bounded, source-free projection of exact topic sites for online comparison.

Both sides validate the wire format. A tag allows equality tests within one
authorized generation. It is not a secret and does not anonymize topic names.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from contextvoyage import change_evidence, evidence
from contextvoyage.published_review import DIGEST, REPOSITORY, REVISION, instant, keys, label, relative

FORMAT = "contextvoyage-topics-v1"
SCOPE = "contextvoyage:topics"
MAX_SITES = 2000
MAX_BYTES = 1024 * 1024


def require(condition):
    if not condition:
        raise ValueError("Topic snapshot unavailable")


def tag(generation, target):
    require(label(target).startswith("topic:") and target[6:].strip())
    return hashlib.sha256((generation + "\0" + target).encode()).hexdigest()


def validate(data, now):
    keys(data, "format version environment generation synced valid_until repositories sites")
    require(data["format"] == FORMAT and type(data["version"]) is int and 0 < data["version"] < 2**53)
    label(data["environment"], empty=True)
    generation = label(data["generation"], 256)
    require(generation.startswith(change_evidence.HUB_ANALYSIS))
    require(DIGEST.fullmatch(generation.removeprefix(change_evidence.HUB_ANALYSIS)))
    require(instant(data["synced"]) <= now < instant(data["valid_until"]))
    repos = data["repositories"]
    require(isinstance(repos, dict) and 1 <= len(repos) <= 10000)
    for name, item in repos.items():
        keys(item, "revision publication")
        require(REPOSITORY.fullmatch(name))
        require(REVISION.fullmatch(label(item["revision"])) and DIGEST.fullmatch(label(item["publication"])))
    sites = data["sites"]
    require(isinstance(sites, list) and len(sites) <= MAX_SITES)
    digests = {}
    unique = set()
    for site in sites:
        keys(site, "path line relation tag digest")
        path = relative(site["path"], repos)
        require(type(site["line"]) is int and 0 < site["line"] < 2**31)
        require(site["relation"] in ("publishes", "consumes"))
        require(DIGEST.fullmatch(label(site["tag"])) and DIGEST.fullmatch(label(site["digest"])))
        require(digests.setdefault(path, site["digest"]) == site["digest"])
        unique.add((path, site["line"], site["relation"], site["tag"]))
    require(len(unique) == len(sites))


def project(db, plan, repos, summary):
    """Read only the caller's restricted transaction on a synchronized, pinned hub graph."""
    from contextvoyage import governance

    if not change_evidence.restricted(db) or plan["change"] not in repos:
        raise PermissionError
    require(summary["mode"] == "hub" and summary["environment"] == plan["environment"])
    synced = instant(summary["synced"])
    deadline = synced + timedelta(seconds=plan["max_sync_age_seconds"])
    published = governance.bundles(db, plan)
    applied = {r["name"]: r for r in summary["repositories"]}
    generation = evidence.token(db)
    require(generation and synced <= datetime.now(timezone.utc) < deadline)
    repositories = {}
    for name, pin in repos.items():
        row = applied.get(name, {})
        require(
            row.get("status") == "indexed"
            and not row.get("uncertain")
            and row.get("revision") == pin["revision"]
            and name in published
        )
        repositories[name] = dict(revision=pin["revision"], publication=published[name])
    require(not db.execute("SELECT 1 FROM files WHERE error IS NOT NULL LIMIT 1").fetchone())
    # Never send a prefix of the projection. A missing file, unresolved name
    # or limit hit invalidates all joins, including negative results.
    sites = []
    for path, line, role, target, digest in db.execute(
        """SELECT DISTINCT e.path,e.line,e.rel,e.dst,f.digest
        FROM edges e LEFT JOIN files f ON f.path=e.path WHERE e.rel IN ('publishes','consumes')
        ORDER BY 1,2,3,4 LIMIT ?""",
        (MAX_SITES + 1,),
    ):
        sites.append(dict(path=path, line=line, relation=role, tag=tag(generation, target), digest=digest))
    data = dict(
        format=FORMAT,
        version=plan["version"],
        environment=plan["environment"],
        generation=generation,
        synced=summary["synced"],
        valid_until=deadline.isoformat(),
        repositories=repositories,
        sites=sites,
    )
    validate(data, datetime.now(timezone.utc))
    require(len(json.dumps(data)) <= MAX_BYTES)
    return data
