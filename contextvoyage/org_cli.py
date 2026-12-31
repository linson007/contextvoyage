"""Private operator commands for a persistent Enterprise installation."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

from contextvoyage import governance, json_util, org_providers
from contextvoyage import organization as org


def register(actions):
    cmd = actions.add_parser("org", help="Onboard teams, manage repository ownership and run index jobs")
    cmd.add_argument("--state", type=Path, required=True, help="Private organization database")
    cmd.add_argument("--graph", type=Path, help="Synchronized graph to inspect")
    org_providers.options(cmd)
    commands = cmd.add_subparsers(dest="operation", required=True)
    for name in ("init", "settings"):
        setup = commands.add_parser(name, help="Configure the organization and scheduling defaults")
        setup.add_argument("name")
        setup.add_argument(
            "--administrator", dest="administrators", action="append", default=argparse.SUPPRESS
        )
        setup.add_argument("--interval", type=int, default=argparse.SUPPRESS)
        setup.add_argument("--stale-after", type=int, default=argparse.SUPPRESS)
        setup.add_argument(
            "--enforce-access", action=argparse.BooleanOptionalAction, default=argparse.SUPPRESS
        )
    team = commands.add_parser("team", help="Create or update one team")
    team.add_argument("id")
    team.add_argument("name")
    for role in ("owner", "member"):
        team.add_argument("--" + role, dest=role + "s", action="append", default=argparse.SUPPRESS)
    remove = commands.add_parser("remove-team", help="Remove an unreferenced team")
    remove.add_argument("id")
    repo = commands.add_parser("repo", help="Register a CI repository or a managed Git project")
    repo.add_argument("name")
    for arg in ("primary", "provider", "project"):
        repo.add_argument("--" + arg, default=argparse.SUPPRESS)
    repo.add_argument("--contributor", dest="contributors", action="append", default=argparse.SUPPRESS)
    repo.add_argument("--access", action="append", default=argparse.SUPPRESS)
    repo.add_argument(
        "--paths", type=Path, help="JSON mapping of relative paths to teams", default=argparse.SUPPRESS
    )
    repo.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=argparse.SUPPRESS)
    bulk = commands.add_parser("import", help="Atomically import a JSON directory or provider selection")
    bulk.add_argument("file", type=Path)
    discover = commands.add_parser("discover", help="List Git provider teams or repositories for review")
    discover.add_argument("provider")
    discover.add_argument("--kind", choices=("teams", "repositories"), default="repositories")
    assign = commands.add_parser("assign", help="Assign repositories to one primary team")
    assign.add_argument("primary", help="Team ID or - to clear the assignment")
    assign.add_argument("names", nargs="+")
    for name in ("queue", "cancel"):
        item = commands.add_parser(name, help="Manage pending indexing jobs")
        group = item.add_mutually_exclusive_group(required=True)
        group.add_argument("--all", action="store_true")
        group.add_argument("--repo", dest="names", action="append")
    worker = commands.add_parser("worker", help="Process queued Git jobs and scheduled refreshes")
    worker.add_argument("--parallel", type=int, choices=range(1, 17), default=4)
    worker.add_argument("--watch", type=int, metavar="SECONDS", help="Keep polling for due work")
    worker.add_argument(
        "--allow-local", action="store_true", help="Permit approved file URLs in a private catalog"
    )
    commands.add_parser("show", help="Compare the directory with the query host")
    commands.add_parser(
        "enable-code-search", help="Retain searchable source in the private local worker graph"
    )
    events = commands.add_parser("audit", help="Read the latest administration events")
    events.add_argument("--before", type=int)
    events.add_argument("--limit", type=int, default=100)


def read(path):
    return json.loads(json_util.read_artifact(path), object_pairs_hook=json_util.unique)


def run(args):
    state, op = args.state, args.operation
    data = {
        k: v
        for k, v in vars(args).items()
        if k
        not in (
            "action",
            "operation",
            "state",
            "graph",
            "integrations",
            "checkout_root",
            "db",
            "views",
            "allow",
            "view",
            "trace_service",
            "directory",
        )
    }
    if args.checkout_root:
        if op not in ("worker", "discover"):
            raise ValueError("Use --checkout-root with discover or worker")
        args.integrations = org_providers.CheckoutRoot(args.checkout_root.expanduser().resolve(strict=True))
    if op == "worker":
        from contextvoyage import org_worker

        return org_worker.command(args)
    if op == "enable-code-search":
        from contextvoyage import org_worker

        if args.graph or args.integrations:
            raise ValueError("Enable code search on the private local worker graph using --state")
        return org_worker.enable_code_search(state)
    if op == "discover":
        return {args.kind: org_providers.discover(args.integrations, args.provider, args.kind)}
    if op in ("audit", "show"):
        with org.store(state) as db:
            if op == "audit":
                return org.audit(db, **data)
            path = args.graph or org.graph_path(state)
            with governance.snapshot(path) if args.graph or path.exists() else nullcontext() as graph_db:
                return org.inventory(db, graph_db)
    with org.store(state, create=op == "init", write=True) as db:
        if op in ("init", "settings"):
            return org.mutate(db, "configure", data)
        if op == "team":
            return org.mutate(db, "teams", {"teams": [data]})
        if op == "repo":
            if "paths" in data:
                data["paths"] = read(data["paths"])
            return org.mutate(db, "repositories", {"repositories": [data]})
        if op == "import":
            document = read(args.file)
            org.fields(document, [], ["teams", "repositories"])
            if not document:
                raise ValueError("Supply teams or repositories")
            return {
                key: org.mutate(db, key, {key: document[key]})
                for key in ("teams", "repositories")
                if key in document
            }
        if op == "assign" and args.primary == "-":
            data["primary"] = None
        if op in ("queue", "cancel") and data.pop("all"):
            phases = (
                ("queued", "retry")
                if op == "cancel"
                else ("queued", "retry", "failed", "indexed", "published", "cancelled")
            )
            data["names"] = [
                name for name, phase in db.execute("SELECT name,phase FROM queue") if phase in phases
            ]
            if not data["names"]:
                return {"changed": []}
        return org.mutate(db, op.replace("-", "_"), data)
