"""Move operator records between Enterprise installations without copying a source index."""

import hashlib
import json
import os
import re
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import gateway, governance, hub, json_util, org_providers
from contextvoyage import organization as org

FORMAT = "contextvoyage-enterprise-v1"
REVIEWS = "reviews.sqlite"
GRAPH = "graph.sqlite"
DIGEST = re.compile("[0-9a-f]{64}")
INSTALLATION = re.compile("[0-9a-f]{32}")


def rows(db, sql):
    return [list(row) for row in db.execute(sql)]


def has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def directory_data(db):
    version, settings = org.settings(db)
    if not settings:
        raise ValueError("Set up the organization before transferring it")
    if db.execute("SELECT 1 FROM queue WHERE phase='running'").fetchone():
        raise ValueError("Wait for indexing to finish and stop the worker")
    return dict(
        installation=org.installation(db),
        version=version,
        settings=settings,
        teams=list(org.teams(db).values()),
        repositories=list(org.repositories(db).values()),
        retired=rows(db, "SELECT name,provider,project FROM retired_sources ORDER BY name")
        if has_table(db, "retired_sources")
        else [],
        events=rows(db, "SELECT serial,at,actor,action,target,version FROM events ORDER BY serial"),
    )


def review_data(db):
    governance.current(db)
    return dict(
        plans=rows(db, "SELECT version,at,document FROM plans ORDER BY version"),
        bindings=rows(db, "SELECT version,installation FROM directory_requirements ORDER BY version")
        if has_table(db, "directory_requirements")
        else [],
        decisions=rows(
            db,
            """SELECT version,repo,serial,at,actor,stage,evidence,bundle FROM decisions
               ORDER BY version,repo,serial""",
        ),
    )


def pins(records, path):
    """Capture applied revisions, never a pending or rejected manifest in place of applied facts."""
    gateway.check_file(path.lstat(), private=True)
    with governance.snapshot(path) as db:
        inventory = org.inventory(records, db)
        graph = inventory["graph"]
        if graph["mode"] != "hub" or not graph["synced"]:
            raise ValueError("Use a synchronized graph or the dedicated Enterprise worker graph")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        manifest = json.loads(metadata["hub_manifest"], object_pairs_hook=json_util.unique)
        local = "organization_worker" in metadata
        commits, bundles = {}, {}
        for row in inventory["repositories"]:
            name, revision = row["name"], row["revision"]
            if row["job"] and row["job"]["phase"] not in ("indexed", "published", "paused"):
                raise ValueError("Resolve unfinished or failed indexing jobs before transfer")
            if not row["registered"] or row["status"] != "indexed" or not revision:
                raise ValueError("Resolve missing, unregistered, pending, rejected or stale repositories")
            entry = manifest.get(name)
            if not entry or entry[1] != revision or not DIGEST.fullmatch(entry[2]):
                raise ValueError("Applied revision and publication manifest disagree")
            commits[name] = revision
            if not local:
                bundles[name] = entry[2]
        if commits.keys() != manifest.keys():
            raise ValueError("The publication manifest differs from the visible inventory")
        return dict(environment=graph["environment"], local=local, revisions=commits, bundles=bundles)


def counts(data):
    return dict(
        teams=len(data["directory"]["teams"]),
        repositories=len(data["directory"]["repositories"]),
        plans=len(data["reviews"]["plans"]) if data["reviews"] else 0,
        decisions=len(data["reviews"]["decisions"]) if data["reviews"] else 0,
    )


def export(state, output, *, graph=None, reviews=None):
    """Export only known fields. Keep source, policy files, credentials and worker caches on the host."""
    with org.store(state) as db:
        directory = directory_data(db)
        snapshot = pins(db, graph or org.graph_path(state))
        history = None
        if reviews:
            with governance.store(reviews) as decisions:
                history = review_data(decisions)
                validate_reviews(history, directory["installation"])
    data = dict(format=FORMAT, directory=directory, graph=snapshot, reviews=history)
    payload = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    if len(payload) > json_util.MAX_ARTIFACT:
        raise ValueError("Enterprise transfer exceeds 128 MiB")
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "transfer"
        with os.fdopen(os.open(staging, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staging, output)
    return dict(sha256=hashlib.sha256(payload).hexdigest(), **counts(data))


def validate_reviews(history, installation):
    org.fields(history, ["plans", "bindings", "decisions"])
    plans = {}
    for version, stamp, document in history["plans"]:
        plan = governance.validate(json.loads(document, object_pairs_hook=json_util.unique))
        governance.instant(stamp)
        if type(version) is not int or plan["version"] != version or version in plans:
            raise ValueError("Invalid release history")
        plans[version] = plan
    if not plans:
        raise ValueError("No registered release")
    for version, identity in history["bindings"]:
        if type(version) is not int or version not in plans or identity != installation:
            raise ValueError("Release history belongs to another directory")
    previous = {}
    for version, name, serial, stamp, actor, stage, evidence, bundle in history["decisions"]:
        governance.instant(stamp)
        key = version, name
        if (
            type(version) is not int
            or version not in plans
            or name not in plans[version]["repositories"]
            or actor not in plans[version]["repositories"][name]["reviewers"]
            or type(serial) is not int
            or serial != previous.get(key, 0) + 1
            or stage not in governance.STAGES
            or not isinstance(evidence, str)
            or len(evidence) > 1000
            or (bundle is not None and not DIGEST.fullmatch(bundle))
            or (stage == "verified" and (not evidence.strip() or not bundle))
        ):
            raise ValueError("Invalid review history")
        previous[key] = serial


def read(path, digest):
    if path == Path("-"):
        raw = sys.stdin.buffer.read(json_util.MAX_ARTIFACT + 1)
        if len(raw) > json_util.MAX_ARTIFACT:
            raise ValueError("Enterprise transfer exceeds 128 MiB")
    else:
        raw = org_providers.private(path, json_util.MAX_ARTIFACT)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Transfer digest mismatch. Verify the original operator's SHA-256")
    data = json.loads(raw, object_pairs_hook=json_util.unique)
    org.fields(data, ["format", "directory", "graph", "reviews"])
    if data["format"] != FORMAT:
        raise ValueError("Unsupported Enterprise transfer format")
    state = data["directory"]
    org.fields(state, ["installation", "settings", "teams", "repositories", "retired", "events", "version"])
    if (
        not INSTALLATION.fullmatch(state["installation"])
        or type(state["version"]) is not int
        or state["version"] < 1
    ):
        raise ValueError("Invalid directory identity or version")
    snapshot = data["graph"]
    org.fields(snapshot, ["environment", "local", "revisions", "bundles"])
    names = {entry["name"] for entry in state["repositories"]}
    if (
        type(snapshot["local"]) is not bool
        or not isinstance(snapshot["environment"], str)
        or (snapshot["environment"] and not hub.ENVIRONMENT.fullmatch(snapshot["environment"]))
        or names != snapshot["revisions"].keys()
        or not all(hub.REVISION.fullmatch(rev) for rev in snapshot["revisions"].values())
        or snapshot["bundles"].keys() != (set() if snapshot["local"] else names)
        or not all(DIGEST.fullmatch(value) for value in snapshot["bundles"].values())
    ):
        raise ValueError("Invalid transfer revision inventory")
    if data["reviews"] is not None:
        validate_reviews(data["reviews"], state["installation"])
    return data


def restore_directory(path, data, target):
    """Recreate through the directory validators. Never import SQL or a worker's successful job status."""
    with org.store(path, create=True, write=True) as db:
        org.configure(db, data["settings"])
        db.execute("UPDATE directory SET version=?,installation=?", (data["version"], data["installation"]))
        for entry in data["teams"]:
            team = org.team_record(entry)
            db.execute("INSERT INTO teams VALUES(?,?)", (team["id"], json.dumps(team)))
        if data["repositories"]:
            org.save_repositories(db, data["repositories"])
        if target == "hub":
            # Reserve the original name/provider pair. Only the external publisher can send new facts.
            db.execute("DELETE FROM queue")
        if data["retired"]:
            db.execute(org.RETIRED_SOURCES)
            for name, provider, project in data["retired"]:
                org.identifier(name, hub.REPOSITORY)
                if provider is not None:
                    org.identifier(provider, org.PROVIDER)
                    org.identifier(project)
                elif project is not None:
                    raise ValueError("Invalid retired provider")
                if db.execute(
                    "SELECT 1 FROM repositories WHERE name=? OR (provider=? AND project=?)",
                    (name, provider, project),
                ).fetchone():
                    raise ValueError("Retired source conflicts with an active registration")
                db.execute("INSERT INTO retired_sources VALUES(?,?,?)", (name, provider, project))
        for serial, at, actor, action, subject, version in data["events"]:
            if (
                not all(type(n) is int and n > 0 for n in (serial, at, version))
                or version > data["version"]
                or (actor not in ("worker", "operator") and not org.ACTOR.fullmatch(actor))
                or not all(
                    isinstance(s, str) and s.isprintable() and len(s) <= 128 for s in (action, subject)
                )
            ):
                raise ValueError("Invalid directory history")
            db.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?)", (serial, at, actor, action, subject, version)
            )
        if directory_data(db) != data:
            raise ValueError("Directory round trip mismatch")


def restore_reviews(path, history):
    with governance.store(path, create=True, write=True) as db:
        db.executemany("INSERT INTO plans VALUES(?,?,?)", history["plans"])
        if history["bindings"]:
            db.execute(governance.DIRECTORY_REQUIREMENTS)
            db.executemany("INSERT INTO directory_requirements VALUES(?,?)", history["bindings"])
        db.executemany("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?)", history["decisions"])
        if review_data(db) != history:
            raise ValueError("Release history round trip mismatch")


def verify(data, directory, target, *, graph=None):
    state = directory / org.DEFAULT_FILENAME
    graph = graph or (directory / GRAPH if target == "hub" else org.graph_path(state))
    expected = data["graph"]
    with org.store(state) as db:
        current = directory_data(db)
        # A local rebuild appends job events. All original audit entries must still match.
        current["events"] = current["events"][: len(data["directory"]["events"])]
        if current != data["directory"]:
            raise ValueError("Restored organization differs from the export")
        actual = pins(db, graph)
    if actual["local"] != (target == "local"):
        raise ValueError("Wrong graph type for this target")
    if actual["environment"] != expected["environment"] or actual["revisions"] != expected["revisions"]:
        raise ValueError("Restored environment or revisions differ from the export")
    if not expected["local"] and actual["bundles"] != expected["bundles"]:
        raise ValueError("Signed bundle identities changed. Recover the original publications")
    result = dict(verified=True, target=target, **counts(data))
    if data["reviews"]:
        reviews = directory / REVIEWS
        with governance.store(reviews) as db:
            if review_data(db) != data["reviews"]:
                raise ValueError("Restored reviews differ from the export")
        # A successful migration is independent of the current release decision.
        result["release"] = governance.status(reviews, graph, organization=state)["decision"]
    return result


def restore(data, output, target, *, sync=False):
    if target not in ("local", "hub"):
        raise ValueError("Choose a local worker or a signed hub")
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a new destination. Existing installations cannot be overwritten")
    if target == "local" and (not data["graph"]["local"] or sync):
        raise ValueError("Use target hub for signed publications, including a local SQLite hub")
    if target == "local" and any(
        not row["enabled"] or not row["provider"] for row in data["directory"]["repositories"]
    ):
        raise ValueError("Rebuilding a local graph requires enabled, managed Git registrations")
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "installation"
        staging.mkdir(mode=0o700)
        restore_directory(staging / org.DEFAULT_FILENAME, data["directory"], target)
        if data["reviews"]:
            restore_reviews(staging / REVIEWS, data["reviews"])
        if sync:
            target_store = hub.configured_store()
            try:
                with closing(hub.Store(target_store)) as store:
                    hub.sync(store, staging / GRAPH, data["graph"]["environment"] or None)
            except ImportError:
                raise
            except Exception as exc:
                if not target_store.startswith(("postgres://", "postgresql://")):
                    raise
                raise ValueError("Cannot synchronize the PostgreSQL publication store") from exc
            result = verify(data, staging, target)
        else:
            result = dict(verified=False, target=target, **counts(data))
        # Reserve the destination exclusively. Publish only complete, checked files.
        output.mkdir(mode=0o700)
        try:
            staging.rename(output)
        except BaseException:
            output.rmdir()
            raise
    return result
