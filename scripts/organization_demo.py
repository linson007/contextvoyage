"""Create disposable Commerce Git remotes and a private provider catalog."""

import argparse
import json
import os
from pathlib import Path

from contextvoyage.onboarding import create_sample


def create(home):
    home = home.resolve(strict=True)
    root = home / "shop"
    repositories = ("orders", "shipping", "warehouse")
    create_sample(root, repositories)
    projects = {}
    teams = {}
    for name in repositories:
        repo = root / name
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
