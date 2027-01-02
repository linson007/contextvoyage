"""Rehearse an in-place wheel upgrade and downgrade with disposable client settings.

Build the old wheel from v1.1.84 or v1.1.85 and the new wheel from this trusted checkout.
Each invocation creates its own environment, Git repositories and private home.
The target is a local exercise only. Never pass untrusted archives to pip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from contextvoyage import onboarding


def exercise(base, old, new):
    root = base / "my shop"
    home = base / "home"
    home.mkdir()
    prefix = home / "local"
    cli = prefix / "bin/ctxv"
    env = dict(
        HOME=str(home),
        LANG="en_US.UTF-8",
        PATH=str(prefix / "bin") + os.pathsep + os.environ["PATH"],
        XDG_CONFIG_HOME=str(home / "config"),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        PIP_NO_INDEX="1",
        PIP_CONFIG_FILE=os.devnull,
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PYTHONNOUSERSITE="1",
    )

    def run(*args, cwd=base, status=0):
        result = subprocess.run(
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120
        )
        if result.returncode != status:
            raise ValueError((Path(args[0]).name, args[1], result.returncode, result.stderr[-220:]))
        return result.stderr if status else result.stdout

    def install(wheel):
        run(
            prefix / "bin/python",
            "-m",
            "pip",
            "install",
            "--force-reinstall",
            "--no-index",
            "--no-deps",
            wheel,
        )
        with ZipFile(wheel) as archive:
            return archive.read("contextvoyage/skills/contextvoyage/SKILL.md")

    def call(*args, status=0):
        return run(cli, *args, cwd=root, status=status)

    def caller():
        result = json.loads(call("explore", "Who calls cancel_order?", "--workspace", str(root)))
        sites = [(r["path"], r["line"]) for r in result["evidence"]]
        assert sites == [("orders/tests/test_cancel.py", 4)] and "warehouse" not in str(result)

    run(sys.executable, "-I", "-m", "venv", prefix)
    previous = install(old)
    prior = run(cli, "--version").split()[-1]
    if prior not in ("1.1.84", "1.1.85"):
        raise ValueError("Use the v1.1.84 SQL control or v1.1.85 compatible-reader control")
    same_extractors = prior == "1.1.85"
    run(cli, "sample", root)
    (root / "orders/zone.sql").write_text("SELECT zone FROM trips;\n")
    call("init", "--only", "orders", "--only", "shipping", "--yes", "--client", "none")
    profiles = {
        "codex": ("--compact", "Compact", 12),
        "claude": ("--explore", "Explore", 1),
        "cursor": ("--review-tools", "Review", 8),
    }
    for name, (flag, _, _) in profiles.items():
        call("connect", name, "--both", flag)

    def settings():
        return {k: (root / onboarding.CLIENTS[k]).read_bytes() for k in profiles}

    def skills():
        return {k: onboarding.skill_path(root, k).read_bytes() for k in profiles}

    initial = settings()
    assert set(skills().values()) == {previous}
    (index,) = (home / ".contextvoyage/dashboard").glob("*.sqlite")

    def digest():
        return hashlib.sha256(index.read_bytes()).hexdigest()

    def verify(zone):
        caller()
        assert settings() == initial
        with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            paths = {p.split("/")[0] for (p,) in db.execute("SELECT path FROM files")}
            assert paths == {"orders", "shipping"}
            columns = db.execute(
                "SELECT dst FROM edges WHERE path='orders/zone.sql' AND rel='reads_column'"
            ).fetchall()
            assert columns == ([("column:~orders/trips.zone",)] if zone else []), columns
            marker = db.execute("SELECT value FROM metadata WHERE key='extractors'").fetchone()[0]
            return marker.split(":")[0]

    def scoped(before):
        if same_extractors:
            call("refresh", "--repo", "orders")
            assert verify(True) == index_format
        else:
            assert "full refresh" in call("refresh", "--repo", "orders", status=2).lower()
            assert digest() == before

    index_format = verify(same_extractors)
    old_bytes = digest()
    current = install(new)
    assert current != previous
    assert verify(same_extractors) == index_format and digest() == old_bytes
    assert set(skills().values()) == {previous}
    checked = call("connect", *profiles, "--verify")
    for _, name, count in profiles.values():
        assert f"{name} · {count} tool" in checked
    assert "Changed 3" in call("connect", *profiles, "--skill", "--upgrade")
    assert set(skills().values()) == {current}
    assert "Changed 0" in call("connect", *profiles, "--skill", "--upgrade")
    scoped(old_bytes)
    call("refresh")
    assert verify(True) == index_format and digest() != old_bytes
    assert "Verified indexed caller" in call(
        "doctor", "--verify-caller", "cancel_order", "orders/tests/test_cancel.py:4"
    )
    refreshed = digest()
    assert install(old) == previous
    assert verify(True) == index_format and digest() == refreshed
    scoped(refreshed)
    call("refresh")
    assert verify(same_extractors) == index_format
    # A package rollback cannot roll back separate project files.
    assert set(skills().values()) == {current}
    return dict(
        index_format=index_format,
        previous_build="v" + prior,
        versions_tested=2,
        saved_index_readable_both_ways=True,
        scoped_refresh_before_full_rejected_both_ways=not same_extractors,
        scoped_refresh_before_full_accepted_both_ways=same_extractors,
        failed_attempts_preserved_index=None if same_extractors else True,
        profile_counts={client: values[-1] for client, values in profiles.items()},
        original_mcp_files_unchanged=True,
        skill_upgrades=3,
        second_skill_upgrades=0,
        project_skills_survive_package_rollback=True,
        selected_repositories=["orders", "shipping"],
        caller="orders/tests/test_cancel.py:4",
        reads_zone_after_full_refresh=[same_extractors, True, same_extractors],
        previous_skill_sha256=hashlib.sha256(previous).hexdigest(),
        new_skill_sha256=hashlib.sha256(current).hexdigest(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    if not __debug__ or any(p.suffix != ".whl" or not p.is_file() for p in [args.previous, args.candidate]):
        parser.error("Enable assertions and provide two trusted local wheels")
    with tempfile.TemporaryDirectory() as tmp:
        print(
            json.dumps(
                exercise(Path(tmp).resolve(), args.previous.resolve(), args.candidate.resolve()), indent=2
            )
        )
