"""Join TypeScript client calls to the endpoint tables that name their URLs.

A client library often keeps every URL in one configuration builder and calls it by key:

    const BOOKS = (env) => {
      const base = `${env.origin}/library/v1`
      return { endpoints: { detail: `${base}/books/:id` } }
    }
    const settings = { platforms: { catalog: BOOKS(env) } }
    client({ uri: settings.platforms.catalog.endpoints.detail.replace(":id", id), verb: "get" })

Each file contributes facts, and `resolve` joins them across the checkout. Four kinds of
fact exist, all stored as bindings so incremental refresh and replicas keep working:

    svc_endpoint           [builder, key, template]      one table entry
    svc_endpoint_platform  [platform, builder]           `platform: BUILDER(env)`
    svc_endpoint_use       [verb, platform, key, table]  one call site
    svc_endpoint_route     [verb, platform, route]      an inline path after a runtime base URI
"""

import json
import re
from collections import defaultdict

from contextvoyage import values
from contextvoyage.languages import field, text

CHAIN = re.compile(r"(?:\w+\.)*platforms\.(\w+)\.endpoints\.(\w+)")
LOCAL = re.compile(r"endpoints\.(\w+)")
# `${env.platforms.catalog.baseUri}/${env.tenant}/${env.zone}/books/${id}` keeps its literal route.
BASE = re.compile(r"`\$\{(?:\w+\.)*platforms\.(\w+)\.baseUri\}((?:/(?:[\w.-]+|\$\{[^{}`]*\}))+)`")
PARAMETER = re.compile(r"(?<=/):\w+")
BUILDER = re.compile(r"[A-Z][A-Z0-9_]*")
VERBS = {"get", "post", "put", "patch", "delete", "head", "options"}
LIMIT = 4096
BASE_KEY = "@base"


def walk(root, *types):
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type in types:
            yield node
        pending.extend(reversed(node.named_children))


def object_pairs(node):
    return {
        text(field(pair, "key")).strip("'\""): field(pair, "value")
        for pair in node.named_children
        if pair.type == "pair"
    }


def template(value, evaluate, local):
    """Evaluate a template, expanding the builder's own constants. Unknown parts become `{}`."""
    if value is None:
        return None
    result = evaluate(value)
    if result is None:
        return None
    for name, known in local.items():
        result = result.replace("${@" + name + "}", known)
    result = re.sub(r"\$\{[^{}]*\}", values.UNKNOWN, result)
    return PARAMETER.sub(values.UNKNOWN, result)


def tables(root, evaluate, ports, path):
    """Emit `svc_endpoint` for each builder that returns an `endpoints` object of templates."""
    for function in walk(root, "variable_declarator"):
        name = text(field(function, "name"))
        arrow = field(function, "value")
        if not BUILDER.fullmatch(name) or arrow is None or arrow.type != "arrow_function":
            continue
        body = field(arrow, "body")
        if body is None or body.type != "statement_block":
            continue
        local = {}
        for declaration in body.named_children:
            if declaration.type != "lexical_declaration":
                continue
            for item in declaration.named_children:
                if item.type == "variable_declarator" and field(item, "value") is not None:
                    found = template(field(item, "value"), evaluate, local)
                    if (
                        found
                        and field(item, "name").type == "identifier"
                        and found.startswith(values.UNKNOWN)
                    ):
                        local[text(field(item, "name"))] = found
        for statement in body.named_children:
            if statement.type != "return_statement" or not statement.named_children:
                continue
            result = statement.named_children[0]
            if result.type != "object":
                continue
            endpoints = object_pairs(result).get("endpoints")
            if endpoints is None or endpoints.type != "object":
                continue
            # An inline call writes only the route after `platforms.X.baseUri`, which a builder may
            # extend with a service path such as `/basket/v2`. Keep it under a reserved key.
            if (
                (base := local.get("baseUri"))
                and len(base) <= LIMIT
                and not re.search(r"[?#]", base)
                and route_of(base)
            ):
                ports.append(
                    (json.dumps([name, BASE_KEY, base]), "svc_endpoint", path, endpoints.start_point.row + 1)
                )
            for key, value in object_pairs(endpoints).items():
                found = template(value, evaluate, local)
                if found:
                    found = re.split(r"[?#]", found, maxsplit=1)[0]
                if key != BASE_KEY and found and len(found) <= LIMIT and route_of(found):
                    ports.append(
                        (json.dumps([name, key, found]), "svc_endpoint", path, value.start_point.row + 1)
                    )


def platforms(root, ports, path):
    """Emit `svc_endpoint_platform` for `platforms: { name: BUILDER(env) }`."""
    for pair in walk(root, "pair"):
        if text(field(pair, "key")) != "platforms":
            continue
        value = field(pair, "value")
        if value is None or value.type != "object":
            continue
        for name, call in object_pairs(value).items():
            if call.type == "call_expression" and BUILDER.fullmatch(text(field(call, "function"))):
                ports.append(
                    (
                        json.dumps([name, text(field(call, "function"))]),
                        "svc_endpoint_platform",
                        path,
                        call.start_point.row + 1,
                    )
                )


def uses(root, ports, prefix, scope_of):
    """Emit `svc_endpoint_use` for `client({ uri: <endpoint lookup>, verb: "get" })`."""
    for call in walk(root, "call_expression"):
        arguments = field(call, "arguments")
        first = arguments.named_children[0] if arguments and arguments.named_children else None
        if first is None or first.type != "object":
            continue
        fields = object_pairs(first)
        if "verb" not in fields or fields["verb"].type not in ("string", "template_string"):
            continue
        verb = text(fields["verb"]).strip("'\"`").lower()
        uri = fields.get("uri")
        if verb not in VERBS or uri is None:
            continue
        expression = text(uri)
        if (
            uri.type == "template_string"
            and len(expression) <= LIMIT
            and (inline := BASE.fullmatch(expression))
        ):
            # The route is written in place after a platform's base URI.
            route = re.sub(r"\$\{[^{}]*\}", values.UNKNOWN, inline[2])
            ports.append(
                (
                    json.dumps([verb, inline[1], route]),
                    "svc_endpoint_route",
                    ".".join(filter(None, (prefix, scope_name(call)))),
                    call.start_point.row + 1,
                )
            )
            continue
        # Allow `.replace(":x", y)` on the end. Nothing else may follow the key.
        base = re.sub(r"(?:\.replace\((?:[^()]|\([^()]*\))*\))+$", "", expression)
        chain, local = CHAIN.fullmatch(base), LOCAL.fullmatch(base)
        if not chain and not local:
            continue
        platform = chain[1] if chain else ""
        key = chain[2] if chain else local[1]
        # A destructured table has no platform in the expression. Find where it came from.
        table = "" if chain else scope_of(call, "endpoints") or ""
        ports.append(
            (
                json.dumps([verb, platform, key, table]),
                "svc_endpoint_use",
                ".".join(filter(None, (prefix, scope_name(call)))),
                call.start_point.row + 1,
            )
        )


def scope_name(node):
    """Name the enclosing function for the edge source, matching `languages.parse` scopes."""
    names = []
    while node is not None:
        if node.type in (
            "class_declaration",
            "method_definition",
            "function_declaration",
            "variable_declarator",
        ):
            name = field(node, "name")
            if name is not None:
                names.append(text(name))
        node = node.parent
    return ".".join(reversed(names))


def source_of(call, wanted):
    """For `const { endpoints } = env.platforms.account`, return `account`."""
    node = call.parent
    while node is not None:
        if node.type == "statement_block":
            for declaration in node.named_children:
                if declaration.type != "lexical_declaration":
                    continue
                for item in declaration.named_children:
                    pattern, value = field(item, "name"), field(item, "value")
                    if pattern is None or value is None or pattern.type != "object_pattern":
                        continue
                    if item.start_byte >= call.start_byte or not any(
                        child.type == "shorthand_property_identifier_pattern" and text(child) == wanted
                        for child in pattern.named_children
                    ):
                        continue
                    found = re.fullmatch(r"(?:\w+\.)*platforms\.(\w+)", text(value))
                    if found:
                        return found[1]
        node = node.parent
    return None


def extract(path, language, root, evaluate, ports):
    if ports is None:
        return
    tables(root, evaluate, ports, path)
    platforms(root, ports, path)
    uses(root, ports, f"{language}:{path}", source_of)


def resolve(db):
    """Return `(path, scope, line, verb, route, sites, platform)` for each call whose endpoint is unambiguous.

    The last field names the platform when the route was written in place, so the caller can
    match it to a registry service of the same name. Otherwise it is empty.

    A call joins only when exactly one builder is bound to the platform in its package
    and exactly one template exists for the key. The route starts at the first path
    segment, so a runtime base URI does not stand in for a host.
    """
    builders = defaultdict(lambda: defaultdict(set))
    for path, symbol, line in db.execute(
        "SELECT path,symbol,line FROM bindings WHERE role='svc_endpoint_platform'"
    ):
        platform, builder = json.loads(symbol)
        builders[platform, package(path)][builder].add((path, line))
    entries = defaultdict(lambda: defaultdict(set))
    for path, symbol, line in db.execute("SELECT path,symbol,line FROM bindings WHERE role='svc_endpoint'"):
        builder, key, found = json.loads(symbol)
        entries[builder, key, package(path)][found].add((path, line))
    for path, symbol, scope, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_endpoint_route' ORDER BY path,line"
    ):
        verb, platform, route = json.loads(symbol)
        bound = builders.get((platform, package(path)), {})
        sites = set()
        if len(bound) == 1:
            # Without exactly one builder and one base the route stays as written.
            (builder,) = bound
            found = entries.get((builder, BASE_KEY, package(path)), {})
            if len(found) == 1 and (base := route_of(next(iter(found)))):
                route = base.rstrip("/") + route
                sites = bound[builder] | next(iter(found.values()))
        yield path, scope, line, verb.upper(), route, sites, platform
    for path, symbol, scope, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_endpoint_use' ORDER BY path,line"
    ):
        verb, platform, key, table = json.loads(symbol)
        bound = builders.get((platform or table, package(path)), {})
        if len(bound) != 1:
            continue
        builder, mapping = next(iter(bound.items()))
        found = entries.get((builder, key, package(path)), {})
        if len(found) == 1:
            template, sites = next(iter(found.items()))
            if route := route_of(template):
                yield path, scope, line, verb.upper(), route, mapping | sites, ""


def package(path):
    """The folder that holds both a client and its configuration builders."""
    if path.startswith("lib/"):
        return "lib"
    return path.partition("/lib/")[0] if "/lib/" in path else path.rpartition("/")[0]


def route_of(found):
    """Drop the runtime base. `{}/library/v1/books/{}` keeps `/library/v1/books/{}`."""
    head, slash, rest = found.partition("/")
    return "/" + rest if slash and head in ("", values.UNKNOWN) and rest else None
