"""Operator-owned organization directory, separate from source indexes and release plans."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from contextvoyage import analysis_health, change_evidence, gateway, hub, services

DEFAULT_FILENAME = "organization.sqlite"
RETIRED_SOURCES = """CREATE TABLE IF NOT EXISTS retired_sources(
    name TEXT PRIMARY KEY, provider TEXT, project TEXT, UNIQUE(provider,project))"""
TEAM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
ACTOR = re.compile(r"[0-9a-f]{64}")
PROVIDER = re.compile(r"[a-z][a-z0-9_-]{0,39}")
SCHEMA = (
    """CREATE TABLE directory(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER, settings TEXT,
       installation TEXT NOT NULL)""",
    "CREATE TABLE teams(id TEXT PRIMARY KEY, record TEXT NOT NULL)",
    """CREATE TABLE repositories(name TEXT PRIMARY KEY, record TEXT NOT NULL,
       provider TEXT, project TEXT, UNIQUE(provider,project))""",
    """CREATE TABLE queue(name TEXT PRIMARY KEY REFERENCES repositories(name),
       phase TEXT, attempts INTEGER DEFAULT 0, due INTEGER, started INTEGER, finished INTEGER,
       revision TEXT, error TEXT, success INTEGER)""",
    "CREATE INDEX due_jobs ON queue(phase,due)",
    """CREATE TABLE events(serial INTEGER PRIMARY KEY, at INTEGER, actor TEXT,
       action TEXT, target TEXT, version INTEGER)""",
)
# Only these writes are available through the shared gateway.
WRITES = frozenset({"configure", "teams", "repositories", "assign", "queue", "cancel", "remove_team"})


def graph_path(state):
    return state.with_name(state.name + ".graph.sqlite")


@contextmanager
def store(path, *, create=False, write=False):
    """Never treat an arbitrary SQLite file as a new directory."""
    if create:
        if not write:
            raise ValueError("Creation needs a write transaction")
        # Publish only a committed directory. A failed init can be retried and a
        # concurrent creator cannot overwrite an existing installation.
        with TemporaryDirectory(dir=path.parent) as temp:
            pending = Path(temp) / "directory.sqlite"
            pending.touch(mode=0o600)
            with transaction(pending, create=True, write=True) as db:
                yield db
            os.link(pending, path)
        return
    with transaction(path, create=False, write=write) as db:
        yield db


@contextmanager
def transaction(path, *, create, write):
    gateway.check_file(path.lstat(), private=True)
    uri = path.resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if create:
            for sql in SCHEMA:
                db.execute(sql)
            db.execute("INSERT INTO directory VALUES (1,0,NULL,?)", (secrets.token_hex(16),))
        elif not db.execute("SELECT 1 FROM directory WHERE id=1").fetchone():
            raise ValueError("Expected an organization directory")
        yield db


def installation(db):
    key = db.execute("SELECT installation FROM directory WHERE id=1").fetchone()[0]
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
        raise ValueError("Invalid directory identity")
    return key


def fields(row, required, optional=()):
    if not isinstance(row, dict) or not set(required) <= row.keys() <= set(required) | set(optional):
        raise ValueError("Check required and unknown fields")


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 120 or not value.isprintable():
        raise ValueError("Use a display name of 1 to 120 printable characters")
    return value.strip()


def identifier(value, pattern=TEAM):
    if not isinstance(value, str) or len(value) > 128 or not pattern.fullmatch(value):
        if pattern is ACTOR:
            raise ValueError("Use a verified gateway caller_id with 64 lowercase hexadecimal characters")
        raise ValueError("Invalid identifier")
    return value


def identifiers(values, pattern, limit=1000):
    if not isinstance(values, list) or len(values) > limit:
        raise ValueError("Expected a bounded list of identifiers")
    result = {identifier(value, pattern) for value in values}
    if len(result) != len(values):
        raise ValueError("Remove duplicate identifiers")
    return sorted(result)


def settings(db):
    version, record = db.execute("SELECT version,settings FROM directory").fetchone()
    return version, json.loads(record) if record else None


def teams(db):
    return {key: json.loads(record) for key, record in db.execute("SELECT * FROM teams ORDER BY id")}


def repositories(db):
    return {
        key: json.loads(record)
        for key, record in db.execute("SELECT name,record FROM repositories ORDER BY name")
    }


def configure(db, args):
    fields(args, ["name"], ["administrators", "interval", "stale_after", "enforce_access"])
    defaults = dict(administrators=[], interval=3600, stale_after=86400, enforce_access=False)
    values = {**defaults, **(settings(db)[1] or {}), **args}
    values["name"] = label(values["name"])
    values["administrators"] = identifiers(values["administrators"], ACTOR)
    if type(values["enforce_access"]) is not bool:
        raise ValueError("Choose whether to enforce team access")
    for name in ("interval", "stale_after"):
        n = values[name]
        if type(n) is not int or (n != 0 and not 60 <= n <= 31536000):
            raise ValueError("Use 0 to disable or 60 to 31536000 seconds")
    db.execute("UPDATE directory SET settings=?", (json.dumps(values),))
    if "interval" in args:
        interval = values["interval"]
        db.execute(
            """UPDATE queue SET due=CASE WHEN ?>0 THEN finished+? ELSE NULL END
                      WHERE phase IN ('indexed', 'published')""",
            (interval, interval),
        )
    return ["organization"]


def team_record(row):
    fields(row, ["id", "name"], ["owners", "members"])
    return dict(
        id=identifier(row["id"]),
        name=label(row["name"]),
        owners=identifiers(row.get("owners", []), ACTOR),
        members=identifiers(row.get("members", []), ACTOR),
    )


def repository_record(row, known):
    fields(row, ["name"], ["primary", "contributors", "paths", "access", "provider", "project", "enabled"])
    name = identifier(row["name"], hub.REPOSITORY)
    primary = identifier(row["primary"]) if row.get("primary") is not None else None
    contributors = identifiers(row.get("contributors", []), TEAM, 50)
    access = identifiers(row.get("access", []), TEAM)
    paths = row.get("paths", {})
    if not isinstance(paths, dict) or len(paths) > 1000:
        raise ValueError("Use an object mapping relative paths to team IDs")
    for path, team in paths.items():
        if (
            not isinstance(path, str)
            or not path.isprintable()
            or len(path) > 512
            or "\\" in path
            or any(p in ("", ".", "..") for p in path.split("/"))
        ):
            raise ValueError("Use exact relative files or folders without trailing slashes")
        identifier(team)
    if primary in contributors:
        raise ValueError("The primary team is already included")
    owners = set(contributors) | set(paths.values()) | set(access)
    if primary:
        owners.add(primary)
    if owners - known:
        raise ValueError("Create each referenced team first")
    provider = identifier(row["provider"], PROVIDER) if row.get("provider") is not None else None
    project = identifier(row.get("project", name)) if provider else None
    if (not provider and (row.get("project") is not None or not row.get("enabled", True))) or type(
        row.get("enabled", True)
    ) is not bool:
        raise ValueError("Choose a valid indexing source and status")
    return dict(
        name=name,
        primary=primary,
        contributors=contributors,
        paths=paths,
        access=access,
        provider=provider,
        project=project,
        enabled=row.get("enabled", True),
    )


def record_event(db, actor, action, target):
    db.execute(
        "INSERT INTO events(at,actor,action,target,version) SELECT ?,?,?,?,version FROM directory",
        (int(time.time()), actor, action, target),
    )


def batch(args, key):
    fields(args, [key])
    rows = args[key]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
        raise ValueError("Supply 1 to 10000 records")
    return rows


def remove_repository(db, args):
    """Retire the directory entry only. Never delete Git files, evidence or audit history."""
    fields(args, ["name"])
    name = identifier(args["name"], hub.REPOSITORY)
    source = db.execute("SELECT provider,project FROM repositories WHERE name=?", (name,)).fetchone()
    if source is None:
        raise ValueError("Unknown repository")
    if db.execute("SELECT 1 FROM queue WHERE name=? AND phase='running'", (name,)).fetchone():
        raise ValueError("Wait for the running job to finish")
    # Older directories acquire this table on the first removal. A retained graph
    # can still contain facts for this name, so it must never label another source.
    db.execute(RETIRED_SOURCES)
    db.execute("INSERT INTO retired_sources VALUES(?,?,?)", (name, *source))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='worker_analysis'").fetchone():
        db.execute("DELETE FROM worker_analysis WHERE name=?", (name,))
    db.execute("DELETE FROM queue WHERE name=?", (name,))
    db.execute("DELETE FROM repositories WHERE name=?", (name,))
    return [name]


def save_repositories(db, edits):
    existing = repositories(db)
    retired = db.execute("SELECT 1 FROM sqlite_master WHERE name='retired_sources'").fetchone()
    known = set(teams(db))
    if not known:
        raise ValueError("Onboard at least one team first")
    changed = set()
    for edit in edits:
        if not isinstance(edit, dict):
            raise ValueError("Expected a repository record")
        name = identifier(edit.get("name"), hub.REPOSITORY)
        if name in changed:
            raise ValueError("Remove duplicate repository names")
        old = existing.get(name)
        row = repository_record({**(old or {}), **edit}, known)
        source = row["provider"], row["project"]
        if old and source != (old["provider"], old["project"]):
            raise ValueError("Source already assigned. Register a distinct repository name")
        update_job = row["provider"] and (not old or row["enabled"] != old["enabled"])
        if old and update_job:
            job = db.execute("SELECT phase FROM queue WHERE name=?", (name,)).fetchone()
            if not job:
                raise ValueError("This source is reserved for an external publisher")
            if job[0] == "running":
                raise ValueError("Wait for the running job to finish")
        if retired and not old:
            previous = db.execute(
                "SELECT name,provider,project FROM retired_sources WHERE name=? OR (provider=? AND project=?)",
                (name, *source),
            ).fetchall()
            if previous:
                if previous != [(name, *source)]:
                    raise ValueError("Restore the original repository name and source together")
                db.execute("DELETE FROM retired_sources WHERE name=?", (name,))
        try:
            db.execute(
                """INSERT INTO repositories VALUES(?,?,?,?)
                   ON CONFLICT(name) DO UPDATE SET record=excluded.record""",
                (name, json.dumps(row), *source),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("This project is already registered") from exc
        if update_job:
            db.execute(
                """INSERT INTO queue(name,phase,due) VALUES(?,?,?)
                   ON CONFLICT(name) DO UPDATE SET phase=excluded.phase, due=excluded.due, attempts=0, error=NULL""",
                (name, "queued" if row["enabled"] else "paused", int(time.time())),
            )
        changed.add(name)
    return sorted(changed)


def update_queue(db, args, *, cancel):
    fields(args, ["names"])
    names = identifiers(args["names"], hub.REPOSITORY, 10000)
    if not names:
        raise ValueError("Choose one or more managed repositories")
    for name in names:
        changed = db.execute(
            """UPDATE queue SET phase=?,due=?,attempts=0,error=NULL
               WHERE name=? AND phase NOT IN ('running','paused')"""
            + (" AND phase IN ('queued','retry')" if cancel else ""),
            ("cancelled" if cancel else "queued", int(time.time()), name),
        ).rowcount
        if not changed:
            raise ValueError("Choose eligible managed jobs. CI publishers run separately")
    return names


def mutate(db, action, args, *, actor="operator", expected=None):
    """One atomic, audited edit. The caller owns the transaction and authorization."""
    version, config = settings(db)
    if expected is not None and (type(expected) is not int or expected != version):
        raise ValueError("The directory changed. Reload before saving")
    if action not in WRITES | {"remove_repository"} or (not config and action != "configure"):
        raise ValueError("Configure the organization first")
    if action == "configure":
        changed = configure(db, args)
    elif action == "teams":
        edited = set()
        existing = teams(db)
        for edit in batch(args, "teams"):
            if not isinstance(edit, dict):
                raise ValueError("Expected a team record")
            key = identifier(edit.get("id"))
            if key in edited:
                raise ValueError("Remove duplicate teams")
            row = team_record({**existing.get(key, {}), **edit})
            db.execute("INSERT OR REPLACE INTO teams VALUES(?,?)", (key, json.dumps(row)))
            edited.add(key)
        changed = sorted(edited)
    elif action == "remove_team":
        fields(args, ["id"])
        key = identifier(args["id"])
        if not db.execute("DELETE FROM teams WHERE id=?", (key,)).rowcount:
            raise ValueError("Unknown team")
        known = set(teams(db))
        for record in repositories(db).values():
            if not known:
                raise ValueError("Keep at least one team for registered repositories")
            repository_record(record, known)
        changed = [key]
    elif action == "remove_repository":
        changed = remove_repository(db, args)
    elif action == "repositories":
        changed = save_repositories(db, batch(args, "repositories"))
    elif action == "assign":
        fields(args, ["names", "primary"])
        names = identifiers(args["names"], hub.REPOSITORY, 10000)
        if not names or not set(names) <= repositories(db).keys():
            raise ValueError("Select registered repositories")
        changed = save_repositories(db, [{"name": name, "primary": args["primary"]} for name in names])
    else:
        changed = update_queue(db, args, cancel=action == "cancel")
    db.execute("UPDATE directory SET version=version+1")
    for target in changed:
        record_event(db, actor, action, target)
    return dict(version=version + 1, changed=changed)


def audit(db, before=None, limit=100):
    if type(limit) is not int or not 1 <= limit <= 500 or (before is not None and type(before) is not int):
        raise ValueError("Invalid audit page")
    cursor = db.execute(
        "SELECT * FROM events WHERE serial<? ORDER BY serial DESC LIMIT ?",
        (before if before is not None else 2**63 - 1, limit),
    )
    return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor]


def affiliations(db, caller):
    managed, member = set(), set()
    for key, team in teams(db).items():
        if caller in team["owners"]:
            managed.add(key)
        if caller in team["members"]:
            member.add(key)
    return managed, managed | member


def ceiling(db, caller, allowed):
    """Membership can only narrow issuer/UID grants. Ownership itself never grants read access."""
    config = settings(db)[1]
    if not config:
        raise PermissionError("Organization setup incomplete")
    if not config["enforce_access"]:
        return allowed
    member = affiliations(db, caller)[1]
    readable = {n for n, r in repositories(db).items() if member.intersection(r["access"])}
    return gateway.validated([p for p in allowed if p.partition("/")[0] in readable])


class Ownership(NamedTuple):
    installation: str
    entries: dict


def registry(state):
    """Read the organization's own services file, kept beside the directory database."""
    path = state.parent / services.FILE
    try:
        status = path.lstat()
    except FileNotFoundError:
        return []
    gateway.check_file(status)
    with path.open("rb") as stream:
        gateway.check_file(os.fstat(stream.fileno()))
        data = stream.read((1 << 20) + 1)
    if len(data) > 1 << 20:
        raise ValueError("Expected a small services file beside the organization directory")
    rows = []
    services.declarations(services.FILE, data.decode("utf-8"), rows)
    return rows


def bind(db, records, registered_services=()):
    """Expose only ownership labels on this graph connection, never principals or credentials."""
    from contextvoyage.change_evidence import restricted

    transaction = db.in_transaction
    verify_graph(records, db)
    # Restrict each repository to its own folder grants. Scanning every grant for
    # every repository would make organization-wide requests quadratic.
    grants = None
    if restricted(db):
        grants = {}
        for (p,) in db.execute("SELECT prefix FROM permitted"):
            grants.setdefault(p.partition("/")[0], []).append(p)
    rows = []
    catalog = records.entries if isinstance(records, Ownership) else repositories(records)
    registered = []
    for name, record in catalog.items():
        prefix = name + "/"
        prefixes = grants.get(name, []) if grants is not None else None
        if prefixes == []:
            continue
        if prefixes is None or prefix in prefixes:
            registered.append((name,))
        owners = ([record["primary"]] if record["primary"] else []) + record["contributors"]
        if owners:
            rows.append((name, json.dumps(["team:" + o for o in owners])))
        for path, owner in sorted(record["paths"].items()):
            full = prefix + path
            if prefixes is None or any(full.startswith(p) or p.startswith(full + "/") for p in prefixes):
                rows.append((full, json.dumps(["team:" + owner])))
    db.execute("CREATE TEMP TABLE IF NOT EXISTS org_owners(path TEXT PRIMARY KEY, owners TEXT)")
    db.execute("DELETE FROM org_owners")
    db.executemany("INSERT INTO org_owners VALUES(?,?)", rows)
    db.execute("CREATE TEMP TABLE IF NOT EXISTS org_registered(name TEXT PRIMARY KEY)")
    db.execute("DELETE FROM org_registered")
    db.executemany("INSERT INTO org_registered VALUES(?)", registered)
    if grants is not None:

        def visible(row):
            path = json.loads(row[0])["path"]
            return any(path.startswith(prefix) for prefix in grants.get(path.partition("/")[0], ()))

        registered_services = [row for row in registered_services if visible(row)]
    services.bind_registry(db, registered_services)
    digest = hashlib.sha256(
        json.dumps([sorted(rows), sorted(registered), sorted(registered_services)]).encode()
    ).hexdigest()
    db.execute("CREATE TEMP TABLE IF NOT EXISTS org_snapshot(digest TEXT)")
    db.execute("DELETE FROM org_snapshot")
    db.execute("INSERT INTO org_snapshot VALUES(?)", (digest,))
    if not transaction:
        db.commit()


def attach(db, state):
    if state:
        with store(state) as records:
            bind(db, records, registry(state))


def authorize(state, caller, allowed):
    with store(state) as records:
        return ceiling(records, caller, allowed), Ownership(installation(records), repositories(records))


def verify_graph(directory, db):
    worker = db.execute("SELECT value FROM metadata WHERE key='organization_worker'").fetchone()
    current = directory.installation if isinstance(directory, Ownership) else installation(directory)
    if worker and worker[0] != current:
        raise ValueError("The worker graph belongs to another organization")


def inventory(db, graph_db=None, *, visible=None, admin=True, managed=(), providers=()):
    """Reconcile the expected inventory with this host. Missing publications remain visible."""
    from datetime import datetime

    from contextvoyage.dashboard_views import freshness

    version, config = settings(db)
    directory = teams(db)
    catalog = repositories(db)
    jobs = {
        row[0]: dict(
            zip(("phase", "attempts", "due", "started", "finished", "revision", "error", "success"), row[1:])
        )
        for row in db.execute("SELECT * FROM queue")
    }
    if graph_db is not None:
        verify_graph(db, graph_db)
        if change_evidence.restricted(graph_db):
            full = {
                p.rstrip("/")
                for (p,) in graph_db.execute("SELECT prefix FROM permitted")
                if p.count("/") == 1
            }
            visible = full if visible is None else set(visible) & full
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='worker_analysis'").fetchone():
        for name, revision, files, errors in db.execute("SELECT * FROM worker_analysis"):
            if name in jobs and jobs[name]["revision"] == revision and (visible is None or name in visible):
                jobs[name]["analysis"] = analysis_health.worker(revision, files, errors)
    snapshot = freshness(graph_db) if graph_db is not None else {}
    indexed = {r["name"]: r for r in snapshot.pop("repositories", [])}
    now = int(time.time())
    rows = []
    used = set()
    for name in sorted(catalog.keys() | indexed.keys()):
        if visible is not None and name not in visible:
            continue
        entry = catalog.get(name, {})
        job = jobs.get(name)
        actual = indexed.get(name, {})
        status = actual.get("status", "missing")
        target = actual.get("target")
        if status == "indexed" and not actual.get("revision"):
            status = "missing"
        if job and job["revision"] and job["revision"] != actual.get("revision"):
            # A successful push does not mean the query host has applied it.
            if not target:
                target = job["revision"]
            if status in ("indexed", "missing"):
                status = "pending" if job["phase"] == "published" else "stale"
        checked = None
        if job and job["revision"] == actual.get("revision"):
            checked = job["success"]
        if checked is None and actual.get("published"):
            checked = int(datetime.fromisoformat(actual["published"].replace("Z", "+00:00")).timestamp())
        max_age = (config or {}).get("stale_after")
        if status == "indexed" and max_age and (not checked or not 0 <= now - checked <= max_age):
            status = "stale"
        assigned = entry.get("primary")
        if assigned:
            used.add(assigned)
        used.update(entry.get("contributors", []))
        used.update(entry.get("paths", {}).values())
        item = dict(
            name=name,
            registered=bool(entry),
            primary=assigned,
            contributors=entry.get("contributors", []),
            paths=entry.get("paths", {}),
            # A hub migration retains immutable provider IDs without moving Git jobs.
            managed=job is not None,
            enabled=entry.get("enabled", True),
            status=status,
            revision=actual.get("revision"),
            analysis=analysis_health.resolve(
                actual.get("revision"), actual.get("analysis"), (job or {}).get("analysis")
            ),
            target=target,
            uncertain=actual.get("uncertain", False),
            heads=actual.get("heads", []),
            checked=checked,
            job=job,
            operate=admin or assigned in managed,
        )
        if admin:
            item.update(
                provider=entry.get("provider"), project=entry.get("project"), access=entry.get("access", [])
            )
        rows.append(item)
    if not admin:
        config = {"name": config["name"]} if config else None
        directory = {key: dict(id=key, name=row["name"]) for key, row in directory.items() if key in used}
    return dict(
        version=version if admin else None,
        settings=config,
        admin=admin,
        teams=list(directory.values()),
        repositories=rows,
        graph=snapshot,
        providers=list(providers) if admin else [],
        counts=dict(
            teams=len(directory),
            registered=sum(r["registered"] for r in rows),
            unregistered=sum(not r["registered"] for r in rows),
            indexed=sum(r["registered"] and bool(r["revision"]) for r in rows),
            degraded=sum(r["analysis"]["status"] == "degraded" for r in rows),
            unknown=sum(bool(r["revision"]) and r["analysis"]["status"] == "unknown" for r in rows),
            stale=sum(r["status"] in ("stale", "rejected", "pending") for r in rows),
            unassigned=sum(not r["primary"] for r in rows),
            failed=sum(bool(r["job"] and r["job"]["phase"] == "failed") for r in rows),
            missing=sum(r["status"] == "missing" for r in rows),
            active=sum(bool(r["job"] and r["job"]["phase"] in ("running", "queued", "retry")) for r in rows),
        ),
    )
