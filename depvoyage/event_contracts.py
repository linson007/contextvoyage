"""Local event shape and read evidence. Store identifiers and locations only."""

import ast
import json
import re

KEY = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,63}")


def shape(ports, scope, line, keys):
    if ports is None or keys is None or len(keys) > 64:
        return
    if all(isinstance(k, str) and KEY.fullmatch(k) for k in keys) and len(keys) == len(set(keys)):
        ports.append((json.dumps(sorted(keys)), "event_payload", scope, line))


def read(ports, scope, subscription, key, line):
    if isinstance(key, str) and KEY.fullmatch(key):
        ports.append((json.dumps([subscription, key]), "event_read", scope, line))


def python_reads(ports, scope, subscription, handler, unreachable):
    """Require a single, unreassigned payload parameter. Ignore nested scopes."""
    args = [*handler.args.posonlyargs, *handler.args.args]
    if args and args[0].arg in ("self", "cls"):
        args = args[1:]
    if len(args) != 1:
        return
    name = args[0].arg
    pending = list(handler.body)
    found = []
    while pending:
        node = pending.pop()
        if node in unreachable or isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.Lambda,
                ast.ClassDef,
                ast.ListComp,
                ast.SetComp,
                ast.DictComp,
                ast.GeneratorExp,
            ),
        ):
            continue
        if isinstance(node, ast.Name) and node.id == name and not isinstance(node.ctx, ast.Load):
            return
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.ctx, ast.Load)
            and isinstance(node.value, ast.Name)
            and node.value.id == name
            and isinstance(node.slice, ast.Constant)
        ):
            found.append((node.slice.value, node.lineno))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == name
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            found.append((node.args[0].value, node.lineno))
        pending.extend(ast.iter_child_nodes(node))
    for key, line in found:
        read(ports, scope, subscription, key, line)


def fields(node):
    """Static JS properties, including shorthand. A spread could replace any property."""
    from depvoyage.languages import field, string, text

    if not node or node.type != "object":
        return None
    result = {}
    for prop in node.named_children:
        if prop.type == "comment":
            continue
        if prop.type == "shorthand_property_identifier":
            key, value = text(prop), prop
        elif prop.type == "pair":
            token = field(prop, "key")
            key = text(token) if token.type == "property_identifier" else string(token)
            value = field(prop, "value")
        else:
            return None
        if not key or key in result or key == "__proto__":
            return None
        result[key] = value
    return result


def arguments(node):
    if not node:
        return []
    return [arg for arg in node.named_children if "comment" not in arg.type]


def publication(ports, scope, line, node):
    """Compare only static Java maps and homogeneous KafkaJS JSON batches."""
    from depvoyage.languages import field, string, text

    args = arguments(field(node, "arguments"))
    if node.type == "method_invocation":
        if not 2 <= len(args) <= 5:
            return
        payload = args[-1]
        if (
            payload.type == "method_invocation"
            and text(field(payload, "object")) in ("Map", "java.util.Map")
            and text(field(payload, "name")) == "of"
        ):
            pairs = arguments(field(payload, "arguments"))
            if len(pairs) % 2 == 0 and len(pairs) <= 20:
                shape(ports, scope, line, [string(k) for k in pairs[::2]])
        return
    if len(args) != 1:
        return
    messages = (fields(args[0]) or {}).get("messages")
    if not messages or messages.type != "array" or messages.named_child_count > 64:
        return
    keys = None
    for message in arguments(messages):
        value = (fields(message) or {}).get("value")
        if not value or value.type != "call_expression" or text(field(value, "function")) != "JSON.stringify":
            return
        params = arguments(field(value, "arguments"))
        payload = fields(params[0]) if len(params) == 1 else None
        if payload is None or (keys is not None and payload.keys() != keys):
            return
        keys = payload.keys()
    shape(ports, scope, line, keys)


def handler_reads(ports, scope, subscription, handler, *, java):
    """Recognize direct key reads, never infer a required field from a DTO or a variable name."""
    from depvoyage.languages import field, string, text

    params = arguments(field(handler, "parameters"))
    body = field(handler, "body")
    if not body or len(params) != 1:
        return
    param = params[0]
    if java and text(field(param, "type")).split("<")[0] not in ("Map", "java.util.Map"):
        return
    identifier = field(param, "name" if java else "pattern")
    if not identifier or identifier.type != "identifier":
        return
    name = text(identifier)
    found = []
    pending = [body]
    while pending:
        n = pending.pop()
        if n.type in (
            "lambda_expression",
            "class_declaration",
            "arrow_function",
            "function_expression",
            "method_declaration",
            "method_definition",
            "function_declaration",
            "class_body",
        ):
            continue
        if (
            n.type in ("assignment_expression", "augmented_assignment_expression")
            and text(field(n, "left")) == name
        ):
            return
        if n.type == "variable_declarator" and text(field(n, "name")) == name:
            return
        if text(field(n, "object")) == name:
            key = None
            if java and n.type == "method_invocation" and text(field(n, "name")) in ("get", "getOrDefault"):
                args = arguments(field(n, "arguments"))
                key = string(args[0]) if args else None
            elif not java and n.type in ("member_expression", "subscript_expression"):
                parent = n.parent
                if parent.type == "assignment_expression" and field(parent, "left") == n:
                    continue
                if parent.type == "call_expression" and field(parent, "function") == n:
                    continue
                key = text(field(n, "property")) or string(field(n, "index"))
            if key:
                found.append((key, n.start_point.row + 1))
        pending.extend(n.named_children)
    for key, line in found:
        read(ports, scope, subscription, key, line)


def readers(db, topic, keys, limit=20):
    """Join only visible head facts. The annotation line distinguishes overloaded handlers."""
    if not keys:
        return [], False
    rows = db.execute(
        """SELECT e.path,e.line,e.src,b.symbol,b.line,f.digest
          FROM edges e JOIN bindings b ON b.path=e.path AND b.node=e.src
          JOIN files f ON f.path=e.path
          WHERE e.dst=? AND e.rel='consumes' AND b.role='event_read' AND f.error IS NULL
          ORDER BY e.path,b.line,b.symbol,e.src""",
        (topic,),
    )
    hits = []
    seen = set()
    for path, subscription, node, symbol, line, digest in rows:
        source, key = json.loads(symbol)
        identity = (path, line, key)
        if subscription != source or key not in keys or identity in seen:
            continue
        if len(hits) >= limit:
            return hits, True
        seen.add(identity)
        hits.append(
            dict(
                key=key,
                path=path,
                line=line,
                subscription_line=subscription,
                digest=digest,
                source=node,
                side="head",
                quality="Inferred",
            )
        )
    return hits, False


def js_receivers(root):
    """Keep imported transport types scoped to their declaring block or class."""
    from depvoyage.grpc_links import nodes
    from depvoyage.languages import field, string, text

    types = {}
    for stmt in root.named_children:
        if stmt.type != "import_statement":
            continue
        module = string(field(stmt, "source")) or ""
        if module == "@nestjs/microservices":
            allowed = {"ClientKafka"}
        elif module == "kafkajs" or module.endswith(("/kafka.interface", "/kafka.interface.js")):
            allowed = {"Producer", "Consumer"}
        else:
            continue
        for spec in nodes(stmt, "import_specifier"):
            name = text(field(spec, "name"))
            if name in allowed:
                types[text(field(spec, "alias")) or name] = name
    bindings = {}
    if not types:
        return bindings
    for decl in nodes(
        root,
        "variable_declarator",
        "required_parameter",
        "optional_parameter",
        "public_field_definition",
        "method_definition",
    ):
        param = decl.type in ("required_parameter", "optional_parameter")
        getter = decl.type == "method_definition"
        if getter and not any(c.type == "get" for c in decl.children):
            continue
        name = text(field(decl, "pattern" if param else "name"))
        annotation = field(decl, "return_type" if getter else "type")
        kind = types.get(text(annotation).lstrip(":").strip())
        prop = any(c.type == "accessibility_modifier" for c in decl.named_children)
        member = prop or getter or decl.type == "public_field_definition"
        scope = decl.parent
        if param and not member:
            scope = scope.parent
        else:
            stop = ("class_body",) if member else ("program", "statement_block")
            while scope and scope.type not in stop:
                scope = scope.parent
        if scope and name:
            # An untyped inner declaration shadows a typed outer variable.
            bindings[scope.id, ("this." if member else "") + name] = kind
    return bindings


def receiver_type(bindings, node, name):
    while bindings and node:
        key = node.id, name
        if key in bindings:
            return bindings[key]
        node = node.parent
    return None
