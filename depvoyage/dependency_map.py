"""Directional dependency maps derived from the same visible facts as Architecture."""

import json
from collections import defaultdict, deque
from functools import lru_cache
from typing import NamedTuple

from depvoyage import change_evidence, evidence, insights, not_indexed
from depvoyage.services import Catalog

MAX_LINKS = 100000
KINDS = ("api", "grpc", "event", "database", "package", "code")


class Endpoint(NamedTuple):
    repository: str
    service: str
    teams: tuple
    owners: tuple

    def labels(self, level):
        if level == "team":
            return self.teams
        value = getattr(self, level)
        return (value,) if value else ()


def contract_kind(contract):
    return {
        "topic": "event",
        "table": "database",
        "grpc": "grpc",
        "http": "api",
        "service-http": "api",
        "route": "api",
        "scoped-route": "api",
        "operation": "api",
        "graphql": "api",
        "npm": "package",
        "maven": "package",
        "gomod": "package",
        "pypi": "package",
    }.get(contract.partition(":")[0], "code")


def repository_lookup(db, catalog):
    """A checkout can contain many services. Do not split a root checkout by source folder."""
    stats = db.execute("SELECT value FROM metadata WHERE key='checkout_stats'").fetchone()
    active = set(json.loads(stats[0])) if stats else set()
    active.update(p.rstrip("/") or "." for (p,) in db.execute("SELECT prefix FROM revisions"))
    single = catalog.checkout or "." in active
    # Only advertise empty checkouts to a reader with a grant for the whole
    # checkout. Metadata itself is not filtered by the gateway.
    visible = active
    if change_evidence.restricted(db):
        permitted = {p.rstrip("/") for (p,) in db.execute("SELECT prefix FROM permitted")}
        visible = active & permitted

    def repository(path):
        for prefix in catalog.ancestors(path):
            if prefix.rstrip("/") in active:
                return prefix.rstrip("/")
        if single:
            return "."
        if active:
            # Keep loose files available for service analysis without inventing a repository.
            return ""
        return path.partition("/")[0] if "/" in path else "."

    return repository, visible


def collect(db, *, links=True, catalog=None, service_names=None):
    """Join citations at their actual ownership boundaries before projecting them to teams."""
    catalog = catalog or Catalog(db)
    repository, checkouts = repository_lookup(db, catalog)
    files = {}
    endpoints = {}
    errors = 0
    for path, digest, error in db.execute(
        "SELECT path,digest,error FROM files WHERE path NOT GLOB '@*' ORDER BY path"
    ):
        files[path] = digest
        errors += error is not None
        owners, kind = catalog.owners(path)
        # Directory assignments define organizational dependencies. Preserve the
        # actual file reviewers even if the repository's CODEOWNERS uses other IDs.
        assigned = owners
        if kind != "organization_path" and "/" in path:
            assigned = catalog.directory.get(path.partition("/")[0], owners)
        service = catalog.root(path).rstrip("/") or "."
        if service_names is not None and service not in service_names:
            service_names[service] = catalog.component_name(path)
        endpoints[path] = Endpoint(
            repository(path),
            service,
            tuple(sorted(assigned)),
            tuple(sorted(owners)),
        )

    def cite(path, line, relation, contract):
        return dict(
            path=path,
            line=line,
            digest=files[path],
            relation=relation,
            quality=evidence.quality(relation, contract),
        )

    ambiguous = {}

    def pairs():
        sites = {}
        providers, consumers = insights.endpoints(db, catalog, endpoints.get, sites)

        @lru_cache(maxsize=4096)
        def witness(endpoint, contract, provider):
            roles = insights.PROVIDERS if provider else insights.CONSUMERS
            sample = min(
                (s for s in sites[endpoint, contract] if s["relation"] in roles),
                key=lambda s: (s["path"], s["line"], s["relation"]),
            )
            return cite(**sample, contract=contract)

        for contract in sorted(providers.keys() & consumers.keys()):
            targets = sorted(b for b in providers[contract] if b)
            services = {t.service for t in targets}
            if len(services) > 1:
                ambiguous[contract] = len(services)
            for a in sorted(a for a in consumers[contract] if a):
                for b in targets:
                    if a == b:
                        continue
                    yield a, b, contract, [witness(a, contract, False), witness(b, contract, True)]
        for source, target, line in insights.code_links(db, files):
            a, b = endpoints[source], endpoints[target]
            if a != b:
                contract = source + " → " + target
                yield a, b, contract, [cite(source, line, "code reference", contract)]

    edges = {}
    truncated = False
    for a, b, contract, samples in pairs() if links else ():
        if len(edges) >= MAX_LINKS:
            truncated = True
            break
        edges.setdefault((a, b, contract), samples)
    unresolved = db.execute("SELECT count(*) FROM edges WHERE dst GLOB 'unresolved:*'").fetchone()[0]
    repositories = checkouts | {e.repository for e in endpoints.values() if e.repository}
    return (
        set(endpoints.values()),
        repositories,
        edges,
        ambiguous,
        dict(
            files=len(files),
            services=len({e.service for e in endpoints.values()}),
            repositories=len(repositories),
            teams=len({team for e in endpoints.values() for team in e.teams}),
            unowned_services=len({e.service for e in endpoints.values() if not e.owners}),
            parse_errors=errors,
            unresolved=unresolved,
            truncated=truncated,
        ),
    )


def distances(edges, level, focus, direction, depth):
    """Walk actual services in one direction at a time, never via unrelated services on a team."""
    if not focus:
        return {(edge, None): 1 for edge in edges}
    hops = {}
    for mode in ("dependencies", "dependents") if direction == "both" else (direction,):
        outgoing = defaultdict(list)
        pending = deque()
        visited = set()
        for edge in edges:
            a, b = edge[:2] if mode == "dependencies" else edge[1::-1]
            outgoing[a.service].append((edge, b.service))
            if focus in a.labels(level):
                pending.append((edge, b.service, 1))
        while pending:
            edge, service, n = pending.popleft()
            # A shared team may be present on both ends of this service edge.
            # Preserve the walk direction until each visible pair has been projected.
            hops.setdefault((edge, mode), n)
            if service in visited or n >= depth:
                continue
            visited.add(service)
            pending.extend((link, peer, n + 1) for link, peer in outgoing[service])
    return hops


def unresolved_page(db, offset, limit):
    catalog = Catalog(db)
    rows = [
        dict(
            path=path,
            line=line,
            digest=digest,
            relation=rel,
            target=dst,
            service=catalog.service(path),
            owners=catalog.owners(path)[0],
        )
        for path, line, digest, rel, dst in db.execute(
            """SELECT path,line,digest,rel,dst FROM edges JOIN files USING(path)
               WHERE dst GLOB 'unresolved:*' ORDER BY path,line,dst LIMIT ? OFFSET ?""",
            (limit, offset),
        )
    ]
    total = db.execute("SELECT count(*) FROM edges WHERE dst GLOB 'unresolved:*'").fetchone()[0]
    missing = not_indexed.targets(db, catalog)
    return dict(
        items=rows,
        total=total,
        next_offset=offset + limit if offset + limit < total else None,
        missing_names=[dict(name=r["name"], calls=r["calls"]) for r in missing[:100]],
        names_truncated=len(missing) > 100,
        section="unresolved",
        scope="Visible unresolved edges and target names without an indexed provider. These can overlap.",
    )


def dependency_map(
    db,
    level="repository",
    section="links",
    focus=None,
    direction="both",
    depth=1,
    kind=None,
    offset=0,
    limit=50,
):
    if section != "links" and (focus or kind or direction != "both" or depth != 1):
        raise ValueError("Choose the links section to filter or trace dependencies")
    if section == "unresolved":
        return unresolved_page(db, offset, limit)
    if not focus and (depth != 1 or direction != "both"):
        raise ValueError("Choose a focus before tracing dependencies")
    endpoints, repositories, edges, ambiguous, counts = collect(db, links=section == "links")
    nodes = sorted(
        repositories if level == "repository" else {name for e in endpoints for name in e.labels(level)}
    )
    if focus and focus not in nodes:
        raise ValueError("Select a visible team, repository or service")
    if section == "nodes":
        members = defaultdict(set)
        for e in endpoints:
            for name in e.labels(level):
                members[name].add(e.service)
        page = insights.page([dict(name=n, services=len(members[n])) for n in nodes], offset, limit)
    else:
        rows, seen = [], set()
        if kind:
            edges = {edge: sites for edge, sites in edges.items() if contract_kind(edge[2]) == kind}
        hops = distances(edges, level, focus, direction, depth)
        for (edge, mode), distance in sorted(hops.items(), key=lambda item: (item[1], item[0])):
            a, b, contract = edge
            sources, targets = a.labels(level), b.labels(level)
            if distance == 1 and focus:
                if mode == "dependencies":
                    sources = (focus,)
                else:
                    targets = (focus,)
            for source in sources:
                for target in targets:
                    if source == target:
                        continue
                    identity = (source, target, a.service, b.service, contract)
                    if identity in seen:
                        continue
                    if len(seen) >= MAX_LINKS:
                        counts["truncated"] = True
                        break
                    seen.add(identity)
                    if not offset < len(seen) <= offset + limit:
                        continue
                    rows.append(
                        dict(
                            source=source,
                            target=target,
                            hops=distance,
                            kind=contract_kind(contract),
                            contract=contract,
                            provider_candidates=ambiguous.get(contract, 1),
                            consumer=a._asdict(),
                            provider=b._asdict(),
                            evidence=edges[edge],
                        )
                    )
                if len(seen) >= MAX_LINKS:
                    break
            if len(seen) >= MAX_LINKS:
                counts["truncated"] = True
                break
        page = dict(
            items=rows, total=len(seen), next_offset=offset + limit if offset + limit < len(seen) else None
        )
    return dict(
        **page,
        level=level,
        section=section,
        counts=counts,
        truncated=counts["truncated"],
        nodes=nodes[:200],
        nodes_truncated=len(nodes) > 200,
        scope="Visible consumer → provider candidates. Depth follows service connections. "
        "Team links use path or repository assignments, then file owners. Absence of a link does not prove isolation.",
    )
