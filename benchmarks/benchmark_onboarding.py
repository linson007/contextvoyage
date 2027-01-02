"""Check the rendered two-repository quick start with a trusted candidate wheel.

Only fixed argument arrays can be run. Browser copy output is compared as
text. No shell, online install, active user settings or real project is used.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

FIRST = """contextvoyage sample commerce
cd commerce
contextvoyage init --only orders --only shipping --yes --client none
contextvoyage doctor --verify-caller cancel_order orders/tests/test_cancel.py:4
contextvoyage explore "Who consumes order.cancelled?" --workspace "$PWD"
contextvoyage team-review --workspace "$PWD" orders/api.py"""
MORE = """contextvoyage init --only orders --only shipping --only warehouse --yes --client none
contextvoyage review --file orders/api.py --mode before"""


def validate(blocks):
    if blocks != [FIRST, MORE]:
        raise ValueError("The copied Commerce walkthrough no longer matches the tested commands.")


def check(base, wheel):
    home = base / "home"
    home.mkdir()
    folder = base / "example project"
    folder.mkdir()
    root = folder / "commerce"
    binary = home / "bin"
    environment = dict(
        HOME=str(home),
        LANG="en_US.UTF-8",
        PYTHONNOUSERSITE="1",
        XDG_CONFIG_HOME=str(home / "config"),
        UV_TOOL_DIR=str(home / "tools"),
        UV_TOOL_BIN_DIR=str(binary),
        UV_CACHE_DIR=str(home / "cache"),
        PATH=str(binary) + os.pathsep + os.environ["PATH"],
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        NO_COLOR="1",
        TERM="dumb",
    )
    times = {}

    def run(stage, args, cwd=root, expected=0):
        tick = perf_counter()
        outcome = subprocess.run(
            args,
            env=environment,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
        )
        times[stage] = round((perf_counter() - tick) * 1000, 2)
        if outcome.returncode != expected:
            raise ValueError((stage, outcome.returncode, outcome.stderr[-240:]))
        return outcome.stderr if expected else outcome.stdout

    uv = subprocess.check_output(["uv", "--version"], env=environment, cwd=folder, text=True).split()[1]
    run(
        "install",
        [
            "uv",
            "tool",
            "install",
            "--offline",
            "--no-index",
            "--no-config",
            "--no-python-downloads",
            "--python",
            sys.executable,
            str(wheel),
        ],
        folder,
    )
    for name in ("contextvoyage", "ctxv"):
        assert (binary / name).is_file() and (home / "tools") in (binary / name).resolve().parents
    first = FIRST.splitlines()
    more = MORE.splitlines()

    def execute(stage, literal, cwd=root):
        args = shlex.split(literal)
        assert args[0] == "contextvoyage"
        return run(
            stage,
            [str(binary / "contextvoyage"), *(str(cwd) if arg == "$PWD" else arg for arg in args[1:])],
            cwd,
        )

    execute("sample", first[0], folder)
    assert first[1] == "cd commerce" and root.is_dir()
    setup = execute("select", first[2])
    assert "CLI only" in setup
    assert not any((root / p).exists() for p in (".mcp.json", ".codex/config.toml", ".cursor/mcp.json"))
    doctor = execute("doctor", first[3])
    assert "Verified indexed caller · orders/tests/test_cancel.py:4" in doctor
    assert "Wider coverage unknown" in doctor
    assert "No project MCP entry. This is expected" in doctor
    result = json.loads(execute("subscriber", first[4]))
    rows = [r for r in result["evidence"] if r["relation"] == "consumes"]
    assert [(r["path"], r["line"]) for r in rows] == [("shipping/listener.py", 1)]
    assert "warehouse" not in str(result)
    assert result["analysis"]["working_tree"] == "cited_files_checked"
    coverage = result["snapshot_info"]["coverage"]
    assert coverage["scope"] == "saved_selection" and coverage["inventory"] == "unknown"
    assert not coverage["working_tree_scanned"] and "uncited_files_unchecked" in result["gaps"]
    assert "order.cancelled" in (root / "shipping/listener.py").read_text().splitlines()[0]
    first_ms = round(sum(times.values()), 2)
    narrow = execute("narrow_review", first[5])
    assert "Previous consumers unavailable · 1 current consumer · visible index only" in narrow
    assert "team:shop/shipping" in narrow and "shipping/listener.py:1" in narrow
    assert "warehouse/release.py" not in narrow
    execute("expand", more[0])
    wider = execute("expanded_review", more[1])
    assert "Previous consumers unavailable · 2 current consumers · visible index only" in wider
    assert "warehouse/release.py:1" in wider and "shipping/listener.py:1" in wider
    assert "order.cancelled" in (root / "warehouse/release.py").read_text().splitlines()[0]
    publisher = root / "orders/api.py"
    source = publisher.read_text().splitlines()
    assert "await broker.publish(" in source[2]
    source[2] = "    pass"
    publisher.write_text("\n".join(source) + "\n")
    removed = execute("delete_publisher", "contextvoyage review --explain")
    assert "2 previous consumers · 0 current consumers" in removed
    for point in ("shipping/listener.py:1", "warehouse/release.py:1", "orders/tests/test_cancel.py"):
        assert point in removed, point
    publisher.write_text("def invalid(:\n")
    broken = execute("parse_error", "contextvoyage review --explain")
    assert "current consumers unavailable" in broken.lower()
    assert "0 current consumers" not in broken.lower()
    return dict(
        uv=uv,
        python=sys.version.split()[0],
        offline=True,
        first_ms=first_ms,
        first_ms_includes=["wheel_install", "four_commands"],
        scripted=True,
        times_ms=times,
        caller="orders/tests/test_cancel.py:4",
        first_subscriber="shipping/listener.py:1",
        added_subscriber="warehouse/release.py:1",
        visible_consumers=[1, 2, 0, None],
        previous_on_removal=2,
        no_agent_configured=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, help="Optional candidate wheel for the offline uv rehearsal")
    parser.add_argument(
        "--copied", action="store_true", help="Read two rendered code blocks as a JSON list on stdin"
    )
    args = parser.parse_args()
    if not __debug__ or not (args.copied or args.wheel):
        parser.error("Enable assertions and supply --copied or --wheel.")
    if args.copied:
        validate(json.load(sys.stdin))
    if args.wheel:
        if args.wheel.suffix != ".whl" or not args.wheel.is_file():
            parser.error("Supply one trusted local wheel")
        with tempfile.TemporaryDirectory() as tmp:
            data = check(Path(tmp).resolve(), args.wheel.resolve())
        print(json.dumps(dict(data, verified_copy=args.copied)))
