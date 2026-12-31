"""Summarize names on visible client calls with no indexed provider."""

import json
from collections import Counter, defaultdict

from contextvoyage.assessment import UnindexedService
from contextvoyage.test_selection import exclude_from_package, is_support, java_tests
from contextvoyage.values import CLIENT_KEY


def name_key(name):
    return name.lower().replace("_", "-")


def targets(db, catalog) -> list[UnindexedService]:
    """Count distinct call sites for service names inferred from client syntax."""
    sites = defaultdict(set)
    annotated = None
    for path, symbol, role, node, line in db.execute(
        """SELECT b.path,b.symbol,b.role,b.node,b.line FROM bindings b
           WHERE b.role GLOB 'svc_*' AND b.role IN ('svc_endpoint_use','svc_endpoint_route','svc_url')
           AND NOT EXISTS (
               SELECT 1 FROM edges c JOIN edges h ON h.src=c.dst AND h.rel='http_handler'
               WHERE c.src=b.node AND c.path=b.path AND c.line=b.line AND c.rel='http_client'
           )"""
    ):
        if annotated is None:
            annotated = java_tests(db)
        if exclude_from_package(path, annotated) or is_support(path):
            continue
        parts = json.loads(symbol)
        if role == "svc_url":
            match = CLIENT_KEY.fullmatch(parts[1].removesuffix(".*"))
            name = match[1] if match else ""
        elif role == "svc_endpoint_use":
            name = parts[1] or parts[3]
        else:
            name = parts[1]
        if name:
            sites[name].add((path, node, line))
    if not sites:
        return []

    known = {name_key(name) for name in catalog.claims()}
    known.update(
        name_key(name)
        for (path,) in db.execute("SELECT path FROM files WHERE path NOT GLOB '@*'")
        for name in (catalog.service(path), catalog.root(path).rstrip("/").rpartition("/")[2])
        if name
    )

    return sorted(
        (
            {
                "name": name,
                "calls": len(rows),
                "callers": dict(sorted(Counter(catalog.root(path) for path, _, _ in rows).items())),
            }
            for name, rows in sites.items()
            if name_key(name) not in known
        ),
        key=lambda row: (-row["calls"], row["name"]),
    )
