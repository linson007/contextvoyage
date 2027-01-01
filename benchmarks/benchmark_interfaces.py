"""Check Commerce citations and measure cold CLI and stdio calls without running an agent."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from benchmarks.benchmark_explore import ROOT, private_environment, session
from contextvoyage.onboarding import create_sample

CASES = {
    "Who calls cancel_order?": ("py_calls", {("orders/tests/test_cancel.py", 4)}),
    "Which teams consume order.cancelled?": (
        "consumes",
        {("shipping/listener.py", 1), ("warehouse/release.py", 1)},
    ),
}


def benchmark():
    with TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        root = base / "commerce"
        create_sample(root)
        env = private_environment(base / "user")
        command = [sys.executable, str(ROOT / "engine.py")]
        home = ["--home", str(base / "private")]
        workspace = ["--workspace", str(root), *home]

        def cli(*args):
            return subprocess.check_output([*command, *args], cwd=root, env=env, text=True, timeout=60)

        cli(
            "init",
            "--only",
            "orders",
            "--only",
            "shipping",
            "--only",
            "warehouse",
            "--yes",
            "--client",
            "none",
            *home,
        )
        cli("connect", "codex", "--skill", *workspace)
        skill = root / ".agents/skills/contextvoyage/SKILL.md"
        rows = []
        for question, (relation, expected) in CASES.items():
            for interface in ("cli", "explore", "full"):
                start = monotonic()
                if interface == "cli":
                    text = cli("explore", question, *workspace)
                else:
                    flags = ["--explore"] if interface == "explore" else []
                    with session([*command, "serve", *workspace, *flags], root, env, root) as (client, _):
                        result = client.send(
                            2,
                            "tools/call",
                            {"name": "contextvoyage_explore", "arguments": {"query": question}},
                        )
                        text = result["content"][0]["text"]
                elapsed = monotonic() - start
                answer = json.loads(text)
                found = {(e["path"], e["line"]) for e in answer["evidence"] if e["relation"] == relation}
                if found != expected:
                    raise ValueError(f"{interface} {question} returned {found}, expected {expected}")
                rows.append(
                    {
                        "interface": interface,
                        "question": question,
                        "verified": len(found),
                        "answer_bytes": len(text.encode()),
                        "cold_ms": round(elapsed * 1000),
                    }
                )
        return {"skill_bytes": skill.stat().st_size, "calls": rows}


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
