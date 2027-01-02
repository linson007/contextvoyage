"""Explicit project client checks and reversible changes. Never run entries from disk."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from contextvoyage import graph, onboarding
from contextvoyage.json_util import unique

# Bundled v1.1.84 and v1.1.85 skills. Leave unrecognized revisions and local edits alone.
KNOWN_SKILLS = frozenset(
    {
        "cf416f46c5efe3edd6b633c6e9214dc4c62628fe0a814e88757e004b3f9e52f7",
        "e3db8339d4a69a507c1b05da5a29ee0824355930886c8bedced65edd52406f63",
    }
)


def check(root, index, clients):
    """Recreate, list and validate the saved profiles from a trusted local launcher."""
    profiles = {}
    for name in clients:
        if not onboarding.configure(root, name, onboarding.server(index), check_only=True, profiles=profiles):
            raise ValueError(f"No matching {name} project entry. Use contextvoyage connect --status.")
    for name, profile in profiles.items():
        config = onboarding.server(
            index,
            compact=profile == "compact",
            review_tools=profile == "focused",
            explore=profile == "explore",
        )
        expected = {
            "compact": graph.COMPACT,
            "focused": graph.REVIEW_TOOLS,
            "explore": graph.EXPLORE_TOOLS,
            "full": graph.FUNCTIONS.keys(),
        }[profile]
        calls = [
            dict(
                id=1,
                method="initialize",
                params=dict(
                    protocolVersion="2025-06-18",
                    capabilities={},
                    clientInfo=dict(name="connect", version="1"),
                ),
            ),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/list", params={}),
        ]
        output = subprocess.check_output(
            [config["command"], *config["args"]],
            text=True,
            timeout=60,
            input="".join(json.dumps(dict(call, jsonrpc="2.0")) + "\n" for call in calls),
        )
        try:
            hello, reply = map(json.loads, output.splitlines())
            names = [t["name"] for t in reply["result"]["tools"]]
            if (
                hello["result"]["serverInfo"]["name"] != "contextvoyage"
                or reply["id"] != 2
                or len(names) != len(expected)
                or set(names) != set(expected)
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Unexpected local tool list for {name}. Check the installation.") from error
        print(
            f"{onboarding.CLIENT_NAMES[name]} · {profile_name(profile)} · {len(names)} "
            f"{'tool' if len(names) == 1 else 'tools'} · local stdio verified"
        )
    print(
        "Reload each client and confirm its visible tools and a known citation. This check runs the local server only."
    )


def profile_name(key):
    return "Review" if key == "focused" else key.title()


def plan_entry(root, client, index):
    profiles = {}
    path = onboarding.configure(root, client, onboarding.server(index), check_only=True, profiles=profiles)
    if not path:
        return None
    kind = profiles[client]
    expected = onboarding.server(
        index, compact=kind == "compact", review_tools=kind == "focused", explore=kind == "explore"
    )
    original = path.read_bytes()
    text = original.decode("utf-8")
    message = f"Preserved modified entry in {path}. Remove it manually after review."
    if client == "codex":
        generated = onboarding.toml_entry(expected)
        if text == generated:
            body = ""
        else:
            try:
                import tomllib
            except ImportError:
                raise ValueError("Use Python 3.11+ to edit an existing TOML file.")
            if text.count(generated) != 1:
                raise ValueError(message)
            before = tomllib.loads(text)
            if before["mcp_servers"].pop("contextvoyage", None) != expected:
                raise ValueError(message)
            body = text.replace(generated, "", 1)
            after = tomllib.loads(body)
            if not before["mcp_servers"] and "mcp_servers" not in after:
                before.pop("mcp_servers")
            if after != before:
                raise ValueError(message)
    else:
        doc = json.loads(text, object_pairs_hook=unique)
        if doc["mcpServers"].pop("contextvoyage", None) != expected:
            raise ValueError(message)
        body = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    return path, original, body.encode("utf-8")


def plan_skill(root, client, upgrade):
    path = onboarding.skill_path(root, client)
    if not path.exists():
        if upgrade:
            raise ValueError(f"Skill missing. Install it with ctxv connect {client} --skill.")
        return None
    original = path.read_bytes()
    current = onboarding.SKILL.read_bytes()
    if original != current and hashlib.sha256(original).hexdigest() not in KNOWN_SKILLS:
        raise ValueError(f"Preserved different skill at {path}. Compare with ctxv connect --skill --print.")
    return path, original, current if upgrade else None


def change(root, index, args):
    """Preflight the entire selection before changing any file. Leave directories and indexes in place."""
    planned = []
    for name in dict.fromkeys(args.client):
        if not args.skill:
            planned.append(plan_entry(root, name, index))
        if args.skill or args.both:
            planned.append(plan_skill(root, name, args.upgrade))
    count = 0
    for change in planned:
        if not change:
            continue
        path, original, content = change
        if original == content:
            continue
        if (
            any(p.is_symlink() for p in path.parents if p == root or root in p.parents)
            or path.is_symlink()
            or path.read_bytes() != original
        ):
            raise ValueError(f"File changed during setup. Recheck {path}.")
        if content is None:
            path.unlink()
        else:
            with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as out:
                out.write(content)
            try:
                os.replace(out.name, path)
            finally:
                Path(out.name).unlink(missing_ok=True)
        count += 1
        print("Upgraded" if args.upgrade else "Removed ContextVoyage configuration from", path)
    print(f"Changed {count} project files. Reload the selected clients. Local indexes are unchanged.")
