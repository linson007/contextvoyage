"""Local, read-only change planning from pasted ticket text."""

import ast
import html
import json
import re
import sys

from contextvoyage import change_report, context, graph, planning
from contextvoyage.pr_report import code
from contextvoyage.relations import PUBLISHERS, SUBSCRIBERS


def register(actions, workspace_options):
    cmd = actions.add_parser("ticket", help="Plan a change from a ticket and export a private review")
    workspace_options(cmd, read=True)
    cmd.add_argument("text", help="Ticket text or - to read up to 16,384 characters from stdin")
    cmd.add_argument("--capability", help="Confirm a capability: identifier")
    cmd.add_argument("--conditions", action="append", default=[])
    cmd.add_argument("--path", action="append", help="Confirm an indexed implementation path (repeatable)")
    scenario = cmd.add_mutually_exclusive_group()
    scenario.add_argument("--remove", help="Preview a route, topic or field removal")
    scenario.add_argument(
        "--rename-topic", nargs=2, metavar=("OLD", "NEW"), help="Move all visible publishers"
    )
    scenario.add_argument("--field", help="Preview a field: type change with --new-type")
    cmd.add_argument("--new-type")
    cmd.add_argument("--rules", action="store_true", help="Inspect retained Python guards in selected files")
    cmd.add_argument("--format", choices=["markdown", "html", "json"], default="markdown")


def suggestions(db, text):
    # Embedded keys are leads only. A description can contradict the ticket title.
    keys = list(dict.fromkeys(re.findall(r"\b[A-Za-z][A-Za-z0-9_]*-\d+\b", text)))[:10]
    choices = []
    for key in keys:
        for edge in planning.changes(db, "alias:" + key, "native"):
            if edge["relation"] == "alias" and edge["source"] == "alias:" + key:
                choices.append(
                    {"key": key, "capability": edge["target"], "path": edge["path"], "line": edge["line"]}
                )
    words = graph.terms(text) - {"user", "want", "should", "allow", "ticket", "story"}
    synonyms = {"void": "cancel", "purchase": "order", "reimburse": "refund"}
    tokens = sorted(words | {synonyms[w] for w in words if w in synonyms})
    if not tokens:
        return choices, []
    query = " ".join(tokens[:100])[:512]
    return choices, planning.discovery_leads(db, query, "native")


def rename(db, old, new):
    if old == new or any(not re.fullmatch(r"topic:\S{1,506}", key) for key in (old, new)):
        raise ValueError("Choose two distinct topic: identifiers.")

    def links(node, relations):
        marks = ",".join("?" for _ in relations)
        rows = db.execute(
            f"""SELECT DISTINCT path,line,src,rel,digest FROM edges JOIN files USING(path) WHERE dst=? AND rel IN ({marks})
                ORDER BY path,line,src,rel LIMIT 101""",
            (node, *sorted(relations)),
        )
        return [
            {"path": p, "line": n, "source": s, "relation": r, "digest": digest}
            for p, n, s, r, digest in rows
        ]

    before, after = (links(node, SUBSCRIBERS) for node in (old, new))
    publishers = links(old, PUBLISHERS)
    existing = links(new, PUBLISHERS)
    if not publishers:
        raise ValueError("No visible publisher for the original topic.")
    return {
        "old": old,
        "new": new,
        "publishers": publishers[:100],
        "before": before[:100],
        "after": after[:100],
        "existing_publishers": existing[:100],
        "truncated": any(len(rows) > 100 for rows in (before, after, publishers, existing)),
    }


def guards(source):
    """Report local syntax only. Do not execute expressions or infer policy."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        test = node.test
        if (
            len(test.ops) != 1
            or not isinstance(test.left, (ast.Name, ast.Attribute))
            or not isinstance(test.comparators[0], ast.Constant)
        ):
            continue
        first = node.body[0]
        if isinstance(first, ast.Raise) and first.exc:
            action = "raise"
            target = first.exc.func if isinstance(first.exc, ast.Call) else first.exc
        elif isinstance(first, ast.Expr) and isinstance(first.value, ast.Call):
            action, target = "call", first.value.func
        else:
            continue
        if not isinstance(target, (ast.Name, ast.Attribute)):
            continue
        if any(isinstance(part, (ast.Call, ast.Subscript)) for part in ast.walk(test.left)) or any(
            isinstance(part, (ast.Call, ast.Subscript)) for part in ast.walk(target)
        ):
            continue
        yield {
            "line": node.lineno,
            "condition": ast.unparse(test),
            "action": action,
            "target": ast.unparse(target),
        }


def candidates(db, paths):
    rules, gaps = [], []
    python = sorted({path for path in paths if path.endswith(".py")})
    if not context.active(db):
        return [], ["source_unavailable"]
    if not python:
        return [], ["no_selected_python"]
    if len(python) > 20:
        gaps.append("file_limit")
    for path in python[:20]:
        rows = db.execute(
            """SELECT body,digest FROM chunks JOIN files USING(path) JOIN code_search ON code_search.rowid=id
                             WHERE path=? ORDER BY start LIMIT 1001""",
            (path,),
        ).fetchall()
        if not rows or len(rows) > 1000 or sum(len(row[0]) for row in rows) > 250000:
            gaps.append("unavailable_or_large: " + path)
            continue
        try:
            for rule in guards("\n".join(row[0] for row in rows)):
                if len(rules) == 50:
                    return rules, gaps + ["rule_limit"]
                rules.append(dict(path=path, digest=rows[0][1], **rule))
        except (SyntaxError, ValueError, RecursionError):
            gaps.append("cannot_parse: " + path)
    return rules, gaps


def build(db, args, text):
    text = text.strip()
    if (
        not text
        or len(text) > 16384
        or (not graph.terms(text) and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", text))
    ):
        raise ValueError("Supply searchable ticket text up to 16,384 characters.")
    if (args.field is None) != (args.new_type is None):
        raise ValueError("Supply --field and --new-type together.")
    options = {
        k: v
        for k, v in vars(args).items()
        if k in ("capability", "conditions", "remove", "field", "new_type") and v is not None
    }
    if len(text) > 512 and args.capability:
        raise ValueError("Confirm policy with a shorter requirement (up to 512 characters).")
    if args.rename_topic:
        options["remove"] = args.rename_topic[0]
    # Never infer a confirmed policy from a clipped ticket.
    requirement = text if len(text) <= 512 else "Ticket excerpt " + text[:497]
    plan = graph.run(db, "plan_business_change", requirement=requirement, mode="native", **options)
    if args.field:
        plan["field_simulation"]["requested_field"] = args.field
    aliases, leads = suggestions(db, text)
    result = {"plan": plan, "aliases": aliases, "leads": leads, "excerpt": len(text) > 512}
    if args.rename_topic:
        result["rename"] = rename(db, *args.rename_topic)
    paths = args.path or []
    if not paths and not plan["intent"]["requires_confirmation"]:
        paths = sorted(
            {
                row["path"]
                for row in plan["evidence"]
                if row["relation"] in ("handles", "publishes", "defines_operation", "declares_field")
            }
        )
    if not paths and "removal" in plan:
        paths = sorted({p["path"] for p in plan["removal"]["providers"]})
    if len(paths) > 100:
        raise ValueError("Select up to 100 implementation files with --path.")
    if paths:
        result["review"] = change_report.build(db, paths)
    if args.rules:
        result["rules"], result["rule_gaps"] = candidates(db, paths)
    return result


def markdown(result):
    plan = result["plan"]
    lines = [
        "# Ticket impact review",
        "",
        "Private draft. Check the cited snapshot before sharing.",
        "",
        code(plan["requirement"], 512),
        "",
        f"Intent {code(plan['intent']['status'])} · Assessment {code(plan['assessment'])}",
    ]
    if result["excerpt"]:
        lines.append("Long ticket. Only the opening excerpt was evaluated for policy.")
    lines.extend(["", "## Entry points", ""])
    for item in plan["intent"]["candidates"]:
        lines.append("- Capability " + code(item))
    for item in result["aliases"]:
        lines.append(
            f"- Confirm {code(item['key'])} → {code(item['capability'])} at "
            + code(f"{item['path']}:{item['line']}")
        )
    for item in result["leads"]:
        lines.append("- Possible match " + code(f"{item['path']}:{item['line']}"))
    if "review" not in result:
        lines.append("No implementation selected. Confirm with `--path` or `--capability`.")
    if "removal" in plan:
        removal = plan["removal"]
        lines.extend(["", "## Removal impact", "", code(removal["node"]) + " · " + code(removal["status"])])
        for group in removal["impact"]["groups"]:
            owners = change_report.names(group["owners"]) if group["owners"] else "owner unknown"
            lines.append(f"- Review {code(group['service'])} · {owners}")
            for row in group["evidence"]:
                lines.append("  - " + code(f"{row['path']}:{row['line']}"))
        lines.extend("- Check " + code(gap) for gap in removal["gaps"])
    if "rename" in result:
        delta = result["rename"]
        lines.extend(
            [
                "",
                "## Topic rename",
                "",
                (
                    "Assumes all visible publishers move and subscriptions stay unchanged. "
                    "Check aliases, delivery and payload compatibility."
                ),
            ]
        )
        for row in delta["publishers"]:
            lines.append("- Move publisher " + code(f"{row['path']}:{row['line']}"))
        for title, key, topic in (("Before", "before", "old"), ("After", "after", "new")):
            lines.extend(["", f"### {title} · {code(delta[topic])}", ""])
            for row in delta[key]:
                lines.append("- Subscriber " + code(f"{row['path']}:{row['line']}"))
            if not delta[key]:
                lines.append("No visible subscriptions.")
        if delta["existing_publishers"]:
            lines.append("Destination already has publishers. Check for collisions.")
        if delta["truncated"]:
            lines.append("Results truncated. Inspect the complete topic graph.")
    if "field_simulation" in plan:
        sim = plan["field_simulation"]
        lines.extend(
            [
                "",
                "## Proposed field type",
                "",
                code(sim["requested_field"]) + " → " + code(sim["proposed_type"]),
                f"Potential conflicts {sim['conflict_count']}",
            ]
        )
        if not sim["matches"]:
            lines.append("Field missing from the visible graph. Compatibility unknown.")
        for row in sim["potential_conflicts"]:
            lines.append("- " + code(row["target"]) + " at " + code(f"{row['path']}:{row['line']}"))
    if "rules" in result:
        lines.extend(["", "## Candidate Python rules", "", "Verify each guard before recording a policy."])
        for row in result["rules"]:
            lines.append(
                f"- {code(row['condition'])} → {row['action']} {code(row['target'])} at "
                + code(f"{row['path']}:{row['line']}")
            )
        if not result["rules"]:
            lines.append("No supported guards found in available source.")
        lines.extend("- Check " + code(gap) for gap in result["rule_gaps"])
    lines.extend(["", "## Next steps", ""])
    lines.extend("- " + code(action, 512) for action in plan["actions"])
    for decision in plan["external_systems"]:
        lines.append(f"- {code(decision['endpoint'])} · {code(decision['status'])}")
        for rule in decision["rules"]:
            lines.append(
                f"  - {code(rule['relation'])} · {code(rule['applicability'])} at "
                + code(f"{rule['path']}:{rule['line']}")
            )
    for constraint in plan["constraints"]:
        edge = plan["evidence"][constraint["citation"]]
        lines.append(f"- {code(constraint['rule'])} at " + code(f"{edge['path']}:{edge['line']}"))
    if "review" in result:
        review = change_report.markdown(result["review"])
        lines.extend(
            [
                "",
                review.replace("Changed paths:", "Proposed paths:", 1).replace(
                    "Changed services:", "Selected services:", 1
                ),
            ]
        )
    return "\n".join(lines)


def html_report(report):
    """Render the report's headings and code spans without accepting raw HTML."""
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>Ticket impact review</title>",
        """<style>
        body{margin:auto;padding:2rem 5%;max-width:54rem;font:16px/1.55 system-ui;
          color:#17383b;overflow-wrap:anywhere}
        h1,h2,h3{line-height:1.2;break-after:avoid}
        h1{border-top:4px solid #097565;padding-top:1rem}
        h2{color:#075f56;margin-top:1.8rem}
        p{margin:.45rem 0}code{background:#edf5f4;padding:.1em .25em;border-radius:.2em}
        .item{margin-left:1.2rem;text-indent:-1.2rem}
        </style><main>""",
    ]
    for line in report.splitlines():
        if not line:
            continue
        heading = re.match(r"^(#{1,3}) (.*)", line)
        tag = "h" + str(len(heading[1])) if heading else "p"
        text = heading[2] if heading else line
        style = ' class="item"' if text.startswith("- ") else ""
        if text.startswith("> "):
            tag, text = "blockquote", text[2:]
        escaped = html.escape(text)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
        parts.append(f"<{tag}{style}>{escaped}</{tag}>")
    return "\n".join(parts + ["</main></html>"])


def command(db, args):
    text = sys.stdin.read(16385) if args.text == "-" else args.text
    if len(text) > 16384:
        raise ValueError("Ticket exceeds 16,384 characters.")
    result = build(db, args, text)
    if args.format == "json":
        return json.dumps(result, indent=2)
    report = markdown(result)
    if args.format == "html":
        return html_report(report)
    return report


def dashboard(db, request):
    """Build the three download formats from one visible, read-only snapshot."""
    from argparse import Namespace

    fields = {"text", "remove", "field", "new_type", "capability"}
    arrays = {"path": 100, "conditions": 16, "rename_topic": 2}
    if request.keys() - fields - arrays.keys() - {"rules"} or "text" not in request:
        raise ValueError("Supply a ticket and supported planner fields.")
    for name in fields & request.keys():
        value = request[name]
        if not isinstance(value, str) or not value.strip() or len(value) > (16384 if name == "text" else 512):
            raise ValueError("Check the ticket or contract identifier.")
    for name in arrays.keys() & request.keys():
        values = request[name]
        if (
            not isinstance(values, list)
            or len(values) > arrays[name]
            or any(not isinstance(v, str) or not v.strip() or len(v) > 512 for v in values)
        ):
            raise ValueError("Check the selected paths, conditions or topics.")
    if "rename_topic" in request and len(request["rename_topic"]) != 2:
        raise ValueError("Supply the original and replacement topics.")
    if len({"remove", "field", "rename_topic"} & request.keys()) > 1:
        raise ValueError("Choose one simulation.")
    if type(request.get("rules", False)) is not bool:
        raise ValueError("Choose whether to inspect Python guards.")
    args = Namespace(path=[], rules=False, rename_topic=None, capability=None, field=None, new_type=None)
    vars(args).update(request)
    result = build(db, args, args.text)
    report = markdown(result)
    return {"result": result, "markdown": report, "html": html_report(report)}
