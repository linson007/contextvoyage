"""Rehearse moving a trusted local wheel to a different executable path. Use disposable settings."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

CLIENTS = {
    "claude": (".mcp.json", ".claude", "--explore", "Explore", 1),
    "codex": (".codex/config.toml", ".agents", "--compact", "Compact", 12),
    "cursor": (".cursor/mcp.json", ".cursor", "--review-tools", "Review", 8),
}
OTHER = {"mcpServers": {"notes": {"command": "other-server"}}, "setting": "π"}
ORIGINAL = '# Preserve this comment.\n[project]\nmode="review"\n'


def exercise(folder, executable, wheel):
    home = folder / "home"
    home.mkdir()
    work = folder / "commerce sample"
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "LANG": "en_US.UTF-8",
        "XDG_CONFIG_HOME": str(home / "config"),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "PYTHONNOUSERSITE": "1",
        "UV_OFFLINE": "1",
        "UV_CACHE_DIR": str(home / "cache"),
        "UV_PYTHON_DOWNLOADS": "never",
    }

    def invoke(*cmd, cwd=home, rejected=None):
        result = subprocess.run(
            cmd, cwd=cwd, env=env, text=True, capture_output=True, timeout=120, check=False
        )
        if rejected:
            assert result.returncode == 2 and rejected in result.stderr, (
                rejected,
                result.returncode,
                result.stderr[-240:],
            )
        else:
            assert result.returncode == 0, (result.returncode, result.stderr[-240:])
        return result.stdout

    def install(label):
        folder = home / label
        invoke("uv", "venv", "--no-project", "--no-config", "--python", executable, folder)
        binary = folder / "bin/python"
        invoke("uv", "pip", "install", "--no-config", "--no-index", "--no-deps", "--python", binary, wheel)
        return folder / "bin/ctxv", invoke(
            binary, "-c", "import platform;print(platform.python_version())"
        ).strip()

    previous, version = install("previous")
    replacement, other = install("new location")
    assert other == version
    invoke(previous, "sample", work)
    invoke(previous, "init", "--yes", "--client", "none", "--only", "orders", "--only", "shipping", cwd=work)
    (index,) = (home / ".contextvoyage/dashboard").glob("*.sqlite")

    def digest():
        return hashlib.sha256(index.read_bytes()).digest()

    initial = digest()

    def connect(binary, *args, error=None):
        return invoke(binary, "connect", *args, cwd=work, rejected=error)

    def files():
        return [p.read_bytes() if p.is_file() else None for p in (*configs.values(), *skills.values())]

    def attach(binary):
        for client, (_, _, flag, _, _) in CLIENTS.items():
            connect(binary, client, "--both", flag)
        for target in configs.values():
            assert str(binary.parent / "python") in target.read_text()
        assert all(p.is_file() for p in skills.values())
        checked = connect(binary, *CLIENTS, "--verify")
        for _, _, _, profile, tools in CLIENTS.values():
            assert f"{profile} · {tools} tool" in checked
        caller = invoke(
            binary, "doctor", "--verify-caller", "cancel_order", "orders/tests/test_cancel.py:4", cwd=work
        )
        assert "Verified indexed caller" in caller and digest() == initial

    configs = {key: work / path for key, (path, *_) in CLIENTS.items()}
    skills = {key: work / v[1] / "skills/contextvoyage/SKILL.md" for key, v in CLIENTS.items()}
    for name, path in configs.items():
        path.parent.mkdir(exist_ok=True)
        path.write_text(ORIGINAL if name == "codex" else json.dumps(OTHER))
    connect(previous, "claude", "--verify", error="No matching claude project entry")
    connect(previous, "claude", "--upgrade", error="--skill --upgrade")
    connect(previous, "claude", "--skill", "--upgrade", error="Skill missing")
    merged = tuple(map(int, version.split(".")[:2])) >= (3, 11)
    config = configs["codex"]
    if not merged:
        before = files()
        connect(previous, "codex", "--both", error="Python 3.11+")
        assert files() == before
        # Older runtimes support a generated-only TOML file. Keep the synthetic original aside.
        config.rename(home / "prior.toml")
    attach(previous)
    before = files()
    # A different executable prevents an exact generated-TOML match. On 3.9/3.10 the
    # CLI then stops at its TOML-reader prerequisite, before comparing parsed entries.
    status = connect(replacement, "--status")
    assert status.count("Conflict ·") == len(CLIENTS)
    assert status.count("Preserved conflicting entry") == (3 if merged else 2)
    assert status.count("Python 3.11+") == (0 if merged else 1)
    for name in CLIENTS:
        error = "Python 3.11+" if name == "codex" and not merged else "Preserved conflicting entry"
        for action in ("--verify", "--remove"):
            connect(replacement, name, action, error=error)
            assert files() == before

    # A custom skill on the last client must stop the entire removal before the first write.
    local = skills["cursor"]
    saved = local.read_bytes()
    local.write_bytes(saved + b"\nA local note\n")
    custom = files()
    connect(previous, *CLIENTS, "--both", "--remove", error="Preserved different skill")
    assert files() == custom
    local.write_bytes(saved)
    assert files() == before

    for binary in (previous, replacement):
        if binary == replacement:
            attach(binary)
        assert "Changed 6" in connect(binary, *CLIENTS, "--both", "--remove")
        assert not any(p.exists() for p in skills.values())
        assert config.read_text() == (ORIGINAL if merged else "")
        assert all(json.loads(configs[k].read_text()) == OTHER for k in ("claude", "cursor"))
        assert digest() == initial
    return {
        "python": version,
        "codex": "merged" if merged else "preserved_then_generated_only",
        "profiles": {client: v[-1] for client, v in CLIENTS.items()},
        "caller_verified": 2,
        "conflicts": 6,
        "toml_reader_required": 0 if merged else 2,
        "initial_errors": 3,
        "customized_skill_prevented_removal": True,
        "preserved_settings": True,
        "index_unchanged": True,
        "disconnects": 2,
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
            row = exercise(Path(folder).resolve(), executable, args.wheel.resolve(strict=True))
        print(json.dumps(row), flush=True)
