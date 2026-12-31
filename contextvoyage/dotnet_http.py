"""C# typed HttpClient use and Aspire resource evidence. No SDK, project files or DNS lookups."""

import json
import posixpath
import re
from collections import defaultdict

from contextvoyage.aspnet_conventions import compact
from contextvoyage.grpc_links import nodes
from contextvoyage.languages import field, string, text

HOST = r"[a-zA-Z0-9][a-zA-Z0-9.-]*"
DIRECT = re.compile(
    r"(?:(Get)(?:FromJson|String|Stream|ByteArray)?|(Post|Patch|Put)(?:AsJson)?|(Delete)(?:FromJson)?)Async"
)
LEAVES = ("lambda_expression", "local_function_statement", "class_declaration")


def args(call):
    arguments = field(call, "arguments")
    if not arguments:
        arguments = next((c for c in call.named_children if c.type == "argument_list"), None)
    result = []
    for arg in arguments.named_children if arguments else []:
        if arg.type != "argument" or len(arg.named_children) != 1:
            return []
        result.append(arg.named_children[0])
    return result


def direct(call, top=False):
    """Walk through fluent decorations but never a branch, nested argument or callback."""
    current = call
    while current.parent and current.parent.type == "member_access_expression":
        # A later configuration callback can replace the registered origin.
        if text(field(current.parent, "name")) in ("ConfigureHttpClient", "ConfigureHttpClientDefaults"):
            return False
        current = current.parent.parent
        if current.type != "invocation_expression":
            return False
    parent = current.parent
    if parent and parent.type == "variable_declarator":
        parent = parent.parent.parent
    if not parent or parent.type not in ("expression_statement", "local_declaration_statement"):
        return False
    outer = parent.parent
    if outer.type == "global_statement":
        return True
    return not top and outer.type == "block" and outer.parent.type == "method_declaration"


def startup(root, path, ports):
    owner = "csharp:" + path
    for node in root.named_children:
        if (
            node.type == "using_directive"
            and text(node).startswith("global using ")
            and "=" not in text(node)
        ):
            ports.append((text(node.named_children[-1]), "svc_cs_using", owner, node.start_point.row + 1))
    builders = set()
    writes = {text(field(n, "left")) for n in nodes(root, "assignment_expression", skip=LEAVES)}
    for stmt in root.named_children:
        if stmt.type != "global_statement":
            continue
        for call in nodes(stmt, "invocation_expression", skip=LEAVES):
            target = text(field(call, "function"))
            if (
                target == "DistributedApplication.CreateBuilder"
                and direct(call, top=True)
                and call.parent.type == "variable_declarator"
            ):
                builder = text(field(call.parent, "name"))
                if builder not in writes:
                    builders.add(builder)
            if not target.endswith(".AddDotnetProject") or target.rpartition(".")[0] not in builders:
                continue
            arguments = args(call)
            if not arguments:
                continue
            host = string(arguments[0])
            if not host or not re.fullmatch(HOST, host):
                continue
            folder = string(arguments[1]) if len(arguments) == 2 and direct(call, top=True) else None
            if folder and not re.fullmatch(r"(?:\.\./)*(?:[\w.-]+/)*[\w.-]+/?", folder):
                folder = None
            ports.append((host.lower(), "svc_cs_project", folder or "?", call.start_point.row + 1))


def collection(call, receiver, builders):
    parent = call.parent
    while parent and parent.type not in ("method_declaration", "global_statement"):
        parent = parent.parent
    if not parent:
        return False
    if parent.type == "global_statement":
        return receiver in builders
    for p in field(parent, "parameters").named_children:
        if p.type != "parameter":
            continue
        name = text(field(p, "name"))
        typ = text(field(p, "type"))
        if typ == "IServiceCollection" and receiver == name:
            return True
        if typ in ("IHostApplicationBuilder", "WebApplicationBuilder") and receiver == name + ".Services":
            return True
    return False


def registration(call, namespace, imports, ports, builders):
    function = field(call, "function")
    if not function or function.type != "member_access_expression":
        return
    name = text(field(function, "name"))
    match = re.fullmatch(r"AddHttpClient<([\w.]+)>", name)
    if not match:
        return
    # Keep an unknown entry for factories, branches and extra registrations of the same type.
    host = ""
    arguments = args(call)
    receiver = text(field(function, "expression"))
    if (
        len(arguments) == 1
        and direct(call)
        and arguments[0].type == "lambda_expression"
        and collection(call, receiver, builders)
    ):
        option = re.fullmatch(
            r'(\w+)=>\1\.BaseAddress=new(?:Uri)?\("(?:https\+http|https?)://(' + HOST + r')/?"\)',
            compact(arguments[0]),
        )
        if option:
            host = option[2].lower()
    scope = "|".join(sorted({namespace, *imports}))
    ports.append(
        (
            json.dumps([match[1], scope, host]),
            "svc_cs_client",
            match[1],
            call.start_point.row + 1,
        )
    )


def route(node, constants):
    value = string(node)
    if node.type == "identifier":
        value = constants.get(text(node))
    if not value:
        return
    path = re.split("[?#]", value, maxsplit=1)[0]
    if re.fullmatch(r"/?[\w./-]+", path) and "//" not in path and not set(path.split("/")) & {".", ".."}:
        return "/" + path.strip("/")


def requests(owner, qualified, params, members, methods, ports):
    if not params:
        return
    clients = {
        text(field(p, "name"))
        for p in params.named_children
        if p.type == "parameter" and text(field(p, "type")) in ("HttpClient", "System.Net.Http.HttpClient")
    }
    if not clients:
        return
    constants = {}
    for member in members.named_children:
        if member.type != "field_declaration" or not {
            text(c) for c in member.named_children if c.type == "modifier"
        } & {"readonly", "const"}:
            continue
        for var in nodes(member, "variable_declarator"):
            if value := string(var.named_children[-1]):
                constants[text(field(var, "name"))] = value
    for name in nodes(members, "assignment_expression"):
        assigned = text(field(name, "left")).removeprefix("this.")
        constants.pop(assigned, None)
        clients.discard(assigned.removesuffix(".BaseAddress"))
    for method in methods:
        unavailable = {
            text(field(p, "name")) for p in nodes(method, "parameter", "variable_declarator", skip=LEAVES)
        }
        visible = {k: v for k, v in constants.items() if k not in unavailable}
        writes = {text(field(n, "left")) for n in nodes(method, "assignment_expression")}
        messages = {}
        for var in nodes(method, "variable_declarator", skip=LEAVES):
            name = text(field(var, "name"))
            value = var.named_children[-1]
            if (
                value.type != "object_creation_expression"
                or text(field(value, "type")) != "HttpRequestMessage"
            ):
                continue
            arguments = args(value)
            if (
                len(arguments) != 2
                or writes & {name, name + ".RequestUri", name + ".Method"}
                or any(c.type == "initializer_expression" for c in value.named_children)
                or var.parent.parent.parent != field(method, "body")
            ):
                continue
            verb = re.fullmatch(r"HttpMethod\.(Get|Post|Put|Patch|Delete)", text(arguments[0]))
            if verb and (path := route(arguments[1], visible)):
                messages[name] = verb[1], path
        for arg in nodes(method, "argument"):
            # Passing the request to an unknown method can change its method or URI.
            name = text(arg)
            if name not in messages:
                continue
            parent = arg.parent.parent
            if parent.type != "invocation_expression" or not text(field(parent, "function")).endswith(
                ".SendAsync"
            ):
                messages.pop(name, None)
        for call in nodes(method, "invocation_expression", skip=LEAVES):
            func = field(call, "function")
            if (
                func.type != "member_access_expression"
                or text(field(func, "expression")) not in clients - unavailable
            ):
                continue
            arguments = args(call)
            if not arguments:
                continue
            name = text(field(func, "name")).partition("<")[0]
            if match := DIRECT.fullmatch(name):
                verb = next(group for group in match.groups() if group)
                path = route(arguments[0], visible)
                if value := string(arguments[0]):
                    from contextvoyage.extractors import endpoint

                    if re.fullmatch(r"https?://[\w.-]+(?::\d+)?(?:/[^\s]*)?", value) and (
                        url := endpoint(value)
                    ):
                        yield (
                            owner + "." + text(field(method, "name")),
                            "calls_" + verb.lower(),
                            url,
                            call.start_point.row + 1,
                        )
                        continue
            elif name == "SendAsync" and text(arguments[0]) in messages:
                verb, path = messages[text(arguments[0])]
            else:
                continue
            scope = owner + "." + text(field(method, "name"))
            line = call.start_point.row + 1
            if path:
                ports.append((json.dumps([qualified, verb.upper(), path]), "svc_cs_request", scope, line))
            yield scope, "calls_" + verb.lower(), f"unresolved:{scope}:{line}", line


def unit(path):
    return path.partition("/")[0] if "/" in path else ""


def resolve(db):
    """Require a single compatible registration and local Aspire project for each relative URL."""
    imports = defaultdict(list)
    registrations = defaultdict(list)
    projects = defaultdict(list)
    requests = []
    consumers = defaultdict(set)
    for path, line, role, symbol, node in db.execute(
        "SELECT path,line,role,symbol,node FROM bindings WHERE role GLOB 'svc_cs_*'"
    ):
        key = unit(path)
        if role == "svc_cs_using":
            imports[key, symbol].append((path, line))
        elif role == "svc_cs_client":
            name, scope, host = json.loads(symbol)
            registrations[key, name.rpartition(".")[2]].append((path, line, name, scope.split("|"), host))
        elif role == "svc_cs_project":
            folder = posixpath.normpath(posixpath.join(posixpath.dirname(path), node))
            valid = (
                re.fullmatch(r"[\w./-]+", node)
                and not node.startswith("/")
                and unit(folder + "/") == key
                and folder not in (".", "..")
            )
            projects[symbol].append((path, line, folder + "/" if valid else None))
        elif role == "svc_cs_request":
            qualified, verb, route = json.loads(symbol)
            consumers[key, qualified.rpartition(".")[2]].add((qualified, path))
            requests.append((path, node, line, qualified, verb, route))
    for path, src, line, qualified, verb, route in requests:
        if verb not in ("GET", "PUT", "POST", "DELETE", "PATCH") or not re.fullmatch(r"/[\w./-]*", route):
            continue
        key = unit(path)
        namespace, _, name = qualified.rpartition(".")
        configs = registrations.get((key, name), [])
        if len(configs) != 1 or len(consumers[key, name]) != 1:
            continue
        config, at, typ, scope, host = configs[0]
        if not re.fullmatch(HOST, host) or typ not in (name, qualified):
            continue
        sites = [(config, at)]
        if typ != qualified and namespace not in scope:
            found = [
                (file, n)
                for file, n in imports.get((key, namespace), [])
                if all(p.startswith(file.rpartition("/")[0] + "/") for p in (path, config))
            ]
            if len(found) != 1:
                continue
            sites.extend(found)
        targets = projects.get(host, [])
        if len(targets) != 1 or not targets[0][2] or unit(targets[0][0]) != key:
            continue
        app, n, prefix = targets[0]
        sites.append((app, n))
        yield path, src, line, verb, host, route, sites, prefix
