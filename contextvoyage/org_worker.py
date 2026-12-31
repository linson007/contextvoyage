"""One crash-recoverable scheduling coordinator with bounded parallel Git indexers."""

import fcntl
import hashlib
import json
import os
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing, contextmanager, nullcontext
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import (
    analysis_health,
    change_evidence,
    checkouts,
    context,
    engine,
    gateway,
    hub,
    org_providers,
)
from contextvoyage import organization as org

MAX_ATTEMPTS = 3


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if path.is_symlink() or not path.is_dir() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError("Expected a private worker directory")
    return path


def cache(state):
    with org.store(state) as db:
        installation = org.installation(db)
    return private_dir(private_dir(state.with_name(state.name + ".worker")) / installation)


@contextmanager
def exclusive(path):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as handle:
        gateway.check_file(os.fstat(handle.fileno()), private=True)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Another coordinator is already running") from exc
        yield


def local_graph(state):
    """Use only the dedicated graph. Never direct a local worker at a signed publication replica."""
    path = org.graph_path(state)
    root = cache(state)
    with exclusive(root / "initialize.lock"):
        if not path.exists():
            with TemporaryDirectory(dir=path.parent) as temp:
                pending = Path(temp) / "graph"
                hub.prepare(pending)
                with closing(sqlite3.connect(pending)) as db, db:
                    db.execute("INSERT INTO metadata VALUES('organization_worker',?)", (root.name,))
                os.link(pending, path)
        gateway.check_file(path.lstat(), private=True)
        # The new hard link has no shared-memory sidecar. Some SQLite
        # builds need a writable handle to initialize WAL at the final path.
        # Forbid graph writes until the installation check succeeds.
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='organization_worker' AND value=?", (root.name,)
            ).fetchone():
                raise ValueError("Use the dedicated worker graph or specify a separate --graph for reads")
            engine.require_current_index(db)
    return path


def enable_code_search(state):
    """Opt in on the dedicated operator graph and queue previously indexed checkouts."""
    root = cache(state)
    with exclusive(root / "coordinator.lock"):
        path = local_graph(state)
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as graph, graph:
            with org.store(state, write=True) as records:
                org.verify_graph(records, graph)
                if not org.settings(records)[1]:
                    raise ValueError("Set up the organization before enabling code search")
                if context.active(graph):
                    return {"queued": 0}
                graph.execute("BEGIN IMMEDIATE")
                queued = [name for (name,) in records.execute("SELECT name FROM queue WHERE phase='indexed'")]
                context.configure(graph, True)
                graph.execute(
                    "INSERT OR REPLACE INTO metadata VALUES('generation',?)", (change_evidence.generation(),)
                )
                if queued:
                    org.mutate(records, "queue", {"names": queued})
                org.record_event(records, "operator", "enable_code_search", "organization")
        return {"queued": len(queued)}


def claim(state, limit, now, cutoff):
    """Claim one wave. Locks are released before doing any network or indexing work."""
    with org.store(state, write=True) as db:
        config = org.settings(db)[1]
        if not config:
            raise ValueError("Set up the organization before running a worker")
        interval = config["interval"]
        rows = db.execute(
            """SELECT q.name,r.record,q.phase,q.attempts FROM queue q JOIN repositories r USING(name)
               WHERE ((q.phase IN ('queued','retry') AND q.due<=?)
                  OR (?>0 AND q.phase IN ('indexed','published') AND q.finished<=?))
               ORDER BY q.due,q.name LIMIT ?""",
            (cutoff, interval, cutoff - interval, limit),
        ).fetchall()
        jobs = []
        for name, record, phase, attempts in rows:
            attempt = attempts + 1 if phase == "retry" else 1
            db.execute(
                """UPDATE queue SET phase='running',started=?,finished=NULL,attempts=?,error=NULL
                          WHERE name=?""",
                (now, attempt, name),
            )
            org.record_event(db, "worker", "running", name)
            jobs.append((json.loads(record), attempt))
        return jobs


def complete(state, entry, attempt, phase, revision=None, error=None, *, analysis=None):
    now = int(time.time())
    with org.store(state, write=True) as db:
        interval = org.settings(db)[1]["interval"]
        due = now + interval if interval else None
        if error:
            phase = "failed" if attempt >= MAX_ATTEMPTS else "retry"
            due = now + 60 * 2 ** (attempt - 1) if phase == "retry" else None
        db.execute(
            """UPDATE queue SET phase=?,due=?,finished=?,error=?,revision=coalesce(?,revision),
               success=coalesce(?,success) WHERE name=? AND phase='running'""",
            (phase, due, now, error, revision, None if error else now, entry["name"]),
        )
        if revision and analysis:
            db.execute("""CREATE TABLE IF NOT EXISTS worker_analysis(
                name TEXT PRIMARY KEY REFERENCES repositories(name), revision TEXT, files INTEGER, errors INTEGER)""")
            db.execute(
                "INSERT OR REPLACE INTO worker_analysis VALUES(?,?,?,?)",
                (entry["name"], revision, analysis["files"], analysis["parse_errors"]),
            )
        org.record_event(db, "worker", phase, entry["name"])
    return {
        "name": entry["name"],
        "phase": phase,
        "attempt": attempt,
        "revision": revision,
        "error": error,
        "analysis": analysis,
    }


def publisher(config, entry):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    settings = config["publish"]
    key = settings["keys"].get(entry["name"])
    org.fields(key, ["id", "file", "provider", "project"])
    if (entry["provider"], entry["project"]) != (key["provider"], key["project"]):
        raise PermissionError("Unexpected publisher source")
    private = hub.private_key(Path(key["file"]))
    if not isinstance(private, Ed25519PrivateKey) or not isinstance(key["id"], str) or not key["id"]:
        raise ValueError("Supply a publisher key ID and a private Ed25519 key")
    return key["id"], private


def publish(config, entry, payload, header, *, signer=None):
    signed = hub.seal(payload, *(signer or publisher(config, entry)))
    response = hub.push(config["publish"]["url"], signed)
    if (
        response.get("status") not in ("unchanged", "published")
        or response.get("revision") != header["revision"]
        or response.get("repository") != entry["name"]
    ):
        raise ValueError("Publication was not accepted")


def build(root, config, entry, allow_local, *, source=False):
    """Cache by immutable source identity. Only Git objects from committed HEAD are read."""
    name = entry["name"]
    url = org_providers.clone_url(config, entry, allow_local)
    work = private_dir(root / hashlib.sha256(json.dumps([name, url]).encode()).hexdigest())
    checkout = private_dir(work / "checkout")
    if (checkout / name).is_symlink() or (checkout / name / ".git").is_symlink():
        raise PermissionError("Checkout changed")
    target = work / "index.sqlite"
    if not target.exists():
        target.touch(mode=0o600, exist_ok=False)
    gateway.check_file(target.lstat(), private=True)
    checkouts.update(checkout, name, url, "file" if url.startswith("file:") else "https:ssh")
    with closing(sqlite3.connect(target)) as db:
        engine.index(db, checkout, True, code=source)
        payload = hub.export(db, checkout, name, source=source)
    header, rows = hub.load(payload)
    files = rows["files"]
    analysis = analysis_health.worker(
        header["revision"],
        len(files),
        sum(error is not None for _, _, error in files),
        analysis_health.coverage_kind(
            any(path.endswith(analysis_health.CODE) for path, _, _ in files),
            any(row[2] in analysis_health.CONTRACTS for row in rows["edges"]),
        )
        if files
        else None,
    )
    if "publish" in config:
        publish(config, entry, payload, header)
        return header, None, analysis
    return header, payload, analysis


def cycle(state, integrations, *, parallel=4, allow_local=False):
    """Recover interrupted jobs, build in parallel and resolve shared links once per batch."""
    if type(parallel) is not int or not 1 <= parallel <= 16:
        raise ValueError("Use 1 to 16 workers")
    config = org_providers.configuration(integrations)
    allow_local = allow_local or isinstance(integrations, org_providers.CheckoutRoot)
    root = cache(state)
    cutoff = int(time.time())
    results = []
    with exclusive(root / "coordinator.lock"), ThreadPoolExecutor(max_workers=parallel) as pool:
        with org.store(state, write=True) as db:
            for (name,) in db.execute("SELECT name FROM queue WHERE phase='running'").fetchall():
                org.record_event(db, "worker", "recovered", name)
            db.execute("UPDATE queue SET phase='queued',due=? WHERE phase='running'", (cutoff,))
        local = "publish" not in config
        graph = local_graph(state) if local else None
        source = False
        if local:
            with closing(sqlite3.connect(graph.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                source = context.active(db)
                registry = org.registry(state)
                row = db.execute("SELECT value FROM metadata WHERE key='hub_registry'").fetchone()
                previous = row[0] if row else hub.registry_digest(())
        with closing(hub.Store(root / "store.sqlite")) if local else nullcontext() as store:
            if local and previous != hub.registry_digest(registry):
                # An edited services file re-resolves links even when no repository is due.
                hub.sync(store, graph, source=source, registry=registry)
            while jobs := claim(state, 64, int(time.time()), cutoff):
                # Keep at most one payload per worker in memory, then resolve the batch together.
                pending = iter(jobs)
                applied = []
                while wave := list(islice(pending, parallel)):
                    futures = {
                        pool.submit(build, root, config, entry, allow_local, source=source): (entry, attempt)
                        for entry, attempt in wave
                    }
                    for future in as_completed(futures):
                        entry, attempt = futures[future]
                        try:
                            header, payload, analysis = future.result()
                            if local and store.put(header, payload) not in ("published", "unchanged"):
                                raise ValueError("Commit superseded")
                            applied.append((entry, attempt, header["revision"], analysis))
                        except Exception as exc:
                            # Do not persist remote messages, local paths, URLs, or Git stderr.
                            failure = (
                                "Git fetch failed"
                                if isinstance(exc, subprocess.SubprocessError)
                                else "Check source, index and publication settings"
                            )
                            results.append(complete(state, entry, attempt, None, error=failure))
                if not applied:
                    continue
                rejected = set()
                if local:
                    try:
                        rejected = set(hub.sync(store, graph, source=source, registry=registry)["rejected"])
                    except (sqlite3.Error, OSError, ValueError):
                        rejected = {entry["name"] for entry, _, _, _ in applied}
                for entry, attempt, revision, analysis in applied:
                    if entry["name"] in rejected:
                        results.append(
                            complete(state, entry, attempt, None, error="Graph synchronization failed")
                        )
                    else:
                        results.append(
                            complete(
                                state,
                                entry,
                                attempt,
                                "indexed" if local else "published",
                                revision,
                                analysis=analysis,
                            )
                        )
    return sorted(results, key=lambda row: row["name"])


def command(args):
    if args.graph:
        raise ValueError("The worker uses its dedicated local graph or signed publishing via --integrations")
    if args.watch is not None and not 1 <= args.watch <= 86400:
        raise ValueError("Choose a poll interval of 1 to 86400 seconds")
    try:
        while True:
            results = cycle(
                args.state, args.integrations, parallel=args.parallel, allow_local=args.allow_local
            )
            if not args.watch:
                if any(r["error"] for r in results):
                    print(json.dumps(results, indent=2))
                    raise SystemExit(2)
                return results
            if results:
                print(json.dumps(results), flush=True)
            time.sleep(args.watch)
    except KeyboardInterrupt:
        return None
