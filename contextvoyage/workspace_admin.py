"""Deletion of private dashboard records. Never accept a filesystem path from a delete request."""

import hashlib
import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from tempfile import mkdtemp

from contextvoyage import onboarding


def repository_choices(workspace, key):
    """A root checkout can be included in a separate parent workspace, never widened silently."""
    root = workspace.catalog_entries().get(key)
    if not root:
        raise ValueError("Choose a saved local workspace.")
    path = onboarding.root_for(Path(root))
    if str(path) != root:
        raise ValueError("The workspace path has changed. Check the folder and reload.")
    sibling = None
    if (path / ".git").exists():
        sibling = path.name
        path = onboarding.root_for(path.parent)
        key = next((k for k, saved in workspace.catalog_entries().items() if saved == str(path)), None)
    choices = workspace.checkout_choices(path, key)
    if sibling and sibling not in choices["names"]:
        raise ValueError("Choose a parent containing the trusted Git checkouts to index together.")
    return dict(choices, root=str(path), sibling=sibling)


def regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
        raise ValueError("Expected a private workspace file. Check the dashboard storage directory.")
    return info


def deletion_preview(workspace, key):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{24}", key):
        raise ValueError("Choose a saved local workspace.")
    root = workspace.catalog_entries().get(key)
    if not root:
        raise ValueError("Workspace unavailable. Reload the list.")
    path = workspace.home / (key + ".sqlite")
    if any(
        p and Path(p).resolve() == path
        for p in (workspace.shared, workspace.directory, workspace.review_state)
    ):
        raise ValueError("This file is in use by a shared deployment.")
    state = [key, root]
    info = regular(path)
    for suffix in ("-wal", "-shm", "-journal"):
        if regular(Path(str(path) + suffix)) and not info:
            raise ValueError("The workspace database is missing. Check the remaining SQLite files.")
    if info:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            meta = dict(
                db.execute(
                    "SELECT key,value FROM metadata WHERE key IN ('mode','folder_selection','generation')"
                )
            )
            if meta.get("mode") != "filesystem" or "folder_selection" not in meta:
                raise ValueError("Only a managed workspace index can be deleted here.")
            state.extend([info.st_dev, info.st_ino, meta.get("generation")])
    job = path.with_suffix(".job")
    if regular(job):
        record = json.loads(job.read_text())
        if record.get("root") != root:
            raise ValueError("Workspace history does not match the selected folder.")
        state.append(record["id"])
    return dict(
        root=root,
        index=str(path) if info else None,
        bytes=info.st_size if info else 0,
        confirmation=hashlib.sha256(json.dumps(state).encode()).hexdigest(),
    )


def delete_workspace(workspace, key, confirmation):
    """Called under the root's refresh lock. Preserve the index if catalog publication fails."""
    preview = deletion_preview(workspace, key)
    if preview["confirmation"] != confirmation:
        raise ValueError("Workspace changed. Review the deletion again.")
    index = workspace.home / (key + ".sqlite")
    if preview["index"]:
        if workspace.reader:
            workspace.reader.close()
        # A WAL database with another reader cannot switch journal modes. Never
        # unlink its files from under an open reader, writer or watcher.
        with closing(sqlite3.connect(index.as_uri() + "?mode=rw", uri=True, timeout=0)) as db:
            if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("Close workspace clients and try again.")
            db.execute("BEGIN EXCLUSIVE")
            if any(Path(str(index) + suffix).exists() for suffix in ("-wal", "-journal")):
                raise ValueError("Close workspace clients before deleting the index.")
            # SQLite on macOS can retain an idle shared-memory file after
            # switching out of WAL mode. Hold the exclusive lock while moving
            # it with the index, including rollback on a catalog write failure.
            return discard(workspace, key, (index, Path(str(index) + "-shm"), index.with_suffix(".job")))
    return discard(workspace, key, (index.with_suffix(".job"),))


def discard(workspace, key, paths):
    # Keep any unrestored files in a private directory if rollback itself fails.
    tmp = Path(mkdtemp(prefix=".deleting-", dir=workspace.home))
    moved = []
    try:
        for path in paths:
            if regular(path):
                backup = tmp / path.name
                path.replace(backup)
                moved.append((path, backup))
        workspace.publish(key, None)
    except BaseException:
        for path, backup in reversed(moved):
            backup.replace(path)
        tmp.rmdir()
        raise
    for _, backup in moved:
        backup.unlink()
    tmp.rmdir()
    return {"key": key, "deleted": True}
