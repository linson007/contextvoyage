"""Offline facts from GraphQL, AsyncAPI, SQL and Helm sources."""

import json
import re

IDENT = r"[A-Za-z_]\w*"
ROOTS = {"Query", "Mutation", "Subscription"}


def tokens(source):
    """Yield GraphQL tokens with lines. Drop comments, descriptions and strings."""
    line = 1
    for match in re.finditer(
        r'"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|#[^\n]*|\n|\.\.\.|[$@]?\w+|[^\s\w]', source
    ):
        token = match[0]
        if token[0] not in '"#\n':
            yield token, line
        line += token.count("\n")


def graphql(path, source, owner=None, first=1):
    """Read root fields and root selections. Nested types stay with their schema."""
    items = list(tokens(source))
    i = 0
    owner = owner or "graphql-doc:" + path

    def at(k):
        return items[k][0] if k < len(items) else ""

    def skip(k, opening, closing):
        depth = 0
        while k < len(items):
            depth += (at(k) == opening) - (at(k) == closing)
            k += 1
            if not depth:
                return k
        return k

    while i < len(items):
        word = at(i)
        if word == "extend":
            i += 1
            continue
        if word == "type" and at(i + 1) in ROOTS:
            kind = at(i + 1)
            i += 2
            while i < len(items) and at(i) != "{":
                i += 1
            i += 1
            while i < len(items) and at(i) != "}":
                name, line = items[i]
                i += 1
                if at(i) == "(":
                    i = skip(i, "(", ")")
                if re.fullmatch(IDENT, name) and at(i) == ":":
                    yield owner, "resolves_field", f"graphql:{kind}.{name}", line + first - 1
                    i += 1
                    while at(i) in ("[", "]", "!") or re.fullmatch(IDENT, at(i)) and at(i - 1) in (":", "["):
                        i += 1
                    while at(i).startswith("@"):
                        i += 2 if at(i) == "@" else 1
                        if at(i) == "(":
                            i = skip(i, "(", ")")
            i += 1
            continue
        if word in ("query", "mutation", "subscription") or word == "{":
            kind = word.title() if word != "{" else "Query"
            while i < len(items) and at(i) != "{":
                i = skip(i, "(", ")") if at(i) == "(" else i + 1
            i += 1
            while i < len(items) and at(i) != "}":
                name, line = items[i]
                if name == "...":
                    i += 2
                    if at(i - 1) == "on":
                        i += 1
                    continue
                i += 1
                if at(i) == ":":
                    name = at(i + 1)
                    i += 2
                if re.fullmatch(IDENT, name):
                    yield owner, "uses_operation", f"graphql:{kind}.{name}", line + first - 1
                while at(i) == "(" or at(i).startswith("@"):
                    i = skip(i, "(", ")") if at(i) == "(" else i + 1
                if at(i) == "{":
                    i = skip(i, "{", "}")
            i += 1
            continue
        if word in (
            "type",
            "interface",
            "input",
            "enum",
            "fragment",
            "schema",
            "union",
            "scalar",
            "directive",
        ):
            i += 1
            while i < len(items) and at(i) != "{" and at(i) not in ("type", "extend", "query", "mutation"):
                i += 1
            if at(i) == "{":
                i = skip(i, "{", "}")
            continue
        i += 1


def asyncapi(path, source):
    """AsyncAPI 2 names operations from the client side. Version 3 uses the application side."""
    import yaml

    def fields(node):
        if not isinstance(node, yaml.MappingNode):
            return {}
        return {k.value: v for k, v in node.value if isinstance(k, yaml.ScalarNode)}

    def scalar(node):
        return node.value if isinstance(node, yaml.ScalarNode) else ""

    try:
        root = fields(yaml.compose(source, Loader=yaml.BaseLoader))
    except yaml.YAMLError as exc:
        raise ValueError("Malformed AsyncAPI document") from exc
    version = scalar(root.get("asyncapi"))
    channels = fields(root.get("channels"))
    owner = "asyncapi:" + path

    def topic(value):
        return "topic:" + value if re.fullmatch(r"[\w.-]+", value) else None

    if version.startswith("2."):
        for name, node in channels.items():
            for verb, relation in (("publish", "consumes"), ("subscribe", "publishes")):
                if (operation := fields(node).get(verb)) and topic(name):
                    yield owner, relation, topic(name), operation.start_mark.line + 1
    elif version.startswith("3."):
        for node in fields(root.get("operations")).values():
            operation = fields(node)
            reference = scalar(fields(operation.get("channel")).get("$ref")).rpartition("/")[2]
            target = topic(scalar(fields(channels.get(reference)).get("address")) or reference)
            relation = {"send": "publishes", "receive": "consumes"}.get(scalar(operation.get("action")))
            if relation and target:
                yield owner, relation, target, node.start_mark.line + 1


def sql(path, source, ports=None):
    from contextvoyage.sql_columns import analyze, tokenize

    yield from analyze(path, tokenize(source), ports=ports)


def mybatis(path, source, ports=None):
    from contextvoyage.mybatis import mapper

    yield from mapper(path, source, ports)


def helm(path, source, ports):
    """Read literal service URLs and topics from chart values and templates."""
    from contextvoyage.extractors import destination, setting

    chart = path.split("/templates/")[0] if "/templates/" in "/" + path else path.rpartition("/")[0]
    chart = chart.rpartition("/")[2]
    lines = source.split("\n")

    def add(name, value, line):
        value = value.strip().strip("\"'")
        kind = setting(name) if re.fullmatch(r"[A-Za-z_]\w*", name) else None
        target = destination(path, kind, value) if kind and not re.search(r"[${}]", value) else None
        if target:
            ports.append((json.dumps([name, chart]), "svc_env", target, line))

    for number, line in enumerate(lines, 1):
        named = re.fullmatch(r"\s*-\s*name:\s*[\"']?(\w+)[\"']?\s*", line)
        if named and number < len(lines):
            value = re.fullmatch(r"\s*value:\s*(.+?)\s*", lines[number])
            if value:
                add(named[1], value[1], number + 1)
        elif pair := re.fullmatch(r"\s*([A-Za-z_]\w*):\s*(\S+)\s*(?:#.*)?", line):
            add(pair[1], pair[2], number)
    return []
