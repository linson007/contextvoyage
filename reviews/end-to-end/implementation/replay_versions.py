"""Test a trusted wheel on explicit Python interpreters. Run from the project root with uv and mcp."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
CONTROL = Path(__file__).resolve().parents[1] / "evidence"
sys.path.insert(0, str(ROOT))
from benchmarks.benchmark_mcp_sdk import run_all


def exercise(executable, wheel, folder):
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(folder),
        "LANG": "en_US.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "XDG_CONFIG_HOME": str(folder / "config"),
        "UV_CACHE_DIR": str(folder / "cache"),
        "UV_OFFLINE": "1",
        "UV_PYTHON_DOWNLOADS": "never",
    }

    def invoke(*args):
        return subprocess.check_output(args, text=True, cwd=ROOT, env=env, timeout=240)

    runtime = invoke(executable, "-c", "import platform; print(platform.python_version())").strip()
    print("Checking", runtime, file=sys.stderr, flush=True)
    onboarding = json.loads(invoke(executable, "-m", "benchmarks.benchmark_onboarding", "--wheel", wheel))
    assert onboarding["python"] == runtime
    root = folder / "candidate"
    invoke("uv", "venv", "--no-project", "--no-config", "--python", executable, root)
    interpreter = root / "bin/python"
    invoke("uv", "pip", "install", "--no-deps", "--no-index", "--no-config", "--python", interpreter, wheel)
    cli = root / "bin/contextvoyage"
    assert invoke(interpreter, "-c", "import platform; print(platform.python_version())").strip() == runtime
    report = invoke(sys.executable, CONTROL / "journey.py", cli)
    path = folder / "replay.json"
    path.write_text(report)
    assert "Consistent summaries verified" in invoke(
        sys.executable, CONTROL / "check_baseline.py", "--expect-fixed", path
    )
    session = json.loads(report)
    assert session["doctor_warns_scope"] and session["first_paths"] == ["shipping/listener.py"]
    sdk = asyncio.run(run_all(cli))
    return {
        "python": runtime,
        "onboarding": onboarding,
        "summaries": {
            key: session[key]["summary_state"]
            for key in ("matched", "three", "two", "diverged", "unlisted", "edited", "refreshed")
        },
        "sdk": sdk,
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("interpreters", nargs="+")
    args = parser.parse_args()
    for executable in args.interpreters:
        with TemporaryDirectory() as folder:
            result = exercise(executable, args.wheel.resolve(), Path(folder).resolve())
        print(json.dumps(result), flush=True)
