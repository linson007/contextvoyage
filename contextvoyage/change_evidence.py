"""Private, bounded evidence for the last managed change to a route, publisher or export."""

import hashlib
import json
import secrets

from contextvoyage import __version__, batch
from contextvoyage.services import Catalog

HUB_ANALYSIS = "hub-v1-" + __version__ + "-"


def generation():
    return secrets.token_hex(16)


def synchronized_generation(db, manifest, environment, source, waiting, heads, rejected):
    """Equivalent proven publications get a common identity, independent of local sync times."""
    if rejected or (environment and waiting):
        # Either replica might have retained different last-good data.
        return None
    applied = {name: [revision, digest] for name, (_, revision, digest) in manifest.items() if digest}
    revisions = {prefix.rstrip("/"): revision for prefix, revision in db.execute("SELECT * FROM revisions")}
    if revisions != {name: row[0] for name, row in applied.items()}:
        return None
    payload = [environment or "", source, applied, waiting, heads, rejected]
    return HUB_ANALYSIS + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def visible_generation(db, token):
    if not token:
        return None
    shared = token.startswith("hub-v1-")
    if shared and not token.startswith(HUB_ANALYSIS):
        return None  # Upgrade the synchronizer and query readers together.
    if db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='org_snapshot'").fetchone():
        ownership = db.execute("SELECT digest FROM org_snapshot").fetchone()[0]
        token = hashlib.sha256(json.dumps([token, ownership]).encode()).hexdigest()
    if restricted(db):
        prefixes = list(db.execute("SELECT prefix FROM permitted ORDER BY prefix"))
        token = hashlib.sha256(json.dumps([token, prefixes]).encode()).hexdigest()
    return HUB_ANALYSIS + token if shared and not token.startswith(HUB_ANALYSIS) else token


def restricted(db):
    return db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='permitted'").fetchone() is not None


def active(groups):
    return {(group["id"], group["active"]) for group in groups.values()}


def contract_id(chain, target=None):
    """Use the first shared contract on a path, including its qualified service."""
    return next(
        (
            n
            for n in chain
            if n.startswith(
                (
                    "topic:",
                    "artifact:",
                    "service-http:",
                    "http:",
                    "route:",
                    "scoped-route:",
                    "grpc:",
                    "operation:",
                    "graphql:",
                )
            )
        ),
        target,
    )


def contract_nodes(db, path, src, rel, target, line):
    if rel != "handles":
        return {target}
    from contextvoyage import http_links, spring_links

    # A single method can serve several verbs or paths on one declaration line.
    # The method and line alone cannot identify which contract was removed.
    kind, _, raw = target.partition(":")
    verb, _, route = raw.partition(" ")
    if kind == "scoped-route":
        route = route.removeprefix(path + " ")
    template = http_links.segments(route)
    nodes = set()
    if db.execute(
        "SELECT 1 FROM edges WHERE path=? AND src=? AND rel='handles' AND dst=? AND line=?",
        (path, src, target, line),
    ).fetchone():
        nodes.add(target)
    for (key,) in db.execute(
        """SELECT src FROM edges WHERE path=? AND dst=? AND line=?
           AND rel IN ('http_handler','spring_handler','go_http_handler')""",
        (path, src, line),
    ):
        method, _, address = key.removeprefix("service-http:").partition(" ")
        if verb not in (method, "ANY"):
            continue
        actual = http_links.segments("/" + address.partition("/")[2])
        if http_links.match([(template, key)], actual):
            nodes.add(key)
        elif path.endswith(".java") and (mount := spring_links.mounts(db).get(spring_links.module_of(path))):
            if http_links.match([(http_links.segments(mount.prefix + route), key)], actual):
                nodes.add(key)
    return nodes


def callers(db, catalog, path, src, rel, target, line):
    nodes = contract_nodes(db, path, src, rel, target, line)
    rows = []
    for node in sorted(nodes):
        for p, n, digest, source, relation in db.execute(
            """SELECT DISTINCT path,line,digest,src,rel FROM edges JOIN files USING(path)
               WHERE dst=? AND rel IN ('consumes','reads_artifact','reads_resource','declared_import','http_client','feign_calls','webclient_calls','ts_http')
               ORDER BY path,line LIMIT 21""",
            (node,),
        ):
            if len(rows) >= 20:
                return rows, True
            rows.append(
                dict(
                    path=p,
                    line=n,
                    digest=digest,
                    service=catalog.service(p),
                    root=catalog.root(p),
                    owners=catalog.owners(p)[0],
                    source=source,
                    relation=relation,
                    target=node,
                )
            )
    return rows, False


def capture(db, stage, metadata, selection, version):
    """Capture before clearing any files. Never carry evidence across workspace selections."""
    from contextvoyage import review_service

    if stage is None:
        review_service.capture(db, stage, metadata, True)
        db.execute("DROP TABLE IF EXISTS previous_contracts")
        return []
    db.execute("CREATE TABLE IF NOT EXISTS previous_contracts(path TEXT PRIMARY KEY, body TEXT)")
    if (
        stage.job.reset
        or metadata.get("extractors") != version
        or json.loads(metadata.get("folder_selection", "null")) != selection
        or active(json.loads(metadata.get("worktrees", "{}"))) != active(stage.trees)
    ):
        review_service.capture(db, stage, metadata, True)
        db.execute("DELETE FROM previous_contracts")
        return []
    routes = review_service.capture(db, stage, metadata, False) or {}
    if not stage.changed and not stage.old:
        return []
    db.executemany("DELETE FROM previous_contracts WHERE path=?", ((p,) for p in stage.touched))
    catalog = Catalog(db)
    saved = []
    for path in sorted(stage.touched):
        stage.job.check()
        for src, rel, target, line, digest in db.execute(
            """SELECT src,rel,dst,line,digest FROM edges JOIN files USING(path)
               WHERE path=? AND rel IN ('publishes','handles','writes_artifact','writes_resource','declared_export') AND error IS NULL ORDER BY line,src,dst""",
            (path,),
        ):
            if len(saved) == 500:
                return saved
            sites, clipped = callers(db, catalog, path, src, rel, target, line)
            saved.append(
                dict(
                    path=path,
                    relation=rel,
                    target=target,
                    line=line,
                    digest=digest,
                    indexed_at=metadata.get("refreshed_at"),
                    generation=metadata.get("generation"),
                    quality="Stale",
                    callers=sites,
                    truncated=clipped,
                    route_key=routes.get((path, target, line)) if rel == "handles" else None,
                )
            )
    return saved


def save(db, saved):
    """A new method name alone is not a removed contract. Parse errors cannot prove deletion."""
    if not saved:
        return
    removed = {}
    after = None
    for row in saved:
        path = row["path"]
        key = row.pop("route_key", None)
        roles = batch.transfer_roles(row["relation"])
        marks = ",".join("?" for _ in roles)
        if row["relation"] in ("publishes", *batch.FILES_OUT) and (
            row["target"].startswith("unresolved:")
            or db.execute(
                f"SELECT 1 FROM edges WHERE path=? AND rel IN ({marks}) AND dst GLOB 'unresolved:*' LIMIT 1",
                (path, *roles),
            ).fetchone()
        ):
            continue
        if db.execute("SELECT 1 FROM files WHERE path=? AND error IS NOT NULL", (path,)).fetchone():
            continue
        if not db.execute(
            f"SELECT 1 FROM edges WHERE path=? AND rel IN ({marks}) AND dst=?", (path, *roles, row["target"])
        ).fetchone():
            if key:
                if after is None:
                    from contextvoyage import review

                    after = review.route_sites(db)
                if len(after.get(key, ())) == 1:
                    continue
            removed.setdefault(path, []).append(row)
    db.executemany(
        "INSERT OR REPLACE INTO previous_contracts VALUES(?,?)",
        ((p, json.dumps(items)) for p, items in removed.items()),
    )
    db.execute(
        "DELETE FROM previous_contracts WHERE rowid NOT IN (SELECT rowid FROM previous_contracts ORDER BY rowid DESC LIMIT 500)"
    )


def read(db, paths):
    if (
        restricted(db)
        or not db.execute("SELECT 1 FROM sqlite_master WHERE name='previous_contracts'").fetchone()
    ):
        return []
    results = []
    for path in sorted(set(paths)):
        record = db.execute("SELECT body FROM previous_contracts WHERE path=?", (path,)).fetchone()
        if record:
            results.extend(json.loads(record[0]))
        if len(results) > 20:
            break
    return results
