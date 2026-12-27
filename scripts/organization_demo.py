"""Create disposable Commerce Git remotes and a private provider catalog."""

import argparse
import json
import os
import subprocess
from pathlib import Path

from depvoyage.web import sample


def create(home):
    home = home.resolve(strict=True)
    root = home / "shop"
    root.mkdir(mode=0o700)
    sample(root)
    projects = {}
    teams = {}
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_DATE": "1700000000 +0000",
        "GIT_COMMITTER_DATE": "1700000000 +0000",
    }
    for name in ("orders", "shipping", "warehouse"):
        repo = root / name
        git = ["git", "-C", str(repo), "-c", "user.name=Commerce", "-c", "user.email=demo@example.org"]
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "Commerce example"]):
            subprocess.run(git + args, env=env, check=True)
        projects[name] = repo.as_uri()
        teams["shop/" + name] = name.title()
    catalog = home / "catalog.json"
    with os.fdopen(os.open(catalog, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        json.dump(
            {"providers": {"shop": {"kind": "catalog", "repositories": projects, "teams": teams}}}, stream
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path, help="Empty temporary directory")
    create(parser.parse_args().home)
