"""Materialize qualified routes and method-specific HTTP joins from indexed syntax."""

import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from contextvoyage import spring_links, values
from contextvoyage.spring_links import endpoint


def resolve(db):
    from contextvoyage import aspnet_conventions
    from contextvoyage.engine import store_edge

    local = spring_links.local_mounts(db)
    db.execute("DELETE FROM bindings WHERE role='route_context'")

    mounts = defaultdict(set)
    for module, prefix in db.execute("SELECT symbol,node FROM bindings WHERE role='svc_mount'"):
        mounts[module].add(prefix)

    rewrites = aspnet_conventions.rewrites(db)
    route_sites = defaultdict(set)
    groups = defaultdict(list)
    expected = defaultdict(set)
    for path, raw, owner, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='http_route'"
    ):
        verb, _, route = raw[6:].partition(" ")
        if (path, line, raw) in rewrites:
            rewrite = rewrites[path, line, raw]
            if not rewrite:
                expected[path, owner, line].add(f"unresolved:mount:{owner}:{line}")
                continue
            route, sites = rewrite
            route_sites[path, owner, line].update(sites)
        if path.endswith(".java"):
            if setting := local.get(spring_links.module_of(path)):
                route = setting.prefix + route
        elif mounts and path.endswith((".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")):
            module = path.rpartition(".")[0]
            found = mounts.get(module, set()) | mounts.get(module.removesuffix("/index"), set())
            if values.UNKNOWN in found or len(found) > 1:
                # Keep the original http_route binding so a later mount edit
                # can restore this site without re-parsing the controller.
                expected[path, owner, line].add(f"unresolved:mount:{owner}:{line}")
                continue
            if found and "/" not in found:
                route = next(iter(found)) + (route if route != "/" else "")
        groups[verb, route].append((path, owner, line))

    db.execute("DELETE FROM edges WHERE rel='http_client'")
    for (verb, route), rows in groups.items():
        for path, owner, line in rows:
            # Preserve the historical node for unambiguous routes and manifest joins.
            target = f"route:{verb} {route}" if len(rows) == 1 else f"scoped-route:{verb} {path} {route}"
            if path.endswith(".java") and (setting := local.get(spring_links.module_of(path))):
                spring_links.record_mount(db, path, target, setting, "route_context")
            for source, number in route_sites.get((path, owner, line), ()):
                db.execute(
                    "INSERT INTO bindings VALUES(?,?,'route_context',?,?)", (path, source, target, number)
                )
            expected[path, owner, line].add(target)

    # A single Spring annotation may register several paths or verbs. Reconcile
    # the whole source site so qualifying one alias never replaces a sibling.
    for (path, owner, line), targets in expected.items():
        old = {
            row[0]
            for row in db.execute(
                """SELECT dst FROM edges WHERE path=? AND src=? AND rel='handles' AND line=?
               AND (dst LIKE 'route:%' OR dst LIKE 'scoped-route:%' OR dst LIKE 'unresolved:mount:%')""",
                (path, owner, line),
            )
        }
        if not old:
            continue
        for previous in old - targets:
            db.execute(
                "DELETE FROM edges WHERE path=? AND src=? AND rel='handles' AND line=? AND dst=?",
                (path, owner, line, previous),
            )
            if not db.execute(
                "SELECT 1 FROM edges WHERE path=? AND dst=? LIMIT 1", (path, previous)
            ).fetchone():
                db.execute("DELETE FROM words WHERE path=? AND node=?", (path, previous))
                db.execute("DELETE FROM concepts WHERE path=? AND node=?", (path, previous))
        for target in sorted(targets - old):
            store_edge(db, path, owner, "handles", target, line)

    link_clients(db, groups, local, route_sites)


PARAMETER = re.compile(r"\{(?:\w+(?::(?P<brace>\w+))?)?\}|<(?:(?P<angle>\w+):)?\w+>|^:\w+")
CONVERTERS = {
    "int": re.compile(r"[0-9]+"),
    "float": re.compile(r"[0-9]+(?:\.[0-9]+)?"),
    "uuid": re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"),
    "slug": re.compile(r"[-a-zA-Z0-9_]+"),
}
DYNAMIC = re.compile(r"[{}<>:*?()\[\]\\]")


def segments(route):
    """Discard parameter names, retaining the literal text and type constraints."""

    def normalize(m):
        kind = m["brace"] or m["angle"]
        if kind is None or kind in ("str", "string"):
            return "{}"
        return "{:" + kind + "}" if kind in CONVERTERS else m[0]

    return tuple(PARAMETER.sub(normalize, part) for part in route.split("/"))


def specificity(parts, wanted):
    exact = literal = typed = 0
    for template, value in zip(parts, wanted):
        if not DYNAMIC.search(template):
            if template != value:
                return None
            exact += 1
            continue
        # One non-empty component. Do not run project regexes or guess the
        # meaning of catch-alls, compound placeholders or unknown converters.
        before, marker, rest = template.partition("{")
        converter, end, after = rest.partition("}")
        if not marker or not end or DYNAMIC.search(before + after):
            return None
        if not value.startswith(before) or not value.endswith(after):
            return None
        field = value[len(before) : len(value) - len(after)]
        if not field:
            return None
        if converter:
            rule = CONVERTERS.get(converter[1:]) if converter.startswith(":") else None
            if not rule or not rule.fullmatch(field):
                return None
            typed += 1
        elif field != "{}" and DYNAMIC.search(field):
            return None
        literal += len(before) + len(after)
    return exact, literal, typed


def match(templates, wanted):
    """Prefer literal routes. Keep every equally specific candidate."""
    best = []
    score = (-1, -1, -1)
    for parts, handler in templates:
        if len(parts) != len(wanted):
            continue
        candidate = specificity(parts, wanted)
        if candidate is None:
            continue
        if candidate > score:
            best, score = [], candidate
        if candidate == score:
            best.append(handler)
    return best


def link_clients(db, groups, local, route_sites):
    """Join through service IDs, keeping client and handler evidence independently scoped."""
    from contextvoyage import context, services
    from contextvoyage.worktrees import load

    catalog = services.Catalog(db)
    mounted = spring_links.mounts(db)
    db.execute("DELETE FROM bindings WHERE role='spring_client_proof'")
    db.execute("DELETE FROM bindings WHERE role='spring_url_lookup'")
    claims = catalog.claims()
    team = db.execute("SELECT value FROM metadata WHERE key='team_hosts'").fetchone()
    if team:
        for host, folder in json.loads(team[0]).items():
            claims[host][services.DECLARED].add(folder + "/")
    aliases = {group["active"]: name for name, group in load(db).items() if name != group["active"]}
    handlers = defaultdict(list)
    modules = defaultdict(set)
    for (verb, route), rows in groups.items():
        for path, owner, line in rows:
            top = path.partition("/")[0] + "/" if "/" in path else path
            module = catalog.module(path)
            if path.endswith(".java") and local.get(spring_links.module_of(path), True) is None:
                continue
            if path.endswith(".java") and module in mounted:
                if not mounted[module]:
                    continue
                effective = mounted[module].prefix + route
            else:
                effective = route
            handlers[top].append((path, verb, segments(effective), owner, line))
            host = top.rstrip("/") if "/" in path else Path(path).stem
            prefix = top
            checkout = next((str(p) for p in Path(path).parents if str(p) in aliases), None)
            if checkout:
                host, prefix = aliases[checkout].split("/")[0], checkout + "/"
            claims[host.lower()][services.FOLDER].add(prefix)
            if module and module != top:
                modules[module.rstrip("/").rpartition("/")[2].lower()].add(module)
    for name, prefixes in modules.items():
        claims[name][services.MODULE].update(prefixes)
    index = {}

    def templates(prefix):
        if prefix not in index:
            top = prefix.partition("/")[0] + "/" if "/" in prefix else prefix
            rows = handlers[top] if prefix else [r for group in handlers.values() for r in group]
            by_verb = defaultdict(lambda: defaultdict(list))
            for path, verb, parts, owner, line in rows:
                if path.startswith(prefix):
                    by_verb[verb][len(parts)].append((parts, (path, verb, owner, line)))
            index[prefix] = by_verb
        return index[prefix]

    def resolve_host(host):
        """Use the strongest evidence level. Conflicting claims leave the host unknown."""
        for level in sorted(claims.get(host, ())):
            prefixes = {p for p in claims[host][level] if templates(p)}
            if level == services.DECLARED or prefixes:
                # Several worktree or root-file claims historically share a folder name.
                return (level, prefixes) if len(prefixes) == 1 or level == services.FOLDER else (level, set())
        return None, set()

    links = set()
    proofs = set()
    settings = set()

    def join(path, src, line, verb, host, route, exact=None, sites=(), platform="", project=None):
        host = services.workload(host)
        redirected = catalog.gateway(host, route)
        if not redirected and platform:
            # A runtime origin can use a reviewed service name, even without a gateway rewrite.
            named = [row for row in catalog.declared if row.get("name") == platform]
            if len(named) != 1:
                return
            redirected = named[0], route
        if platform and redirected:
            sites = catalog.owner_sites["svc_declared", redirected[0]["path"]]
        if project:
            level, existing = resolve_host(host)
            if redirected or (level is not None and existing != {project}):
                return
            level, prefixes = services.NAMED, {project}
        elif redirected:
            level, prefixes, route = services.DECLARED, {redirected[0]["path"]}, redirected[1]
            if host == values.UNKNOWN:
                host = redirected[0]["name"]
        else:
            level, prefixes = resolve_host(host)
        parts = segments(route)
        for prefix in prefixes:
            available = templates(prefix)
            verbs = (verb, "ANY") if verb != "HTTP" else tuple(available)
            candidates = [t for v in verbs if v in available for t in available[v].get(len(parts), ())]
            if project:
                # ASP.NET endpoint literal matching is case-insensitive. Preserve the request spelling.
                folded = [
                    (
                        tuple(part.lower() if not DYNAMIC.search(part) else part for part in route_parts),
                        handler,
                    )
                    for route_parts, handler in candidates
                    if handler[0].endswith(".cs")
                ]
                found = match(folded, tuple(part.lower() for part in parts))
                if len(found) != 1:
                    continue
            else:
                found = match(candidates, parts)
            if verb == "HTTP" and len({v for _, v, _, _ in found}) != 1:
                continue
            for handler, served, owner, n in found:
                # Feign and WebClient names must not contradict a visible application name.
                module = catalog.module(handler)
                application = catalog.applications.get(module)
                if exact and application and (level == services.FOLDER or handler.endswith(".java")):
                    # spring_links already joins a Java handler through its application name.
                    continue
                method = served if verb == "HTTP" else verb
                key = exact or endpoint(method if method != "ANY" else "GET", host, "/".join(parts))
                if key:
                    links.add((handler, key, "http_handler", owner, n))
                    if not exact:
                        links.add((path, src, "http_client", key, line))
                    for config, number in route_sites.get((handler, owner, n), ()):
                        settings.add((handler, config, "route_context", key, number))
                        if not exact:
                            settings.add((path, config, "route_context", key, number))
                    for config, number in sites:
                        settings.add((handler, config, "spring_client_proof", key, number))
                        settings.add((path, config, "spring_client_proof", key, number))
                    if handler.endswith(".java") and (setting := local.get(spring_links.module_of(handler))):
                        for config, number in setting.sites:
                            settings.add((handler, config, "route_context", key, number))
                            if not exact:
                                settings.add((path, config, "route_context", key, number))
                    if handler.endswith(".java") and module in mounted:
                        proofs.add((handler, key, module))
                        if not exact:
                            proofs.add((path, key, module))

    for path, src, rel, dst, line in db.execute(
        "SELECT path,src,rel,dst,line FROM edges WHERE rel GLOB 'calls_*' AND dst GLOB 'url:*'"
    ):
        url = urlsplit(dst[4:])
        join(path, src, line, rel[6:].upper(), url.hostname, url.path or "/")
    facts = services.settings(db)
    for path, symbol, src, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_url'"
    ):
        verb, key, suffix, default = json.loads(symbol)
        sites = set()
        base = services.reference(catalog, facts, path, key, "url", sites)
        base = base[4:] if base else None if sites else default
        if base:
            url = urlsplit(base.rstrip("/") + suffix if suffix else base)
            if url.hostname and not url.username and not url.password and url.scheme in ("http", "https"):
                route = url.path or "/"
                target = endpoint(verb, url.netloc.lower(), route)
                if target and verb != "HTTP" and (lookup := context.endpoint_key(target, "http_client")):
                    # The caller can be resolved even when the target service isn't indexed.
                    links.add((path, src, "http_client", target, line))
                    settings.add((path, lookup, "spring_url_lookup", target, line))
                    for config, number in sites:
                        settings.add((path, config, "spring_client_proof", target, number))
                join(path, src, line, verb, url.hostname, route, sites=sites)
    from contextvoyage import dotnet_http, ts_endpoints

    for path, src, line, verb, host, route, sites, prefix in dotnet_http.resolve(db):
        join(path, src, line, verb, host, route, sites=sites, project=prefix)

    for path, src, line, verb, route, sites, platform in ts_endpoints.resolve(db):
        join(path, src, line, verb, values.UNKNOWN, route, sites=sites, platform=platform)
    for path, src, dst, line in db.execute(
        "SELECT path,src,dst,line FROM edges WHERE rel IN ('feign_calls','webclient_calls') AND dst GLOB 'service-http:*'"
    ):
        verb, _, address = dst[13:].partition(" ")
        host, _, route = address.partition("/")
        join(path, src, line, verb, host, "/" + route, dst)
    db.execute("DELETE FROM edges WHERE rel='http_handler'")
    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)", sorted(links))
    db.executemany("INSERT INTO bindings VALUES(?,?,?,?,?)", sorted(settings))
    for path, key, module in sorted(proofs):
        spring_links.record_mount(db, path, key, mounted[module], "spring_client_proof")
