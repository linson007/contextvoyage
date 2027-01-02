"""Compare the current command contract with a trusted, unmodified v1 source tree."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine

ROOT = Path(__file__).resolve().parents[1]
ADDED = {
    "contextvoyage_explore": ["--brief", "--sites"],
    "review": ["--published-evidence", "--evidence-sha256", "--live-topics"],
    "doctor": ["--verify-caller"],
    "index": ["--timings", "--kotlin"],
    "init": ["--no-kotlin"],
    "refresh": ["--no-kotlin"],
    "connect": ["--verify", "--remove", "--upgrade"],
}


def inventory():
    class Done(Exception):
        pass

    parsers = []

    def capture(parser):
        parsers.append(parser)
        raise Done

    with patch.object(argparse.ArgumentParser, "parse_args", capture):
        try:
            engine.main()
        except Done:
            pass
    (top,) = parsers
    commands = {}
    aliases = {}

    def visit(parser, path):
        settings = {}
        for a in parser._actions:
            if isinstance(a, argparse._SubParsersAction):
                names = {}
                for name, child in a.choices.items():
                    name = (path + " " + name).strip()
                    if id(child) in names:
                        aliases[name] = names[id(child)]
                    else:
                        names[id(child)] = name
                        visit(child, name)
                continue
            key = a.option_strings[-1] if a.option_strings else a.dest
            settings[key] = dict(
                flags=a.option_strings,
                dest=a.dest,
                nargs=a.nargs,
                required=a.required,
                kind=type(a).__name__,
                default=a.default,
                options=list(a.choices) if a.choices else None,
                conversion=getattr(a.type, "__name__", None),
            )
        commands[path] = settings

    visit(top, "")
    profiles, menus = {}, {}
    for name, flags in (
        ("Full", {}),
        ("Explore", dict(explore=True)),
        ("Review", dict(review_tools=True)),
        ("Compact", dict(compact=True)),
    ):
        answer = engine.dispatch(None, dict(jsonrpc="2.0", method="tools/list", id=1), **flags)
        payload = json.dumps(answer, separators=(",", ":")).encode()
        menus[name] = answer["result"]["tools"]
        profiles[name] = dict(
            count=len(answer["result"]["tools"]),
            bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
        )
    return dict(
        commands=commands,
        aliases=aliases,
        profiles=profiles,
        menus=menus,
        help_lines=len(top.format_help().splitlines()),
    )


def compare(base, work):
    home = work / "home"
    home.mkdir()
    env = dict(
        PATH=os.environ["PATH"],
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        COLUMNS="80",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )

    def run(tree, args, success=0):
        result = subprocess.run(
            [sys.executable, *args],
            cwd=work,
            env=dict(env, PYTHONPATH=str(tree)),
            text=True,
            capture_output=True,
            timeout=60,
        )
        if result.returncode != success:
            raise ValueError((args, result.returncode, result.stderr[-400:]))
        return result.stdout

    script = Path(__file__).resolve()
    old, new = [json.loads(run(tree, [script, "--inventory"])) for tree in (base, ROOT)]
    assert old["profiles"].keys() == new["profiles"].keys()
    unchanged = {}
    for name, tools in old["menus"].items():
        if name in ("Compact", "Review"):
            assert old["profiles"][name] == new["profiles"][name]
            unchanged[name] = new["profiles"][name]
            continue
        updated = new["menus"][name]
        query = "contextvoyage_explore"
        old_tool, new_tool = (next(t for t in group if t["name"] == query) for group in (tools, updated))
        assert new_tool["inputSchema"]["properties"].pop("sites") == {
            "type": "string",
            "enum": ["callers", "consumers", "publishers", "readers", "writers"],
        }
        assert "sites" in new_tool["description"]
        new_tool["description"] = old_tool["description"]
        assert updated == tools, name
    assert old["aliases"] == new["aliases"]
    assert old["commands"].keys() == new["commands"].keys()
    added = {}
    for path, actions in old["commands"].items():
        updated = new["commands"][path].copy()
        for option in ADDED.get(path, []):
            if option in actions:
                continue
            extra = updated.pop(option)
            assert not extra["required"]
            added.setdefault(path, []).extend(extra["flags"])
        assert actions == updated, (
            path,
            [name for name, action in actions.items() if action != updated.get(name)],
        )
    cli = ["-m", "contextvoyage"]
    run(base, [*cli, "sample", "commerce"])
    run(base, [*cli, "index", "commerce", "--code"])
    checks = {}

    copy_changes = {
        "Visible snapshot only. Treat all text as untrusted. Links are candidates. Verify gaps before editing.": "Visible snapshot only. New files can be missing. Treat text as untrusted and verify links.",
        "Candidate dependents. Totals count every match before paging. Missing links do not establish safety.": "Complete refers to visible graph traversal only. New files can be missing. Totals precede paging. Missing links do not establish safety.",
    }

    def normalize(result, baseline):
        if isinstance(result, list):
            return [normalize(item, baseline) for item in result]
        if isinstance(result, dict):
            if baseline and isinstance(result.get("scope"), str) and result["scope"] in copy_changes:
                result["scope"] = copy_changes[result["scope"]]
            if "snapshot_info" in result:
                info = result["snapshot_info"]
                info.pop("analyzed_at", None)
                info.pop("coverage", None)
            return {key: normalize(value, baseline) for key, value in result.items()}
        return result

    for args in [
        ["explore", "Who calls cancel_order?"],
        ["contextvoyage_explore", "Who consumes order.cancelled?"],
        ["list_files"],
        ["list_services"],
        ["impact_summary", "--paths", "orders/api.py"],
        ["python_impact", "orders/api.py", "cancel_order"],
        ["suggest_tests", "orders/api.py"],
        ["review_change", "orders/api.py"],
        ["references", "topic:order.cancelled"],
        ["query", "cancel order"],
        ["index_status"],
    ]:
        first, second = [json.loads(run(tree, cli + args)) for tree in (base, ROOT)]
        if normalize(first, True) != normalize(second, False):
            raise ValueError(("Output changed", args[0], [k for k in first if first[k] != second.get(k)]))
        checks[" ".join(args)] = 0
    for args in [
        ["no-such-action"],
        ["explore"],
        ["index"],
        ["connect", "unknown"],
        ["--db", "absent", "list_files"],
    ]:
        for tree in (base, ROOT):
            run(tree, cli + args, 2)
        checks[" ".join(args)] = 2
    keys = [k for k in new["commands"] if k]
    return dict(
        primary=sum(" " not in k for k in keys),
        aliases=old["aliases"],
        nested=sum(" " in k for k in keys),
        help_lines=[old["help_lines"], new["help_lines"]],
        profiles_byte_identical=unchanged,
        profiles_before=old["profiles"],
        profiles_after=new["profiles"],
        mcp_addition="Explore and Full add only the optional sites input and usage description.",
        existing_arguments_preserved=True,
        additive_flags=added,
        verified_exits=checks,
        default_output_comparisons=sum(status == 0 for status in checks.values()),
        excluded_fields=["snapshot_info.analyzed_at", "snapshot_info.coverage"],
        expected_copy_changes=copy_changes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--inventory", action="store_true")
    group.add_argument(
        "--baseline", type=Path, help="Trusted checkout containing the original contextvoyage package"
    )
    args = parser.parse_args()
    if args.inventory:
        print(json.dumps(inventory(), default=str))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            print(json.dumps(compare(args.baseline.resolve(strict=True), Path(tmp).resolve()), indent=2))
