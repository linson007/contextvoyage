"""Private browser onboarding. Only CLI-selected paths can supply managed Git sources."""

import os
import sys
import threading
from contextlib import closing
from pathlib import Path

from contextvoyage import (
    dashboard_browse,
    folders,
    init_setup,
    onboarding,
    org_providers,
    org_worker,
    organization,
    web,
)


def start(args):
    """Keep noninteractive use explicit and fall back before creating any local state."""
    if not args.web and (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")):
        return False
    try:
        server = web.DashboardServer(("127.0.0.1", 0), web.Handler)
    except OSError:
        if args.web:
            raise
        return False
    with server, closing(dashboard_browse.Reader()) as reader:
        setup = Setup(args.home, args.root, reader)
        server.workspace = setup
        try:
            return web.serve(server, "setup", sys.stdout.isatty(), fallback=not args.web)
        finally:
            setup.stop.set()


class Setup:
    """Allow a single deployment choice per server, then use the normal dashboard API."""

    def __init__(self, home, root, reader):
        self.home = home.expanduser().resolve()
        self.root = root
        self.parent = (root or Path.cwd()).expanduser().resolve()
        self.directory = self.home / organization.DEFAULT_FILENAME
        self.reader = reader
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.workspace = self.target = None

    def run(self, action, key="demo", value="", args=None):
        if action in ("setup", "choose"):
            with self.lock:
                if self.target:
                    return self.target
                if action == "setup":
                    return {
                        "deployments": init_setup.deployment_options(),
                        "root": str(self.parent),
                        "directory": str(self.directory),
                        "existing": self.directory.exists(),
                        "local": self.parent != self.parent.parent and not (self.parent / ".git").exists(),
                    }
                return self.choose(args)
        if not self.workspace:
            raise ValueError("Choose Teams or Enterprise first.")
        return self.workspace.run(action, key, value, args)

    def choose(self, args):
        organization.fields(args, ["deployment"], ["local"])
        mode = args["deployment"]
        local = args.get("local", False)
        if mode not in ("teams", "enterprise") or type(local) is not bool or (local and mode != "enterprise"):
            raise ValueError("Choose a valid deployment and Git source.")
        workspace = web.Workspace(self.home)
        if mode == "teams":
            root = onboarding.root_for(self.root, workspace.repos.values())
            saved = next((k for k, path in workspace.repos.items() if str(root) == path), None)
            pick = not saved and not (root / ".git").exists() and any(folders.children(root).values())
            target = {"key": saved or "demo", "page": "repos", "root": str(root), "pick": pick}
        else:
            if local:
                source = org_providers.CheckoutRoot(self.parent)
                if not source.projects():
                    raise ValueError(
                        "No eligible Git checkouts in this folder. Disable local indexing or run init from their parent."
                    )
                workspace.integrations = source
            with organization.store(self.directory, create=not self.directory.exists(), write=True) as db:
                if local and any(
                    r["provider"] not in (None, "local") for r in organization.repositories(db).values()
                ):
                    raise ValueError("Use the original provider configuration for this directory.")
            workspace.directory = self.directory
            workspace.shared = org_worker.local_graph(self.directory)
            target = {"key": "shared", "page": "directory"}
            if local:
                web.save_checkout_source(self.directory, source)
                web.start_worker(workspace, self.stop, web.DASHBOARD_WORKER_SECONDS)
        workspace.reader = self.reader
        self.workspace = workspace
        self.target = target
        return target
