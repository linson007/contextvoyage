"""Operator tools for local installations and shared Enterprise deployments."""

import http.client
import json
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory


def register(actions):
    cmd = actions.add_parser("enterprise", help=__doc__)
    commands = cmd.add_subparsers(dest="operation", required=True)
    export = commands.add_parser("export", help="Write private operator records and revision pins")
    export.add_argument("--organization", required=True, type=Path)
    export.add_argument("--graph", type=Path, help="Synchronized graph (defaults to the local worker graph)")
    export.add_argument("--review-state", type=Path, help="Include registered plans and all review decisions")
    export.add_argument("--output", required=True, type=Path, help="New private transfer file")
    restore = commands.add_parser("restore", help="Restore records to a new private directory")
    verify = commands.add_parser("verify", help="Compare a rebuilt installation with the export")
    for item in (restore, verify):
        item.add_argument("transfer", type=Path)
        item.add_argument(
            "--sha256", required=True, help="Original digest obtained from the trusted operator"
        )
        item.add_argument(
            "--target", choices=("local", "hub"), required=True, help="Local Git worker or signed hub"
        )
    restore.add_argument("--output", required=True, type=Path, help="New installation directory")
    restore.add_argument(
        "--sync", action="store_true", help="Rebuild and verify from the configured signed hub store"
    )
    verify.add_argument(
        "--directory", dest="installation", required=True, type=Path, help="Restored installation directory"
    )
    verify.add_argument("--graph", type=Path, help="Override the default rebuilt graph location")
    publish = commands.add_parser(
        "publish", help="Sign and send selected committed facts from local Git checkouts"
    )
    publish.add_argument("--organization", required=True, type=Path)
    publish.add_argument("--checkout-root", required=True, type=Path)
    publish.add_argument(
        "--integrations", required=True, type=Path, help="Private HTTPS publisher configuration"
    )
    publish.add_argument(
        "--repo", action="append", required=True, help="Approved local registration (repeatable)"
    )
    ready = commands.add_parser("ready", help="Check synchronized graph availability on a query host")
    ready.add_argument("--graph", type=Path, required=True, action="append")
    ready.add_argument("--port", type=int, help="Also require the local gateway listener on this port")
    ready.add_argument(
        "--max-age", type=int, default=0, help="Maximum seconds since sync, 0 permits an older snapshot"
    )


def publish(state, root, integrations, names):
    """Run explicitly selected jobs separately from the installation's local queue and graph."""
    from contextvoyage import checkouts, hub, org_providers, org_worker, web
    from contextvoyage import organization as org

    config = org_providers.configuration(integrations)
    if config["providers"] or "publish" not in config:
        raise ValueError("Supply an empty providers object and explicit publish settings for local Git")
    source = org_providers.CheckoutRoot(root.expanduser().resolve(strict=True))
    saved = web.saved_checkout_source(state)
    if saved and source != saved:
        raise PermissionError("Use the original approved checkout parent")
    local = org_providers.configuration(source)
    names = org.identifiers(names, hub.REPOSITORY)
    if not names:
        raise ValueError("Select repositories to publish")
    with org.store(state) as db:
        entries = org.repositories(db)
        indexed = dict(db.execute("SELECT name,revision FROM queue WHERE phase='indexed'"))
    # Validate every source and key binding before the first network operation.
    signers = {}
    for name in names:
        entry = entries.get(name)
        if not entry or not entry["enabled"] or entry["provider"] != "local" or entry["project"] != name:
            raise ValueError("Select an enabled registration from the original local Git parent")
        org_providers.clone_url(local, entry, allow_local=True)
        head = checkouts.run("-C", str(source.root / name), "rev-parse", "HEAD", protocols="file")
        if indexed.get(name) != head:
            raise ValueError(f"Index and check the current commit of {name} before publishing")
        signers[name] = org_worker.publisher(config, entry)
    applied = {}
    with TemporaryDirectory() as temp:
        for name in names:
            header, payload, _ = org_worker.build(Path(temp), local, entries[name], True)
            if indexed[name] != header["revision"]:
                raise ValueError(f"Checkout changed while preparing {name}")
            org_worker.publish(config, entries[name], payload, header, signer=signers[name])
            applied[name] = header["revision"]
    return {"published": applied}


def ready(paths, max_age):
    from contextvoyage.governance import instant, snapshot

    if max_age < 0:
        raise ValueError("Choose a nonnegative sync age")
    for path in paths:
        with snapshot(path) as db:
            fields = dict(
                db.execute(
                    "SELECT key,value FROM metadata WHERE key IN ('mode','organization_worker','hub_synced_at')"
                )
            )
            if (
                fields.get("mode") != "hub"
                or "organization_worker" in fields
                or not fields.get("hub_synced_at")
            ):
                raise ValueError("Expected a synchronized hub graph")
            age = (datetime.now(timezone.utc) - instant(fields["hub_synced_at"])).total_seconds()
            if max_age and not 0 <= age <= max_age:
                raise ValueError("Check hub synchronization age")
    return {"ready": True}


def run(args):
    if args.operation == "ready":
        if args.port is not None:
            import socket

            if not 1 <= args.port <= 65535:
                raise ValueError("Expected a local gateway port")
            with socket.create_connection(("127.0.0.1", args.port), timeout=2):
                pass
        return ready(args.graph, args.max_age)
    if args.operation == "publish":
        return publish(args.organization, args.checkout_root, args.integrations, args.repo)
    from contextvoyage import transfer

    if args.operation == "export":
        return transfer.export(args.organization, args.output, graph=args.graph, reviews=args.review_state)
    data = transfer.read(args.transfer, args.sha256)
    if args.operation == "restore":
        return transfer.restore(data, args.output, args.target, sync=args.sync)
    return transfer.verify(data, args.installation, args.target, graph=args.graph)


def dispatch(args, parser):
    if args.directory or args.db or args.views or args.view or args.trace_service or args.allow:
        parser.error("Use the options after enterprise and its subcommand")
    try:
        print(json.dumps(run(args), indent=2))
    except (
        OSError,
        ValueError,
        sqlite3.Error,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        IndexError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))
    except ImportError:
        parser.error("Install contextvoyage[hub] for PostgreSQL and signed publication")
    except (subprocess.SubprocessError, http.client.HTTPException):
        parser.error("Check the approved Git parent and HTTPS publisher endpoint")
