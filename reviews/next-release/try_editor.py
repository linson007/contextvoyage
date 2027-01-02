"""Exercise the reference selector with an installed wheel, Git and synthetic Commerce data.

Run this file with python -I in a dedicated environment. The scripted decisions
show what the host sees. They do not measure an assistant. No model or network.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from selector import scoped_selector
from contextvoyage import __version__
from contextvoyage.explore_session import EditScope
from contextvoyage.site_review import review_sites


def exercise(base):
    home = base / "home"
    home.mkdir()
    folder = base / "commerce"
    env = dict(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        LANG="en_US.UTF-8",
        PATH=os.environ["PATH"],
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        NO_COLOR="1",
        TERM="dumb",
    )

    def cli(*args, location=folder):
        return subprocess.check_output(
            [sys.executable, "-I", "-m", "contextvoyage", *args],
            cwd=location,
            env=env,
            stdin=subprocess.DEVNULL,
            timeout=60,
            text=True,
        )

    cli("sample", "commerce", location=base)
    cli("init", "--only", "orders", "--only", "shipping", "--only", "warehouse", "--yes", "--client", "none")
    paths = {"shipping/listener.py", "warehouse/release.py"}
    requests = []

    def read():
        answer = json.loads(
            cli(
                "explore",
                "order.cancelled",
                "--sites",
                "consumers",
                "--source",
                "none",
                "--limit",
                "8",
                "--max_bytes",
                "16384",
                "--workspace",
                str(folder),
            )
        )
        assert not answer["snippets"]
        if answer["source"] == "withheld_stale":
            assert "working_tree_changed" in answer["gaps"] and not answer["sites"]
        else:
            assert answer["source"] == "omitted"
        assert {e["path"] for e in answer["evidence"]} == paths
        requests.append(answer["status"])
        return answer

    def run(instruction, scope, mode, expected, *, named=None, edit=None):
        calls = []

        def ask(policy, request, schema):
            calls.append(request)
            if len(calls) == 1:
                assert set(request) == {"request", "relationship"}
                assert mode in schema["properties"]["scope"]["enum"]
                if edit:
                    edit()
                return {"scope": mode}
            assert len(calls) == 2 and named
            assert all(set(row) == {"id", "at", "test_hint"} for row in request["lines"])
            matches = [row["id"] for row in request["lines"] if row["at"] == named + ":1"]
            assert len(matches) == 1
            return {"rows": matches}

        start = len(requests)
        policy = EditScope(scope)
        decision = review_sites(read, scoped_selector(instruction, ask), scope=lambda: policy)
        assert decision.status == expected
        assert len(requests) - start == (2 if expected == "selected" else 1)
        assert len(calls) == (0 if expected == "protected_only" else 2 if named else 1)
        for item in decision.evidence:
            assert item["line"] == 1 and policy.allows(item["path"])
        return sorted(item["path"] for item in decision.evidence)

    a, b = sorted(paths)
    policy = ("orders/",)
    assert run("Review all eligible subscribers.", policy, "all", "selected") == [a, b]
    assert run("Review Shipping alone.", policy, "only", "selected", named=a) == [a]
    assert run("Review every subscriber except Shipping.", policy, "except", "selected", named=a) == [b]
    assert run("Which subscriber ran at noon?", policy, "unavailable", "abstained") == []
    assert run("Review all eligible subscribers.", ("warehouse/",), "all", "selected") == [a]
    assert run("Review all eligible subscribers.", ("warehouse/", "shipping/"), None, "protected_only") == []

    def change():
        target = folder / a
        target.write_text("# edited during the review\n" + target.read_text())

    try:
        run("Review all eligible subscribers.", policy, "all", "selected", edit=change)
    except ValueError as error:
        assert "Evidence changed" in str(error)
    else:
        raise AssertionError("A stale selection survived the second read")
    assert requests == ["matched"] * 11 + ["incomplete"]
    return dict(
        package=__version__,
        scripted_cases=7,
        reads=len(requests),
        modes=["all", "only", "except", "unavailable"],
        protected_only=True,
        drift_rejected=True,
        snippets=0,
        stale_source="withheld_stale",
    )


if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit("Use python3 -I with assertions enabled and the release installed.")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(exercise(Path(directory).resolve()), indent=2))
