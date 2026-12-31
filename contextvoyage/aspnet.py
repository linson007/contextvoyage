"""ASP.NET Core route declarations visible in a single C# syntax tree."""

import re
from collections import defaultdict

from contextvoyage.aspnet_conventions import slug
from contextvoyage.grpc_links import nodes
from contextvoyage.languages import field, string, text

VERBS = ("Get", "Post", "Put", "Patch", "Delete")
MVC = "Microsoft.AspNetCore.Mvc"
ROUTING = "Microsoft.AspNetCore.Routing"
BUILDER = "Microsoft.AspNetCore.Builder"


def template(node, *, mvc=False):
    value = string(node)
    if value is None or "//" in value or (not mvc and value.startswith("~/")):
        return None
    for part in value.removeprefix("~/").split("/"):
        if mvc and part in ("[controller]", "[action]"):
            continue
        if part in {".", ".."} or not re.fullmatch(r"[\w.-]*|\{\w+(?::\w+)?\}", part):
            return None
    return value


def join(prefix, suffix):
    parts = (prefix.strip("/"), suffix.removeprefix("~/").strip("/"))
    return "/" + "/".join(p for p in parts if p)


def attributes(node, imports):
    result = defaultdict(list)
    for group in node.named_children:
        if group.type != "attribute_list":
            continue
        for attr in group.named_children:
            if attr.type != "attribute":
                continue
            raw = text(field(attr, "name")).removeprefix("global::").removesuffix("Attribute")
            namespace, _, name = raw.rpartition(".")
            if namespace != MVC and (namespace or MVC not in imports):
                continue
            args = next((c for c in attr.named_children if c.type == "attribute_argument_list"), None)
            value = ""
            if args and args.named_children:
                arg = args.named_children[0]
                value = template(arg.named_children[0], mvc=True) if len(arg.named_children) == 1 else None
            result[name].append((attr.start_point.row + 1, value))
    return result


def controller(owner, item, methods, imports, ports):
    attrs = attributes(item, imports)
    if attrs.keys() & {"NonController", "Area"}:
        return
    name = text(field(item, "name"))
    base = next((text(c) for c in item.named_children if c.type == "base_list"), "")
    if not (
        name.endswith("Controller")
        or attrs.keys() & {"ApiController", "Controller"}
        or (MVC in imports and re.match(r":\s*Controller(?:Base)?\b", base))
        or ("Ardalis.ApiEndpoints" in imports and re.match(r":\s*EndpointBase(?:Async|Sync)\b", base))
    ):
        return
    for method in methods:
        mods = {text(c) for c in method.named_children if c.type == "modifier"}
        if "public" not in mods or mods & {"static", "abstract"}:
            continue
        if any(c.type == "type_parameter_list" for c in method.named_children):
            continue
        tags = attributes(method, imports)
        action = text(field(method, "name"))
        if tags.keys() & {"NonAction", "Area", "AcceptVerbs"}:
            continue
        for verb in VERBS:
            for line, route in tags.get("Http" + verb, ()):
                if route is None or (route and "Route" in tags):
                    continue
                for _, suffix in tags.get("Route", [(line, route)]):
                    if suffix is None or (not suffix and "Route" not in attrs and "Route" not in tags):
                        continue
                    absolute = suffix.startswith(("/", "~/"))
                    for _, prefix in [(line, "")] if absolute else attrs.get("Route", [(line, "")]):
                        if prefix is None:
                            continue
                        path = join(prefix.removeprefix("~/"), suffix)
                        if "[action]" in path and (action.endswith("Async") or "ActionName" in tags):
                            continue
                        controller = name.removesuffix("Controller")
                        normal = path.replace("[controller]", controller).replace("[action]", action)
                        target = f"route:{verb.upper()} {normal}"
                        if path != normal:
                            alternative = path.replace("[controller]", slug(controller)).replace(
                                "[action]", slug(action)
                            )
                            ports.append((target, "svc_asp_tokens", alternative, line))
                        yield owner, "handles", target, line


def endpoint_params(method, imports):
    for param in field(method, "parameters").named_children:
        if param.type != "parameter":
            continue
        name = text(field(param, "type")).removeprefix("global::")
        for namespace, typ in ((ROUTING, "IEndpointRouteBuilder"), (BUILDER, "WebApplication")):
            # Web SDK projects can import routing implicitly. A typed extension returning a
            # route group supplies two independent markers without needing a global using.
            extension = (
                typ == "IEndpointRouteBuilder"
                and text(field(method, "returns")) == "RouteGroupBuilder"
                and any(text(c) == "this" for c in param.named_children if c.type == "modifier")
            )
            if name == namespace + "." + typ or (name == typ and (namespace in imports or extension)):
                yield text(field(param, "name"))


def group_prefix(receiver, apps):
    """Allow inline MapGroup calls without following arbitrary extension methods."""
    parts = []
    while receiver.type == "invocation_expression":
        member = field(receiver, "function")
        if member.type != "member_access_expression" or text(field(member, "name")) != "MapGroup":
            return None
        args = field(receiver, "arguments").named_children
        if len(args) != 1 or len(args[0].named_children) != 1:
            return None
        segment = template(args[0].named_children[0])
        if segment is None:
            return None
        parts.append(segment)
        receiver = field(member, "expression")
    prefix = apps.get(text(receiver))
    if prefix is not None:
        for part in reversed(parts):
            prefix = join(prefix, part)
        return prefix


def minimal(owner, body, params=()):
    """Track straight-line builder, app and route group declarations in one block."""
    blocked = {
        text(field(n, "left"))
        for n in nodes(body, "assignment_expression", skip=("class_declaration", "namespace_declaration"))
    }
    apps = {name: "" for name in params if name not in blocked}
    builders = set()
    for stmt in body.named_children:
        if stmt.type == "global_statement":
            stmt = stmt.named_children[0]
        if stmt.type not in ("local_declaration_statement", "expression_statement"):
            continue
        variable = None
        if stmt.type == "local_declaration_statement":
            declarators = list(nodes(stmt, "variable_declarator", skip=("lambda_expression",)))
            if len(declarators) != 1:
                continue
            variable = text(field(declarators[0], "name"))
            if variable in blocked:
                continue
            call = declarators[0].named_children[-1]
        else:
            call = stmt.named_children[0]
        direct = call
        while call.type == "invocation_expression":
            member = field(call, "function")
            if member.type != "member_access_expression":
                break
            receiver = field(member, "expression")
            target, method = text(receiver), text(field(member, "name"))
            args = [a for a in field(call, "arguments").named_children if a.type == "argument"]
            if (
                method == "HasApiVersion"
                and variable
                and len(args) in (1, 2)
                and all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text(arg)) for arg in args)
            ):
                # Version metadata preserves the literal group prefix. Do not infer a version.
                call = receiver
                continue
            if variable and target == "WebApplication" and method == "CreateBuilder":
                builders.add(variable)
            elif variable and target in builders and method == "Build" and not args:
                apps[variable] = ""
            elif method.startswith("Map") and args and len(args[0].named_children) == 1:
                prefix = group_prefix(receiver, apps)
                route = template(args[0].named_children[0])
                if route is None or prefix is None:
                    break
                path = join(prefix, route)
                if variable and method == "MapGroup" and len(args) == 1:
                    apps[variable] = path
                elif (
                    method == "MapFallbackToFile"
                    and call == direct
                    and not variable
                    and len(args) == 1
                    and route
                    and not prefix
                    and "{" not in route
                ):
                    # ASP.NET Core 7+ default static-file fallback. Never join this catch-all to a client.
                    for verb in ("GET", "HEAD"):
                        yield (
                            owner,
                            "handles",
                            "route:" + verb + " /{*path:nonfile}",
                            call.start_point.row + 1,
                        )
                elif method[3:] in VERBS and len(args) == 2:
                    yield owner, "handles", f"route:{method[3:].upper()} {path}", call.start_point.row + 1
                break
            call = receiver
            variable = None
