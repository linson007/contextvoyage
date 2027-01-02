"""Read the argument parser and live MCP schemas without opening a workspace."""

import argparse
import json
from unittest.mock import patch

import tiktoken

from contextvoyage import engine


class Captured(Exception):
    pass


def capture(parser):
    global root
    root = parser
    raise Captured


with patch.object(argparse.ArgumentParser, "parse_args", capture):
    try:
        engine.main()
    except Captured:
        pass

commands = {}
aliases = {}


def visit(parser, path):
    seen = {}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                p = (path + " " + name).strip()
                if id(child) in seen:
                    aliases[p] = seen[id(child)]
                    continue
                seen[id(child)] = p
                commands[p] = [
                    a.option_strings[-1]
                    for a in child._actions
                    if a.option_strings and "--help" not in a.option_strings
                ]
                visit(child, p)


visit(root, "")
tok = tiktoken.get_encoding("o200k_base")
profiles = {}
for profile, args in [
    ("Explore", dict(explore=True)),
    ("Review", dict(review_tools=True)),
    ("Compact", dict(compact=True)),
    ("Full", {}),
]:
    answer = engine.dispatch(None, dict(jsonrpc="2.0", method="tools/list", id=1), **args)
    tools = answer["result"]["tools"]
    raw = json.dumps(answer, separators=(",", ":"))
    profiles[profile] = dict(
        count=len(tools),
        bytes=len(raw.encode()),
        tokens=len(tok.encode_ordinary(raw)),
        tools={t["name"]: list(t["inputSchema"]["properties"]) for t in tools},
    )
print(
    json.dumps(
        dict(
            commands=commands,
            aliases=aliases,
            help_lines=len(root.format_help().splitlines()),
            profiles=profiles,
        ),
        indent=2,
    )
)
