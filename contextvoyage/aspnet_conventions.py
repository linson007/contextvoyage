"""Narrow, source-backed ASP.NET route token rewrites. Never evaluate user code or project regexes."""

import re
from collections import defaultdict

from contextvoyage.grpc_links import nodes
from contextvoyage.languages import field, text


def compact(node):
    """Ignore trivia, preserving whitespace inside literals."""
    pending = [node]
    parts = []
    while pending:
        item = pending.pop()
        if item.type == "comment":
            continue
        if item.child_count and item.type != "string_literal":
            pending.extend(reversed(item.children))
        else:
            parts.append(text(item))
    return "".join(parts)


def rule(method):
    """Match one fixed lower-to-upper boundary substitution, with optional null guards."""
    params = [p for p in field(method, "parameters").named_children if p.type == "parameter"]
    body = field(method, "body")
    if len(params) != 1 or not body:
        return
    value = text(field(params[0], "name"))
    source = compact(body)
    # Only the following literal patterns are recognized. The analyzer supplies its own conversion.
    pattern = re.escape('"([a-z])([A-Z])","$1-$2"')
    suffix = r"\)\.ToLower(?:Invariant)?\(\)"
    if re.fullmatch(r"=>Regex\.Replace\(" + re.escape(value) + r"\.ToString\(\)," + pattern + suffix, source):
        return method.start_point.row + 1
    if body.type != "block":
        return
    statements = [s for s in body.named_children if s.type != "comment"]
    if statements and compact(statements[0]) == f"if({value}==null){{returnnull;}}":
        statements.pop(0)
    if not statements:
        return
    var = value + ".ToString()"
    if match := re.fullmatch(r"(?:string\??|var)(\w+)=" + re.escape(var) + ";", compact(statements[0])):
        var = match[1]
        statements.pop(0)
        if statements and compact(statements[0]) == f"if(string.IsNullOrEmpty({var})){{returnnull;}}":
            statements.pop(0)
    if len(statements) == 1 and re.fullmatch(
        r"returnRegex\.Replace\(" + re.escape(var) + "," + pattern + suffix + ";", compact(statements[0])
    ):
        return statements[0].start_point.row + 1


def transformer(item, qualified, methods, imports, ports):
    if "Microsoft.AspNetCore.Routing" not in imports:
        return
    if not any(
        c.type == "base_list" and "IOutboundParameterTransformer" in text(c) for c in item.named_children
    ):
        return
    choices = [m for m in methods if text(field(m, "name")) == "TransformOutbound"]
    line = rule(choices[0]) if len(choices) == 1 and "System.Text.RegularExpressions" in imports else None
    ports.append(
        (qualified, "svc_asp_transform", "slug" if line else "unknown", line or item.start_point.row + 1)
    )


def conventions(root, ports, builders):
    imports = [
        text(c.named_children[-1])
        for c in root.named_children
        if c.type == "using_directive" and c.named_children and "=" not in text(c)
    ]
    for node in nodes(root, "object_creation_expression"):
        if text(field(node, "type")).split(".")[-1] != "RouteTokenTransformerConvention":
            continue
        # A declaration alone cannot prove registration. Require a straight-line MVC options callback.
        outer = node
        while outer.parent and outer.parent != root:
            outer = outer.parent
        match = None
        if outer.type == "global_statement" and "Microsoft.AspNetCore.Mvc.ApplicationModels" in imports:
            match = re.fullmatch(
                r"(\w+\.Services)\.Add(?:Mvc|Controllers|ControllersWithViews)\((\w+)=>"
                r"\{\2\.Conventions\.Add\(newRouteTokenTransformerConvention\(new(\w+)\(\)\)\);\}\);",
                compact(outer),
            )
        targets = []
        if match and match[1] in builders:
            targets = sorted({match[3], *(ns + "." + match[3] for ns in imports)})
        ports.append(("|".join(targets) or "?", "svc_asp_convention", "mvc", node.start_point.row + 1))


def slug(name):
    return re.sub(r"([a-z])([A-Z])", r"\1-\2", name).lower()


def rewrites(db):
    """Join inside a single top-level checkout. Unknown or competing conventions block a guess."""
    conventions = defaultdict(list)
    transforms = defaultdict(list)
    tokens = []
    for path, line, role, symbol, node in db.execute(
        "SELECT path,line,role,symbol,node FROM bindings WHERE role GLOB 'svc_asp_*'"
    ):
        unit = path.partition("/")[0] if "/" in path else ""
        if role == "svc_asp_convention":
            conventions[unit].append((path, line, symbol.split("|")))
        elif role == "svc_asp_transform":
            transforms[unit, symbol].append((path, line, node))
        elif role == "svc_asp_tokens":
            tokens.append((unit, path, line, symbol, node))
    rules = {}
    for unit, entries in conventions.items():
        rules[unit] = None
        if len(entries) == 1:
            path, line, names = entries[0]
            found = [row for name in names for row in transforms.get((unit, name), ())]
            if len(found) == 1 and found[0][2] == "slug":
                rules[unit] = ((path, line), found[0][:2])
    result = {}
    for unit, path, line, raw, transformed in tokens:
        if unit not in rules:
            continue
        proof = rules[unit]
        if proof and not path.startswith(proof[0][0].rpartition("/")[0] + "/") and "/" in proof[0][0]:
            # A sibling application's startup file is insufficient evidence for this controller.
            proof = None
        result[path, line, raw] = (transformed, proof) if proof else None
    return result
