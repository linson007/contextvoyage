"""Manage private checkout scopes and discard private indexes without touching Git."""

import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from contextvoyage import dashboard_browse, jobs, web


class WorkspaceAdmin(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.shop = base / "shop"
        self.home = base / "private"
        self.workspace = web.Workspace(self.home, demo=False)
        self.source = self.repo("orders", '@app.post("/cancel")\ndef cancel(): pass')
        self.key = self.workspace.add(self.shop, {"repos_only": True})["key"]
        self.index = self.home / (self.key + ".sqlite")

    def repo(self, name, text):
        (self.shop / name / ".git").mkdir(parents=True)
        path = self.shop / name / "api.py"
        path.write_text(text)
        return path

    def choices(self):
        return self.workspace.run("workspace_checkouts", self.key)

    def change(self, choices, names, **kwargs):
        args = dict(selection_id=choices["selection_id"], only=names, **kwargs)
        self.workspace.run("preview_scope", value=choices["root"], args=args)
        result = self.workspace.run("add", value=choices["root"], args=args)
        self.assertEqual(result["key"], self.key)

    def test_new_siblings_and_removing_last_checkout(self):
        consumer = self.repo("cart", 'def cart(): requests.post("http://orders/cancel")')
        choices = self.choices()
        self.assertEqual(choices["checked"], ["orders"])
        self.assertEqual(choices["names"], ["cart", "orders"])
        self.change(choices, choices["names"])
        self.assertEqual(self.workspace.run("dependency_map", self.key)["total"], 1)
        self.change(self.choices(), ["orders"])
        self.workspace.run("refresh", self.key)
        self.assertTrue(consumer.is_file())
        self.assertEqual(self.workspace.run("dependency_map", self.key)["total"], 0)
        self.change(self.choices(), [])
        self.workspace.run("refresh", self.key)
        self.assertEqual(self.workspace.workspace_details(self.key)["repositories"], {})
        self.assertEqual(self.workspace.selection(self.key)["only"], [])
        self.assertTrue(self.source.is_file())
        self.change(self.choices(), ["cart"])
        self.assertEqual(self.choices()["checked"], ["cart"])

    def test_single_checkout_keeps_private_index_and_uses_parent(self):
        other = self.workspace.add(self.source.parent, {})["key"]
        self.repo("cart", "pass")
        choices = self.workspace.run("workspace_checkouts", other)
        self.assertEqual(choices["sibling"], "orders")
        self.assertEqual(choices["root"], str(self.shop))
        self.change(choices, ["cart", "orders"])
        self.assertEqual(self.workspace.selection(other), {})
        self.assertEqual(self.workspace.catalog_entries()[other], str(self.source.parent))

    def test_preserve_non_git_folders_and_confirm_host_removal(self):
        (self.shop / "notes").mkdir()
        self.workspace.add(self.shop, {})
        self.repo("shipping", "pass")
        choices = self.choices()
        self.assertEqual(choices["checked"], ["orders"])
        self.assertEqual(choices["preserved"], [".", "notes"])
        self.change(choices, ["shipping"])
        self.assertEqual(self.workspace.selection(self.key)["only"], [".", "notes", "shipping"])
        self.workspace.add(
            self.shop,
            {"team_hosts": {"api.local": "orders", "ship.local": "shipping"}, "only": ["orders", "shipping"]},
        )
        self.source.parent.rename(self.shop.parent / "archived")
        choices = self.choices()
        self.assertEqual(choices["missing"], ["orders"])
        with self.assertRaisesRegex(ValueError, "host"):
            self.change(choices, ["shipping"])
        self.change(choices, ["shipping"], drop_hosts=["api.local"])
        self.assertEqual(self.workspace.selection(self.key)["team_hosts"], {"ship.local": "shipping"})

    def test_preserves_recursively_excluded_names(self):
        self.repo("private", "SECRET=1")
        self.repo("cart", "public_value=1")
        self.repo("cart/private", "SECRET=2")
        self.workspace.add(self.shop, {"exclude": ["private"]})
        choices = self.choices()
        self.assertEqual(choices["names"], ["cart", "orders"])
        self.assertEqual(choices["excluded"], ["private"])
        self.assertEqual(choices["excluded_checkouts"], ["private"])
        self.change(choices, ["cart"])
        self.assertEqual(self.workspace.selection(self.key)["exclude"], ["private"])
        self.assertFalse(self.workspace.run("search_code", self.key, args={"query": "SECRET"})["matches"])

    def preview(self):
        return self.workspace.run("deletion_preview", self.key)

    def delete(self, preview):
        return self.workspace.run(
            "delete_workspace", self.key, args={"confirmation": preview["confirmation"]}
        )

    def test_delete_only_private_managed_files_and_readd(self):
        another = self.workspace.add(self.source.parent, {})["key"]
        self.workspace.reader = dashboard_browse.Reader()
        self.addCleanup(self.workspace.reader.close)
        self.workspace.run("summary", self.key)
        before = self.source.read_bytes()
        preview = self.preview()
        self.assertEqual(preview["root"], str(self.shop))
        self.assertEqual(preview["index"], str(self.index))
        self.assertTrue(self.delete(preview)["deleted"])
        self.assertEqual(self.source.read_bytes(), before)
        self.assertTrue(self.source.with_name(".git").is_dir())
        self.assertEqual(list(self.home.glob(self.key + ".*")), [])
        self.assertEqual(self.workspace.catalog_entries(), {another: str(self.source.parent)})
        self.workspace.run("summary", another)
        with self.assertRaises(ValueError):
            self.delete(preview)
        new = self.workspace.add(self.shop, {})["key"]
        self.assertNotEqual(new, self.key)
        self.workspace.run("remove", new)
        self.assertTrue((self.home / (new + ".sqlite")).exists())

    def test_closed_sqlite_shared_memory_is_removed_with_rollback_support(self):
        # Apple's SQLite may keep -shm even after exclusive access and a
        # successful WAL -> DELETE transition on an otherwise idle workspace.
        with closing(sqlite3.connect(self.index)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
        sidecar = Path(str(self.index) + "-shm")
        sidecar.write_bytes(bytes(32768))
        sidecar.chmod(0o600)
        preview = self.preview()
        with patch.object(self.workspace, "publish", side_effect=OSError), self.assertRaises(OSError):
            self.delete(preview)
        self.assertTrue(sidecar.exists())
        self.workspace.run("summary", self.key)
        self.assertTrue(self.delete(self.preview())["deleted"])
        self.assertFalse(sidecar.exists())
        self.assertTrue(self.source.is_file())

    def test_stale_confirmation_active_index_and_rollback(self):
        preview = self.preview()
        with self.assertRaisesRegex(ValueError, "changed"):
            self.workspace.run("delete_workspace", self.key)
        with jobs.acquire(self.home, self.shop), self.assertRaises(jobs.Busy):
            self.delete(preview)
        self.workspace.run("refresh", self.key)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.delete(preview)
        preview = self.preview()
        with closing(sqlite3.connect(self.index)) as db:
            db.execute("BEGIN")
            db.execute("SELECT * FROM metadata").fetchall()
            with self.assertRaises(jobs.Busy):
                self.delete(preview)
        with patch.object(self.workspace, "publish", side_effect=OSError), self.assertRaises(OSError):
            self.delete(preview)
        self.workspace.run("summary", self.key)
        self.assertTrue(self.index.with_suffix(".job").is_file())
        self.assertTrue(self.delete(self.preview())["deleted"])

    def test_special_keys_shared_and_unmanaged_indexes_are_protected(self):
        for action in ("deletion_preview", "delete_workspace", "workspace_checkouts"):
            for target in ("demo", "shared", "../outside"):
                with self.subTest(action=action, target=target), self.assertRaises(ValueError):
                    self.workspace.run(action, target)
        self.workspace.shared = self.index
        with self.assertRaisesRegex(ValueError, "shared"):
            self.preview()
        self.workspace.shared = None
        with closing(sqlite3.connect(self.index)) as db:
            db.execute("DELETE FROM metadata WHERE key='folder_selection'")
            db.commit()
        with self.assertRaisesRegex(ValueError, "managed"):
            self.preview()
        self.assertTrue(self.index.exists())

    def test_file_links_are_never_followed(self):
        preview = self.preview()
        original = self.index.with_suffix(".backup")
        self.index.rename(original)
        for link in (os.symlink, os.link):
            link(original, self.index)
            with self.assertRaisesRegex(ValueError, "private workspace file"):
                self.delete(preview)
            self.index.unlink()
        self.assertTrue(original.is_file())
        # A missing index with orphaned WAL state must be inspected before removal.
        wal = Path(str(self.index) + "-wal")
        wal.touch()
        with self.assertRaisesRegex(ValueError, "remaining SQLite"):
            self.preview()
        wal.unlink()
        Path(str(self.index) + "-shm").unlink(missing_ok=True)
        self.assertIsNone(self.preview()["index"])
        self.assertTrue(self.delete(self.preview())["deleted"])
        self.assertTrue(original.is_file())
