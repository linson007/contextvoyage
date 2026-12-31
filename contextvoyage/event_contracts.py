"""Local event shape and read evidence. Store identifiers and locations only."""

import ast
import json
import re

KEY = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,63}")


MAX_DEPTH = 4
MAX_FIELDS = 64


def valid(key):
    return isinstance(key, str) and KEY.fullmatch(key)


def properties(node):
    """Return only direct, unique literal fields. Never evaluate expressions."""
    from contextvoyage.languages import field, string, text

    if isinstance(node, ast.Dict):
        keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
        values = node.values
    elif isinstance(node, ast.AST):
        return None
    elif node.type == "method_invocation":
        if text(field(node, "object")) not in ("Map", "java.util.Map") or text(field(node, "name")) != "of":
            return None
        pairs = arguments(field(node, "arguments"))
        if len(pairs) % 2 or len(pairs) > 20:
            return None
        keys = [string(k) for k in pairs[::2]]
        values = pairs[1::2]
    else:
        props = fields(node)
        if props is None:
            return None
        keys, values = list(props), props.values()
    if len(keys) > MAX_FIELDS or not all(map(valid, keys)) or len(set(keys)) != len(keys):
        return None
    return dict(zip(keys, values))


def literal_type(value):
    if isinstance(value, ast.Constant):
        return {str: "string", bool: "boolean", int: "number", float: "number", type(None): "null"}.get(
            type(value.value)
        )
    if isinstance(value, ast.AST):
        return "array" if isinstance(value, ast.List) else None
    if value.type in ("string", "string_literal"):
        return "string"
    if value.type in ("true", "false"):
        return "boolean"
    if value.type in ("number", "decimal_integer_literal", "decimal_floating_point_literal"):
        return "number"
    if value.type in ("null", "null_literal"):
        return "null"
    if value.type == "array":
        return "array"
    return None


def elements(node):
    """Only bounded arrays with explicit members. Never evaluate iterators, holes or spreads."""
    from contextvoyage.languages import field, text

    if isinstance(node, ast.List):
        return node.elts
    if isinstance(node, ast.AST):
        return None
    if node.type == "array":
        items = arguments(node)
        if any(n.type == "spread_element" for n in items):
            return None
        need_item = True
        for token in node.children:
            if token.type in ("[", "]", "comment"):
                continue
            if token.type == "," and need_item:
                return None
            need_item = token.type == ","
        return items
    if (
        node.type == "method_invocation"
        and text(field(node, "object")) in ("List", "java.util.List")
        and text(field(node, "name")) == "of"
    ):
        return arguments(field(node, "arguments"))
    return None


def array_member(nodes, depth):
    """Keep only a shared literal shape. An unknown list cannot prove a member was dropped."""
    if not nodes or len(nodes) > 16 or depth >= MAX_DEPTH:
        return None
    common = None
    budget = MAX_FIELDS
    for node in nodes:
        shape = {}
        pending = [("", node, depth)]
        while pending:
            key, value, level = pending.pop()
            budget -= 1
            if budget < 0:
                return None
            props = properties(value) if level < MAX_DEPTH else None
            if props is not None:
                shape[key] = "object"
                pending.extend((key + "." + k, v, level + 1) for k, v in props.items())
            elif (kind := literal_type(value)) is not None:
                shape[key] = kind
            else:
                return None
        if common is not None and shape != common:
            return None
        common = shape
    return common


def structure(node):
    """A bounded dotted path map. Unknown values cannot prove a nested field disappeared."""
    result = {}
    pending = [("", node, 0)]
    while pending:
        prefix, value, depth = pending.pop()
        props = properties(value) if depth < MAX_DEPTH else None
        if props is None and not prefix:
            return None
        if prefix:
            result[prefix] = "object" if props is not None else literal_type(value)
            if props is None and (items := elements(value)) is not None:
                result[prefix] = "array"
                if member := array_member(items, depth + 1):
                    if len(result) + len(pending) + len(member) > MAX_FIELDS:
                        return None
                    result.update({prefix + "[]" + suffix: kind for suffix, kind in member.items()})
        if props:
            if len(pending) + len(result) + len(props) > MAX_FIELDS:
                return None
            for key, child in props.items():
                pending.append(((prefix + "." if prefix else "") + key, child, depth + 1))
    return result


def shape(ports, scope, line, schema):
    if ports is not None and schema is not None:
        keys = sorted(k for k in schema if "." not in k and "[" not in k)
        ports.append((json.dumps(keys), "event_payload", scope, line))
        ports.append((json.dumps(schema, sort_keys=True), "event_schema", scope, line))


def changes(old, new):
    def nested(left, right):
        return sorted(
            key
            for key in left.keys() - right.keys()
            if "." in key and right.get(key.rsplit(".", 1)[0]) == "object"
        )

    changed = [
        {"path": key, "before": old[key], "after": new[key]}
        for key in sorted(old.keys() & new.keys())
        if old[key] and new[key] and old[key] != new[key]
    ]
    return nested(old, new), nested(new, old), changed


def read(ports, scope, subscription, key, line):
    ports.append((json.dumps([subscription, key]), "event_read", scope, line))


def member_path(parts):
    if parts[-1] == "[]":
        return None
    return ".".join(reversed(parts)).replace(".[]", "[]")


def python_access(node, name):
    parts = []
    while len(parts) < MAX_DEPTH:
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
            arg, node = node.slice, node.value
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
        ):
            arg, node = node.args[0], node.func.value
        else:
            return None
        if not isinstance(arg, ast.Constant):
            return None
        if type(arg.value) is int and arg.value >= 0:
            parts.append("[]")
        elif valid(arg.value):
            parts.append(arg.value)
        else:
            return None
        if isinstance(node, ast.Name) and node.id == name:
            return member_path(parts)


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
        if key := python_access(node, name):
            found.append((key, node.lineno))
        pending.extend(ast.iter_child_nodes(node))
    for key, line in found:
        read(ports, scope, subscription, key, line)


def fields(node):
    """Static JS properties, including shorthand. A spread could replace any property."""
    from contextvoyage.languages import field, string, text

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
    from contextvoyage.languages import field, text

    args = arguments(field(node, "arguments"))
    if node.type == "method_invocation":
        if not 2 <= len(args) <= 5:
            return
        shape(ports, scope, line, structure(args[-1]))
        return
    if len(args) != 1:
        return
    messages = (fields(args[0]) or {}).get("messages")
    if not messages or messages.type != "array" or messages.named_child_count > 64:
        return
    schema = None
    for message in arguments(messages):
        value = (fields(message) or {}).get("value")
        if not value or value.type != "call_expression" or text(field(value, "function")) != "JSON.stringify":
            return
        params = arguments(field(value, "arguments"))
        payload = structure(params[0]) if len(params) == 1 else None
        if payload is None or (schema is not None and payload != schema):
            return
        schema = payload
    shape(ports, scope, line, schema)


def access(node, name, java):
    from contextvoyage.languages import field, string, text

    parts = []
    while node and len(parts) < MAX_DEPTH:
        array_index = False
        if java and node.type == "method_invocation" and text(field(node, "name")) in ("get", "getOrDefault"):
            args = arguments(field(node, "arguments"))
            key = string(args[0]) if args else None
            if len(args) == 1 and args[0].type == "decimal_integer_literal" and text(args[0]).isdecimal():
                array_index = True
        elif not java and node.type in ("member_expression", "subscript_expression"):
            parent = node.parent
            if parent.type == "assignment_expression" and field(parent, "left") == node:
                return None
            if parent.type == "call_expression" and field(parent, "function") == node:
                return None
            key = text(field(node, "property")) or string(field(node, "index"))
            index = field(node, "index")
            if index and index.type == "number" and text(index).isdecimal():
                array_index = True
        else:
            return None
        if array_index:
            key = "[]"
        elif not valid(key):
            return None
        parts.append(key)
        node = field(node, "object")
        if node and node.type == "identifier" and text(node) == name:
            return member_path(parts)


def handler_reads(ports, scope, subscription, handler, *, java):
    """Recognize direct key reads, never infer a required field from a DTO or a variable name."""
    from contextvoyage.languages import field, text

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
        if key := access(n, name, java):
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
    from contextvoyage.grpc_links import nodes
    from contextvoyage.languages import field, string, text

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
