"""Resolve local OpenAPI operations without loading project code or remote references."""

import re
from urllib.parse import urlsplit


def operation(path, name):
    prefix = path.partition("/")[0] if "/" in path else "."
    return f"operation:{prefix}/{name}"


def openapi(path, source):
    import yaml

    def mapping(obj):
        if not isinstance(obj, yaml.MappingNode):
            return {}
        return {key.value: value for key, value in obj.value if isinstance(key, yaml.ScalarNode)}

    def scalar(obj):
        return obj.value if isinstance(obj, yaml.ScalarNode) else ""

    try:
        root = mapping(yaml.compose(source, Loader=yaml.BaseLoader))
    except yaml.YAMLError as exc:
        raise ValueError("Malformed OpenAPI document") from exc
    if not scalar(root.get("openapi")).startswith("3."):
        return
    schemas = mapping(mapping(root.get("components")).get("schemas"))

    def reference(owner, kind, schema):
        ref = mapping(schema).get("$ref")
        value = scalar(ref)
        prefix = "#/components/schemas/"
        if value.startswith(prefix) and value[len(prefix) :] in schemas:
            yield owner, kind, f"schema:{path}#{value[len(prefix) :]}", ref.start_mark.line + 1

    budget = 20000

    def members(schema, prefix, definition, depth=0):
        nonlocal budget
        if depth >= 10:
            return
        fields = mapping(definition)
        if "$ref" in fields:
            return
        if scalar(fields.get("type")) == "array":
            yield from members(schema, prefix + "[]", fields.get("items"), depth + 1)
            return
        properties = fields.get("properties")
        if not isinstance(properties, yaml.MappingNode):
            return
        required = fields.get("required")
        names = {scalar(n): n for n in required.value} if isinstance(required, yaml.SequenceNode) else {}
        for key, prop in properties.value:
            name = scalar(key)
            if not name:
                continue
            budget -= 1
            if budget < 0:
                raise ValueError("OpenAPI field expansion limit exceeded")
            # Keep a literal dotted property distinct from a nested path.
            component = name.replace("\\", "\\\\").replace(".", "\\.").replace("[", "\\[")
            child = prefix + "." + component
            identifier = "field:" + child
            yield schema, "declares_field", identifier, key.start_mark.line + 1
            if name in names:
                yield schema, "requires_field", identifier, names[name].start_mark.line + 1
            value = mapping(prop).get("type")
            if scalar(value):
                yield identifier, "declares_type", "type:" + scalar(value), value.start_mark.line + 1
            yield from members(schema, child, prop, depth + 1)

    for title, definition in schemas.items():
        schema = f"schema:{path}#{title}"
        parts = [definition]
        mixins = mapping(definition).get("allOf")
        if isinstance(mixins, yaml.SequenceNode):
            parts.extend(mixins.value)
        for part in parts:
            yield from reference(schema, "includes_schema", part)
            yield from members(schema, f"{path}#{title}", part)

    for route, path_item in mapping(root.get("paths")).items():
        if not route.startswith("/"):
            continue
        template = re.sub(r"\{[^/{}]+\}", "{}", route)
        item = mapping(path_item)
        for verb, spec in item.items():
            if verb not in ("get", "post", "put", "delete", "patch"):
                continue
            definition = mapping(spec)
            key = definition.get("operationId")
            name = scalar(key)
            servers = definition.get("servers", item.get("servers", root.get("servers")))
            if name:
                body = mapping(definition.get("requestBody"))
                media = mapping(mapping(body.get("content")).get("application/json"))
                yield from reference(operation(path, name), "accepts_body", media.get("schema"))
            line = spec.start_mark.line + 1
            target = operation(path, name or verb.upper() + " " + template)
            entries = servers.value if isinstance(servers, yaml.SequenceNode) else []
            if not entries:
                yield f"contract-route:{path}#{verb.upper()} {template}", "defines_operation", target, line
            for server in entries:
                base = scalar(mapping(server).get("url")) or ""
                url = urlsplit(base)
                if not url.scheme and not url.netloc:
                    yield (
                        f"contract-route:{path}#{verb.upper()} {url.path.rstrip('/')}{template}",
                        "defines_operation",
                        target,
                        line,
                    )
                if (
                    url.scheme in ("http", "https")
                    and url.hostname
                    and url.username is None
                    and not url.query
                    and not url.fragment
                    and "{" not in base
                ):
                    http = f"http:{verb.upper()} {base.rstrip('/')}{template}"
                    yield http, "defines_operation", target, key.start_mark.line + 1 if key else line


def template_calls(db):
    """Join literal compiler calls to one best visible template, after exact matches."""
    from collections import defaultdict

    from contextvoyage.http_links import specificity

    def split(node):
        # Keep method, scheme and entire authority together. Only path segments vary.
        prefix, _, rest = node.partition("://")
        authority, _, path = rest.partition("/")
        parts = tuple(path.split("/"))
        return (prefix, authority, len(parts)), parts

    exact = set()
    templates = defaultdict(dict)
    for path, node, target in db.execute(
        "SELECT path,src,dst FROM edges WHERE src GLOB 'http:*' AND rel='defines_operation'"
    ):
        if not target.startswith(operation(path, "")):
            continue
        exact.add(node)
        if "{}" in node:
            key, parts = split(node)
            templates[key][node] = parts
    if not templates:
        return
    for path, src, dst, line in db.execute(
        "SELECT path,src,dst,line FROM edges WHERE rel='ts_http' AND dst GLOB 'http:*' ORDER BY path,line,src,dst"
    ):
        if dst in exact or "{" in dst or "}" in dst:
            continue
        key, parts = split(dst)
        matches = {
            template: score
            for template, pattern in templates.get(key, {}).items()
            if (score := specificity(pattern, parts)) is not None
        }
        if matches:
            best = max(matches.values())
            winners = [name for name, score in matches.items() if score == best]
            if len(winners) == 1:
                yield path, src, "ts_http_template", winners[0], line


def implementations(db):
    """Collect only visible, checkout-qualified implementation candidates."""
    candidates = {}
    for path, node, target, line in db.execute(
        "SELECT path,src,dst,line FROM edges WHERE rel='implemented_by' AND path NOT GLOB '@*'"
    ):
        # The Java extractor uses operation() too. Do not trust an unqualified
        # method name, or a publication claiming another checkout's handler.
        if node.startswith(operation(path, "")) and target.startswith(f"java:{path}."):
            candidates.setdefault(node, set()).add((path, line, target))
    return candidates


def coverage(db, paths):
    """Describe available TypeScript evidence without inferring missing providers."""
    if not any(path.endswith(".ts") and not path.endswith(".d.ts") for path in paths):
        return ""
    settings = dict(
        db.execute("SELECT key,value FROM metadata WHERE key IN ('mode','typescript_diagnostics')")
    )
    if settings.get("mode") == "hub":
        return (
            "Only published TypeScript calls are visible. Compiler coverage is unknown. "
            "A specification can link without a visible handler."
        )
    if settings.get("typescript_diagnostics") != "enabled":
        return "TypeScript compiler off. Index with --typescript to resolve supported OpenAPI consumers."
    return "TypeScript compiler enabled. OpenAPI matches require the HTTP method and full URL. Literal values matched to path parameters are inferred."
