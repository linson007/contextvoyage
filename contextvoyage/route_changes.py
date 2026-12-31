"""Compare effective routes without adding unchanged handlers to the Git diff."""

import json
from pathlib import Path

from contextvoyage import change_evidence, extractors, spring_links
from contextvoyage.services import Catalog

SETTING = "server.servlet.context-path"
LIMIT = 2000


def modules(db, paths):
    """Identify modules on both sides, including added and deleted configuration."""
    selected = set()
    for path in paths:
        if not path.endswith((".properties", ".yaml", ".yml")):
            continue
        handler = extractors.handler(path)
        if handler in (extractors.properties, extractors.spring_application):
            selected.add(spring_links.module_of(path))
        elif handler is extractors.cloud_context:
            stem = Path(path).stem
            for app, name in db.execute("SELECT path,dst FROM edges WHERE rel='application_name'"):
                service = name.removeprefix("service:")
                if stem == service or stem.startswith(service + "-"):
                    selected.add(spring_links.module_of(app))
    return selected


def constant_routes(db, paths, limit):
    """Compare only stable handlers that actually read an edited Java declaration."""
    selected = {p for p in paths if p.endswith(".java")}
    if not selected or change_evidence.restricted(db):
        return {}, 0
    sites = {}
    for path, node, line, symbol in db.execute(
        "SELECT path,node,line,symbol FROM bindings WHERE role='jaxrs_origin' ORDER BY path,line,node"
    ):
        origin, number = json.loads(symbol)
        if origin in selected and path not in selected:
            sites.setdefault((path, node, line), []).append((origin, number))
    if not sites:
        return {}, 0
    catalog = Catalog(db)
    state = {}
    used = 0
    for site, origins in sites.items():
        path, source, line = site
        key = "jaxrs:" + json.dumps(site)
        if used + 1 + len(origins) > limit:
            state[key] = {"gap": "baseline_unavailable"}
            break
        config = []
        for origin, number in sorted(origins):
            row = db.execute("SELECT digest FROM files WHERE path=? AND error IS NULL", (origin,)).fetchone()
            if row:
                config.append(dict(path=origin, line=number, digest=row[0]))
        rows = db.execute(
            """SELECT dst,digest FROM edges JOIN files USING(path)
               WHERE path=? AND src=? AND line=? AND rel='handles' AND error IS NULL""",
            site,
        ).fetchall()
        if len(rows) != 1 or len(config) != len(origins):
            state[key] = {"gap": "unresolved_route_context"}
            continue
        target, digest = rows[0]
        callers, truncated = change_evidence.callers(db, catalog, path, source, "handles", target, line)
        nodes = change_evidence.contract_nodes(db, path, source, "handles", target, line)
        used += 1 + len(config) + len(callers)
        if used > limit:
            state[key] = {"gap": "baseline_unavailable"}
            break
        state[key] = dict(
            reason="JAX-RS path constant",
            module=spring_links.module_of(path),
            prefix=target,
            configuration=config,
            routes=[
                dict(
                    path=path,
                    source=source,
                    raw=target,
                    target=target,
                    line=line,
                    digest=digest,
                    nodes=sorted(nodes),
                    callers=callers,
                    truncated=truncated,
                )
            ],
        )
    return state, min(used, limit)


def snapshot(db, paths, limit=LIMIT):
    """Bound prior declarations, configuration and caller citations as one budget."""
    state, used = constant_routes(db, paths, limit)
    selected = modules(db, paths)
    if not selected:
        return state, used
    if change_evidence.restricted(db):
        # Disjoint grants cannot establish the absence of a second configuration.
        return {module: {"gap": "baseline_unavailable"} for module in selected}, 0
    failures = [p for (p,) in db.execute("SELECT path FROM files WHERE error IS NOT NULL")]
    damaged = modules(db, failures) | {spring_links.module_of(p) for p in failures if p.endswith(".java")}
    local = spring_links.local_mounts(db)
    remote = spring_links.mounts(db)
    catalog = Catalog(db)
    for module in sorted(selected):
        if module in damaged:
            state[module] = {"gap": "baseline_unavailable"}
            continue
        mounts = [table[module] for table in (local, remote) if module in table]
        if None in mounts:
            state[module] = {"gap": "unresolved_route_context"}
            continue
        config = []
        for path, line in sorted({site for mount in mounts for site in mount.sites}):
            row = db.execute("SELECT digest FROM files WHERE path=? AND error IS NULL", (path,)).fetchone()
            if not row or used >= limit:
                state[module] = {"gap": "baseline_unavailable"}
                break
            config.append(dict(path=path, line=line, digest=row[0]))
            used += 1
        if module in state:
            continue
        prefix = "".join(mount.prefix for mount in mounts)
        routes = []
        for path, source, symbol, line, digest in db.execute(
            """SELECT b.path,b.node,b.symbol,b.line,f.digest FROM bindings b JOIN files f USING(path)
               WHERE b.role='http_route' AND b.path GLOB '*.java' AND f.error IS NULL
               ORDER BY b.path,b.line,b.node,b.symbol"""
        ):
            if spring_links.module_of(path) != module:
                continue
            if used >= limit:
                state[module] = {"gap": "baseline_unavailable"}
                break
            verb, _, raw = symbol.partition(" ")
            effective = verb + " " + prefix + raw
            callers, truncated = change_evidence.callers(
                db, catalog, path, source, "handles", effective, line
            )
            nodes = change_evidence.contract_nodes(db, path, source, "handles", effective, line)
            used += 1 + len(callers)
            if used > limit:
                state[module] = {"gap": "baseline_unavailable"}
                break
            routes.append(
                dict(
                    path=path,
                    source=source,
                    raw=symbol,
                    target=effective,
                    line=line,
                    digest=digest,
                    nodes=sorted(nodes),
                    callers=callers,
                    truncated=truncated,
                )
            )
        if module not in state:
            state[module] = dict(prefix=prefix, configuration=config, routes=routes)
    return state, min(used, limit)


def compare(previous, current, findings):
    """Compare stable declarations only. Ordinary controller edits have their own findings."""
    transitions = []
    gaps = set()
    known = {
        (item["path"], item["line"], item["side"], item["target"])
        for item in findings
        if item.get("relation") == "handles"
    }
    for module in sorted(previous.keys() | current.keys()):
        before, after = previous.get(module), current.get(module)
        if before is None or after is None:
            gaps.add("baseline_unavailable")
            continue
        if "gap" in before or "gap" in after:
            gaps.update(row["gap"] for row in (before, after) if "gap" in row)
            continue
        if before["prefix"] == after["prefix"]:
            continue

        def keyed(row):
            return {
                (r["path"], r["source"], r["digest"] if "reason" in row else r["raw"]): dict(
                    r, configuration=row["configuration"]
                )
                for r in row["routes"]
            }

        old, new = keyed(before), keyed(after)
        for key in sorted(old.keys() & new.keys()):
            first, last = old[key], new[key]
            if len(transitions) >= 200:
                gaps.add("changes_truncated")
                break
            reason = before.get("reason", SETTING)
            transitions.append(
                dict(module=before.get("module", module), reason=reason, base=first, head=last)
            )
            for side, category, row in (("base", "removed_route", first), ("head", "added_route", last)):
                if row["truncated"]:
                    gaps.add("prior_evidence_truncated" if side == "base" else "more_services")
                if (row["path"], row["line"], side, row["target"]) not in known:
                    findings.append(
                        dict(
                            category=category,
                            side=side,
                            relation="handles",
                            reason=reason,
                            base_digest=first["digest"],
                            head_digest=last["digest"],
                            quality="Inferred",
                            **{k: row[k] for k in ("source", "target", "path", "line", "digest")},
                        )
                    )
    return transitions, sorted(gaps)


def markdown(report, code):
    for row in report.get("effective_routes", []):
        yield f"- {code(row.get('reason', SETTING))} changed the effective route in {code(row['module'] or '.')}"
        for side, label in (("base", "Previous"), ("head", "Current")):
            route = row[side]
            sites = ", ".join(code(f"{s['path']}:{s['line']}") for s in route["configuration"])
            yield (
                f"  - {label} · {code(route['target'])} · {sites or 'no prefix'} · "
                f"handler {code(route['path'] + ':' + str(route['line']))}"
            )
            for caller in route["callers"]:
                yield f"    - {code(caller['service'])} · {code(caller['path'] + ':' + str(caller['line']))}"
