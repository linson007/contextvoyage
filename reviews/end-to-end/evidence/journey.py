"""Run with the path to a freshly installed contextvoyage binary."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

binpath = Path(sys.argv[1]).absolute()
with tempfile.TemporaryDirectory() as t:
    base = Path(t).resolve()
    home = base / "home"
    home.mkdir()
    env = dict(
        os.environ,
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    root = base
    report = {"step_ms": {}}

    def run(*args, expected=0, asjson=False, label=None):
        start = time.perf_counter()
        p = subprocess.run([binpath, *args], cwd=root, env=env, text=True, capture_output=True)
        if label:
            report["step_ms"][label] = round((time.perf_counter() - start) * 1000)
        assert p.returncode == expected, (args, p.stderr[-500:])
        return json.loads(p.stdout) if asjson else p.stdout + p.stderr

    run("sample", "commerce", label="sample")
    root = base / "commerce"
    repos = ["orders", "shipping", "warehouse"]
    heads = {
        r: subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root / r, text=True).strip()
        for r in repos
    }
    baseline = base / "baseline.json"
    baseline.write_text(json.dumps(dict(version=5, environment="prod", repositories=heads)))
    # Simulate developer who only has two checkouts.
    (root / "warehouse").rename(base / "warehouse")
    run("init", "--only", "orders", "--only", "shipping", "--yes", "--client", "none", label="init")
    report["doctor_warns_scope"] = "Wider coverage unknown" in run("doctor", label="doctor")

    def ask(q, **kwargs):
        return run("explore", q, "--workspace", root, asjson=True, **kwargs)

    q = "Who consumes order.cancelled?"
    answer = ask(q, label="first_answer")
    report["first_paths"] = sorted(set(e["path"] for e in answer["evidence"] if e["relation"] == "consumes"))
    report["no_flag_suggests_workspace"] = "--workspace" in run("explore", q, expected=2)
    for client in ["codex", "claude", "cursor"]:
        run("connect", client, "--both", label="connect_" + client)
        report[client + "_skill"] = client in run("connect", "--skill", "--status").lower()

    def draft():
        d = run(
            "team-review", "--baseline", baseline, "--workspace", root, "orders/api.py", "--json", asjson=True
        )
        return dict(
            pins={r["repository"]: r["status"] for r in d["baseline"]["repositories"]},
            gaps=d["gaps"],
            services=[g["service"] for g in d["impact"]["groups"]],
            complete=d["impact"]["complete"],
            working_tree=d["impact"]["analysis"]["working_tree"],
            summary_gaps=d["summary"]["gaps"],
            summary_state=d["summary"]["state"],
            limitations=d["snapshot_info"]["limitations"],
        )

    report["two"] = draft()
    for key, pins in [
        ("matched", dict(orders=heads["orders"], shipping=heads["shipping"])),
        ("diverged", dict(orders="a" * 40, shipping=heads["shipping"])),
        ("unlisted", dict(orders=heads["orders"])),
    ]:
        baseline.write_text(json.dumps(dict(version=5, environment="prod", repositories=pins)))
        report[key] = draft()
    baseline.write_text(json.dumps(dict(version=5, environment="prod", repositories=heads)))
    api = root / "orders/api.py"
    before = api.read_text()
    api.write_text(before.replace("order.cancelled", "order.voided"))
    report["edited"] = draft()

    def facts():
        a = ask(q)
        return dict(
            status=a["status"],
            gaps=a["gaps"],
            working_tree=a["analysis"]["working_tree"],
            subscriptions=[e["path"] for e in a["evidence"] if e["relation"] == "consumes"],
        )

    report["lookup_dirty"] = facts()
    review = run("review", "--mode", "compare", "--json", asjson=True, label="compare")
    report["compare"] = {k: review.get(k) for k in ("gaps", "summary")}
    report["compare_mentions_shipping"] = "shipping/listener.py" in json.dumps(review)
    run("refresh", label="refresh")
    report["refreshed"] = draft()
    api.write_text(before)
    (base / "warehouse").rename(root / "warehouse")
    run("init", "--only", "orders", "--only", "shipping", "--only", "warehouse", "--yes", "--client", "none")
    report["three"] = draft()
    report["paraphrases"] = {}
    for prompt in [
        "Who calls cancel_order?",
        "Where is cancel_order called from?",
        "Which functions call cancel_order?",
        "Show usages of cancel_order",
        "Who calls cancel_order()?",
        "Find callers of cancel_order",
        "What invokes cancel_order?",
        "Who calls cancel_order in the tests?",
        "who calls `cancel_order`?",
    ]:
        a = ask(prompt)
        report["paraphrases"][prompt] = {
            "intent": a["intent"],
            "status": a["status"],
            "caller_edge": any(
                e["path"] == "orders/tests/test_cancel.py"
                and e["line"] == 4
                and e["relation"] in ("calls", "py_calls")
                for e in a["evidence"]
            ),
        }
    # New uncited file vs changed cited file.
    (root / "warehouse/another.py").write_text('@broker.subscriber("order.cancelled")\ndef audit(e): pass\n')
    report["added_uncited"] = facts()
    (root / "shipping/listener.py").write_text("def new_handler(e): pass\n")
    report["changed_cited"] = facts()
    run("refresh")
    report["after_refresh"] = facts()
    print(json.dumps(report, indent=2))
