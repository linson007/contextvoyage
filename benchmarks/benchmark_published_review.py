"""One local checkout against a signed publication, through the portal and CLI.

The publisher transport and ASGI requests stay in process. A generated issuer
authorizes the test principal. Run with the identity extra and a trusted CLI.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from contextvoyage import governance, hub
from tests.test_enterprise_transfer import Hybrid
from tests.test_governance import READ, application, request


def browser_check(command, root, local, env, app, token, grant, names):
    """Run the installed private UI on loopback and route portal requests to this fixture."""
    from scripts.portal_demo import exchange

    script = Path(__file__).resolve().parents[1] / "site" / "check-handoff.cjs"
    argv = [*command, "web", "--workspace", root, "--home", local, "--port", "0", "--no-browser"]
    with subprocess.Popen(argv, cwd=root, env=env, text=True, stdout=subprocess.PIPE) as dashboard:
        try:
            assert dashboard.stdout.readline().startswith("Open this private link")
            url = dashboard.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            with subprocess.Popen(
                ["node", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
            ) as browser:
                calls = []
                recorded = []
                try:
                    print(json.dumps(dict(url=url, token=token)), file=browser.stdin, flush=True)
                    for line in browser.stdout:
                        request_data = json.loads(line)
                        if "completed" in request_data:
                            recorded = request_data["completed"]
                            break
                        if "scope" in request_data:
                            count = request_data["scope"]
                            assert count in (3, 2, 1)
                            grant(names[:count])
                            response = {"scoped": count}
                        else:
                            if request_data["method"] == "POST":
                                rpc = json.loads(request_data["body"])
                                assert set(rpc) == {"method", "params", "jsonrpc"}
                                method = rpc["method"]
                                assert method in ("registry", "published_evidence")
                                keys = {"generation", "version"} if method == "published_evidence" else set()
                                assert set(rpc["params"]) == keys
                                calls.append(method)
                            response = asyncio.run(exchange(app, request_data))
                        print(json.dumps(response), file=browser.stdin, flush=True)
                    if browser.wait(timeout=10) != 0:
                        raise RuntimeError("Browser handoff failed")
                finally:
                    if browser.poll() is None:
                        browser.terminate()
                assert calls == ["registry", "published_evidence"] * 3
                assert recorded == [2, 1, 0]
                return dict(visible=recorded, private=0, portal_calls=calls, local_requests_only=True)
        finally:
            dashboard.terminate()


def exercise(case, command, browser=False):
    case.send(case.names)
    replica = case.home / "replica.sqlite"
    with closing(hub.Store(case.server)) as store:
        hub.sync(store, replica)
    governance.register(case.policy, case.plan)
    # Keep the synthetic issuer, replace its sample release with real signed publications.
    auth = case.home / "identity"
    auth.mkdir()
    app, sign, _ = application(auth)
    _, ceiling, audit = app.paths
    app.paths = (replica, ceiling, audit)
    app.review_state = case.policy
    token = sign("lead", READ)
    assert request(app, token, "published_evidence")[0] == 403
    app.review_evidence = True
    root = case.home / "local"
    shutil.copytree(case.source.root / "orders", root / "orders")
    local = case.home / "index"
    fixture = case.home / "fixture"
    fixture.mkdir()
    env = dict(
        HOME=str(fixture),
        PATH=os.environ["PATH"],
        XDG_CONFIG_HOME=str(fixture / "config"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        LANG="en_US.UTF-8",
    )

    def cli(*args, status=0):
        result = subprocess.run(
            [*command, *args, "--home", local],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            cwd=root,
        )
        if result.returncode != status:
            raise ValueError(result.stderr[-250:])
        return result.stderr if status else result.stdout

    cli("init", "--yes", "--client", "none")
    (saved,) = local.glob("*.sqlite")
    with closing(sqlite3.connect(saved)) as db:
        assert set(p.split("/")[0] for (p,) in db.execute("SELECT path FROM files")) == {"orders"}

    def digest():
        return hashlib.sha256(saved.read_bytes()).digest()

    original = digest()
    path = "orders/api.py"
    publisher = root / path
    secret = "checkout.unpublished"
    old = publisher.read_text()
    proposed = old.replace("order.cancelled", secret)
    assert secret in proposed
    publisher.write_text(proposed)
    artifact = case.home / "outside-workspace.json"
    records = []

    def grant(allowed):
        ceiling.write_text(json.dumps({"users": {str(os.geteuid()): allowed}}))

    def download(allowed):
        grant(allowed)
        code, registry = request(app, token)
        assert code == 200
        pin = dict(version=registry["version"], generation=registry["evidence_generation"])
        code, result = request(app, token, "published_evidence", pin)
        assert code == 200 and secret not in str(result)
        doc = result["document"]
        assert hashlib.sha256(doc.encode()).hexdigest() == result["sha256"]
        assert all(name not in doc for name in set(case.names) - set(allowed))
        return pin, result

    def compare(label, response, expected, *flags, state="matched_base", gap=None, partial=False):
        artifact.write_text(response["document"])
        args = [
            "review",
            "--file",
            path,
            "--published-evidence",
            str(artifact),
            "--evidence-sha256",
            response["sha256"],
            *flags,
        ]
        report = json.loads(cli(*args, "--json"))
        dual = report["published_comparison"]
        assert dual["status"] == state and dual["offline"], label
        if gap:
            assert report["summary"]["state"] == "UNKNOWN" and gap in report["summary"]["gaps"], label
            assert gap in report["snapshot_info"]["limitations"], label
        groups = dual["published"]["groups"]
        seen = sorted(g["service"] for g in groups)
        assert seen == expected
        for g in groups:
            for cite in g["citations"]:
                # Verify every published digest and line against a separate copy of the committed source.
                raw = (case.source.root / cite["path"]).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == cite["digest"]
                assert "order.cancelled" in raw.decode().splitlines()[cite["line"] - 1]
        assert dual["local_proposal"]["current_consumers"] == (None if partial else 0), label
        assert dual["local_proposal"]["partial"] == partial, label
        assert "offline_published_snapshot" in report["snapshot_info"]["limitations"]
        text = cli(*args)
        count = "unavailable" if partial else "0"
        assert "Offline snapshot" in text and "current visible consumers " + count in text
        if state != "matched_base":
            assert "cannot be matched" in text
        assert all(name in text for name in expected)
        assert all(
            name not in text and name not in json.dumps(report)
            for name in case.names[1:]
            if name not in expected
        )
        assert digest() == original
        records.append(
            dict(
                action=label,
                local=dual["local_proposal"]["current_consumers"],
                partial=partial,
                relevant_gap=gap,
                prior=seen,
                exact_citations=sum(len(g["citations"]) for g in groups),
                status=dual["status"],
                summary=report["summary"]["state"],
                offline=dual["offline"],
                mode=dual["local_proposal"]["mode"],
                removed=path in dual["local_proposal"]["deleted"],
            )
        )
        return dual

    pin, broad = download(case.names)
    compare("private rename", broad, ["shipping", "warehouse"])
    grant(case.names[:2])
    assert request(app, token, "published_evidence", pin)[0] == 400
    narrow_pin, narrow = download(case.names[:2])
    compare("restricted view", narrow, ["shipping"])
    _, own = download(case.names[:1])
    compare("own repository", own, [])
    handoff = None
    if browser:
        handoff = browser_check(command, root, local, env, app, token, grant, case.names)
        assert digest() == original
    extra = "orders/private_replacement.py"
    (root / extra).write_text(proposed)
    result = compare(
        "additional untracked proposal",
        narrow,
        ["shipping"],
        "--file",
        extra,
        gap="published_scope_differs",
    )
    assert result["local_proposal"]["additional_paths"] == [extra]
    assert result["local_proposal"]["added"] == [extra] and extra not in str(result["published"])
    (root / extra).unlink()
    publisher.write_text("def unfinished(")
    compare("failed parse", narrow, ["shipping"], gap="parse_errors", partial=True)
    # Existing copies cannot be revoked after download. Mark as offline on every subsequent read.
    grant(["shipping"])
    assert request(app, token, "published_evidence", narrow_pin)[0] == 403
    publisher.unlink()
    compare("offline deletion with earlier narrow copy", narrow, ["shipping"])
    assert records[-1]["removed"]
    subprocess.run(["git", "add", "--", "api.py"], env=env, cwd=root / "orders", check=True)
    publisher.write_text(old)
    compare("staged deletion despite restored working copy", narrow, ["shipping"], "--staged")
    assert records[-1]["removed"] and records[-1]["mode"] == "staged"
    # Only change HEAD in the disposable developer copy. Keep the bytes identical.
    # A matching file digest alone does not prove that the release was selected.
    repo = root / "orders"
    previous = subprocess.check_output(["git", "rev-parse", "HEAD"], env=env, cwd=repo, text=True).strip()
    subprocess.run(["git", "add", "--", "api.py"], env=env, cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Sample",
            "-c",
            "user.email=sample@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-qm",
            "Private branch advances",
        ],
        env=env,
        cwd=repo,
        check=True,
    )
    publisher.write_text(proposed)
    compare(
        "private HEAD moved", narrow, ["shipping"], state="different_base", gap="published_different_base"
    )
    compare("explicit release base", narrow, ["shipping"], "--base", previous)
    assert case.push.call_count == 3 and secret not in audit.read_text() and extra not in audit.read_text()
    outcomes = [json.loads(line)["outcome"] for line in audit.read_text().splitlines()]
    assert len(outcomes) == 9 + (6 if browser else 0)
    return dict(
        checkout_count=1,
        published_count=3,
        no_private_publications=True,
        audit_count=len(outcomes),
        browser=handoff,
        disabled_by_default=True,
        old_scope_pin_rejected=True,
        fresh_export_denied_after_revocation=True,
        local_index_unchanged=True,
        rows=records,
    )


def run(command, browser=False):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    case = Hybrid()
    try:
        case.setUp()
        return exercise(case, command, browser)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, help="Trusted installed ContextVoyage executable")
    parser.add_argument(
        "--browser", action="store_true", help="Also transfer the portal file to a private Chrome dashboard"
    )
    args = parser.parse_args()
    command = (
        [args.cli.resolve()]
        if args.cli
        else [sys.executable, Path(__file__).resolve().parents[1] / "engine.py"]
    )
    print(json.dumps(run(command, args.browser), indent=2))
