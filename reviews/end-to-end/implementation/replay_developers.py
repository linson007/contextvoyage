"""Two independent local indexes, one signed release. Run only against a trusted candidate wheel."""

import argparse
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contextvoyage import governance, hub
from tests.test_enterprise_transfer import Hybrid
from tests.test_governance import caller
from tests.test_hub import commit

TOOL = "contextvoyage_explore"
PATH = "orders/api.py"


def release(case):
    case.send(case.names)
    copy = case.home / "central.sqlite"
    with closing(hub.Store(case.server)) as store:
        hub.sync(store, copy)
    governance.register(case.policy, case.plan)
    return copy


def export(case, replica, folders, user):
    def read(action, args):
        with governance.store(case.policy) as state, closing(sqlite3.connect(replica)) as db:
            return governance.review(
                state,
                db,
                folders,
                {"impact_summary"},
                caller(user),
                False,
                action,
                args,
                evidence_origin="https://graph.example",
            )

    pins = read("registry", {})
    return read("published_evidence", {"version": pins["version"], "generation": pins["evidence_generation"]})


class Developer:
    def __init__(self, binary, case, replica, name, other, broad):
        self.binary = binary
        self.name, self.other, self.broad = name, other, broad
        self.topic = "private." + name
        base = case.home / name
        base.mkdir()
        # Give both users exactly the same visible workspace name.
        self.root = base / "commerce"
        self.home = base / "home"
        self.home.mkdir()
        self.env = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "PATH": os.environ["PATH"],
            "PYTHONNOUSERSITE": "1",
            "LANG": "en_US.UTF-8",
        }
        for service in ("orders", "shipping"):
            shutil.copytree(case.source.root / service, self.root / service)
        private = self.root / name
        private.mkdir()
        self.listener = private / "receiver.py"
        self.listener.write_text(
            f'@broker.subscriber("{self.topic}")\ndef receive(e): pass\n'
            f"def confirm_{name}(x): return x\ndef settle(x):\n    return confirm_{name}(x)\n"
        )
        commit(private, 1700000123)
        self.cli("init", "--yes", "--client", "none")
        self.evidence = base / "release.json"
        snapshot = export(case, replica, case.names if broad else ["orders"], "user" + name)
        self.evidence.write_text(snapshot["document"])
        self.digest = snapshot["sha256"]
        assert self.digest == sha256(self.evidence.read_bytes()).hexdigest()
        self.document = json.loads(snapshot["document"])
        self.visible = ["shipping", "warehouse"] if broad else []
        assert sorted(g["service"] for g in self.document["groups"]) == self.visible
        assert all(s not in snapshot["document"] for s in (name, other))
        assert sorted(self.document["repositories"]) == sorted(case.names if broad else ["orders"])
        publisher = self.root / PATH
        original = publisher.read_text()
        proposal = original.replace("order.cancelled", self.topic)
        assert self.topic in proposal
        compatible = original + "\n# keep the release event\n"
        publisher.write_text(compatible if broad else proposal)
        subprocess.run(["git", "add", "--", "api.py"], cwd=publisher.parent, env=self.env, check=True)
        publisher.write_text(proposal if broad else compatible)
        self.staged = self.index_bytes()
        self.working = publisher.read_bytes()
        assert self.staged != self.working
        self.argv = json.loads(self.cli("connect", "--print", "--explore"))["mcpServers"]["contextvoyage"]

    def index_bytes(self):
        return subprocess.check_output(["git", "show", ":api.py"], cwd=self.root / "orders", env=self.env)

    def cli(self, *args):
        return subprocess.check_output(
            [self.binary, *args], cwd=self.root, env=self.env, text=True, timeout=60
        )

    def review(self, staged):
        flags = ["--staged"] if staged else []
        report = json.loads(
            self.cli(
                "review",
                "--file",
                PATH,
                "--published-evidence",
                str(self.evidence),
                "--evidence-sha256",
                self.digest,
                "--json",
                *flags,
            )
        )
        assert self.other not in json.dumps(report)
        split = report["published_comparison"]
        assert split["status"] == "matched_base" and split["published"] == self.document
        local = split["local_proposal"]
        assert local["mode"] == ("staged" if staged else "working")
        assert local["current_consumers"] == 1 and not local["partial"]
        assert split["offline"] and "offline_published_snapshot" in report["snapshot_info"]["limitations"]
        comparison = report["consumer_comparison"]
        before = sorted({r["service"] for r in comparison["rows"] if r["previous"]})
        now = sorted({r["service"] for r in comparison["rows"] if r["current"]})
        expected = self.name if self.broad != staged else "shipping"
        assert before == ["shipping"] and now == [expected], (self.name, staged, before, now)
        assert report["summary"]["state"] == ("UNKNOWN" if expected == self.name else "REVIEW")
        assert report["summary"]["gaps"] == (["missing_owners"] if expected == self.name else [])
        citations = {site["path"] for group in report["impact"]["groups"] for site in group["evidence"]}
        assert (self.name + "/receiver.py" in citations) == (expected == self.name)
        assert self.index_bytes() == self.staged and (self.root / PATH).read_bytes() == self.working
        return {
            "mode": local["mode"],
            "published": self.visible,
            "private_previous": before,
            "private_current": now,
            "status": split["status"],
            "summary": report["summary"]["state"],
            "gaps": report["summary"]["gaps"],
        }

    async def check(self):
        from mcp import ClientSession, StdioServerParameters, stdio_client

        params = StdioServerParameters(**self.argv, cwd=self.root, env=self.env)
        async with (
            stdio_client(params) as streams,
            ClientSession(*streams, read_timeout_seconds=timedelta(seconds=45)) as api,
        ):
            await api.initialize()
            assert [t.name for t in (await api.list_tools()).tools] == [TOOL]

            async def evidence(line):
                answer = await api.call_tool(TOOL, {"query": "Who calls confirm_" + self.name + "?"})
                assert not answer.isError
                raw = answer.content[0].text
                assert self.other not in raw and "warehouse" not in raw
                data = json.loads(raw)
                if line is None:
                    assert "working_tree_changed" in data["gaps"] and data["source"] == "withheld_stale"
                    assert not data["snippets"]
                    return data["source"]
                rows = {(row["path"], row["line"], row["digest"]) for row in data["evidence"]}
                assert rows == {
                    (self.name + "/receiver.py", line, sha256(self.listener.read_bytes()).hexdigest())
                }, (self.name, line, rows)
                assert data["analysis"]["working_tree"] == "cited_files_checked"
                return line

            initial = await evidence(5)
            first = [await asyncio.to_thread(self.review, staged) for staged in (False, True)]
            self.listener.write_text("# local note\n" + self.listener.read_text())
            stale = await evidence(None)
            await asyncio.to_thread(self.cli, "refresh", "--workspace", str(self.root))
            moved = await evidence(6)
            second = [await asyncio.to_thread(self.review, staged) for staged in (False, True)]
            assert first == second
            return {
                "developer": self.name,
                "reads": [initial, stale, moved],
                "before": first,
                "after": second,
                "private_git_preserved": True,
                "cross_workspace_results": 0,
            }


async def run(binary):
    case = Hybrid()
    try:
        case.setUp()
        replica = release(case)
        before = sha256(replica.read_bytes()).digest()
        a = Developer(binary, case, replica, "refunds", "receipts", True)
        b = Developer(binary, case, replica, "receipts", "refunds", False)
        assert a.document["repositories"]["orders"] == b.document["repositories"]["orders"]
        results = await asyncio.gather(a.check(), b.check())
        assert sha256(replica.read_bytes()).digest() == before
        assert case.push.call_count == 3
        return {
            "developers": results,
            "shared_publications": 3,
            "duplicate_workspace_name": True,
            "replica_unchanged": True,
        }
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    options = parser.parse_args()
    print(json.dumps(asyncio.run(run(options.cli.resolve())), indent=2))
