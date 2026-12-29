"""Conservative C# static call families and transactional outbox evidence."""

import json
import re
from collections import defaultdict

from depvoyage.aspnet_conventions import compact
from depvoyage.dotnet_contracts import allocation, parameters, stable, topic
from depvoyage.dotnet_http import args
from depvoyage.grpc_links import nodes
from depvoyage.injection import record
from depvoyage.languages import field, text


def modifiers(node):
    return {text(c) for c in node.named_children if c.type == "modifier"}


def typed_fields(body, types):
    fields = {}
    for member in body.named_children:
        if member.type != "field_declaration" or "readonly" not in modifiers(member):
            continue
        for declaration in nodes(member, "variable_declaration"):
            typ = text(field(declaration, "type"))
            if types.fullmatch(typ):
                for variable in declaration.named_children:
                    if variable.type == "variable_declarator":
                        fields[text(field(variable, "name"))] = typ
    return fields


SERVICE = re.compile(r"I\w*IntegrationEventService")
LOG = re.compile("IIntegrationEventLogService")


def outbox_sink(owner, method, params, fields, ports):
    """Only a transaction-bound save of the same argument qualifies as a sink."""
    if len(params) != 1 or params[0][0] != "IntegrationEvent":
        return
    body = field(method, "body")
    if not body or body.type != "block" or not stable(body, params[0][1]):
        return
    for statement in body.named_children:
        if statement.type != "expression_statement":
            continue
        for call in nodes(statement, "invocation_expression", skip=("lambda_expression",)):
            member = field(call, "function")
            if (
                not member
                or member.type != "member_access_expression"
                or text(field(member, "name")) != "SaveEventAsync"
            ):
                continue
            receiver = text(field(member, "expression"))
            values = args(call)
            if (
                receiver in fields
                and stable(body, receiver)
                and len(values) == 2
                and (
                    call.parent == statement
                    or (call.parent.type == "await_expression" and call.parent.parent == statement)
                )
                and text(values[0]) == params[0][1]
                and re.fullmatch(
                    r"\w+\.(?:GetCurrentTransaction\(\)|Database\.CurrentTransaction)", compact(values[1])
                )
            ):
                record(ports, "cs_save", owner, call.start_point.row + 1)


def collect(
    path, item, owner, qualified, methods, primary, scope, ports, aliases, *, relative, type_parameters
):
    members = field(item, "body")
    # An open generic can call an ordinary helper. It cannot supply a
    # concrete static target, registration or outbox under its bare name.
    if type_parameters:
        params = [
            text(field(p, "name")) for p in type_parameters.named_children if p.type == "type_parameter"
        ]
        owner += "<" + ",".join(params) + ">"
        aliases = aliases.union(params)
    static = not type_parameters and "static" in modifiers(item)
    base = next((n for n in item.named_children if n.type == "base_list"), None)
    interfaces = []
    if not type_parameters and base and item.type == "class_declaration":
        for n in base.named_children:
            interface = compact(n).rsplit(".", 1)[-1]
            if SERVICE.fullmatch(interface):
                interfaces.append(interface)
                record(ports, "cs_implementation", owner, item.start_point.row + 1, interface, scope)

    names = {text(field(m, "name")) for m in members.named_children if m.type == "property_declaration"}
    for member in members.named_children:
        if member.type == "field_declaration":
            names.update(text(field(n, "name")) for n in nodes(member, "variable_declarator"))
    services = {} if type_parameters else typed_fields(members, SERVICE)
    logs = typed_fields(members, LOG)
    for typ, name in parameters(primary):
        if not type_parameters and SERVICE.fullmatch(typ):
            services[name] = typ
        if LOG.fullmatch(typ):
            logs[name] = typ
    constructors = [m for m in members.named_children if m.type == "constructor_declaration"]
    for method in [*methods, *constructors]:
        name = text(field(method, "name"))
        body = field(method, "body")
        params = list(parameters(field(method, "parameters")))
        if not body:
            continue
        mods = modifiers(method)
        signature = field(method, "parameters")
        if (
            static
            and "static" in mods
            and mods & {"public", "internal"}
            and signature
            and len(params) == len(signature.named_children)
        ):
            generics = next((n for n in method.named_children if n.type == "type_parameter_list"), None)
            required = len(params)
            for p in reversed(signature.named_children):
                if p.type != "parameter" or not any(c.type == "=" for c in p.children):
                    break
                required -= 1
            record(
                ports,
                "cs_static",
                owner,
                method.start_point.row + 1,
                qualified,
                name,
                required,
                len(params),
                len(generics.named_children) if generics else 0,
            )
        if len(interfaces) == 1 and method.type == "method_declaration" and name == "AddAndSaveEventAsync":
            outbox_sink(owner, method, params, logs, ports)
        shadowed = {key for _, key in params} | aliases
        shadowed.update(text(field(n, "name")) for n in nodes(method, "type_parameter"))
        checked = {}
        for call in nodes(
            body, "invocation_expression", skip=("local_function_statement", "class_declaration")
        ):
            member = field(call, "function")
            if not member or member.type != "member_access_expression":
                continue
            receiver = field(member, "expression")
            if receiver.type != "identifier":
                continue
            typ = text(receiver)
            method_name = field(member, "name")
            line = method_name.start_point.row + 1
            if typ in shadowed or typ in {n for _, n in parameters(primary)} - services.keys():
                continue
            if typ in services and text(method_name) == "AddAndSaveEventAsync" and stable(body, typ):
                values = args(call)
                event = allocation(values[0], call) if len(values) == 1 else None
                if event:
                    record(ports, "cs_enqueue", owner, line, services[typ], topic(path, event), scope)
                continue
            if not typ[:1].isupper() or typ in names:
                continue
            if typ not in checked:
                checked[typ] = stable(body, typ)
            if not checked[typ]:
                continue
            count = 0
            if method_name.type == "generic_name":
                count = len(method_name.named_children[-1].named_children)
                method_name = method_name.named_children[0]
            arguments = field(call, "arguments")
            if not arguments or any(n.type != "argument" for n in arguments.named_children):
                continue
            record(
                ports,
                "cs_use",
                owner + "." + name,
                line,
                typ,
                text(method_name),
                len(arguments.named_children),
                count,
                [*scope, *relative],
            )


def resolve(db, facts, qualify):
    usings = defaultdict(set)
    for path, _, _, (namespace,) in facts["cs_global"]:
        usings[path.rpartition("/")[0]].add(namespace)

    def imports(path, scope):
        result = set(scope)
        parent = path.rpartition("/")[0]
        while parent:
            result.update(usings.get(parent, ()))
            parent = parent.rpartition("/")[0]
        return result

    declarations = defaultdict(list)
    for path, owner, _, (typ, name, minimum, maximum, generic) in facts["cs_static"]:
        declarations[typ, name].append((path, owner + "." + name, minimum, maximum, generic))
    edges = set()
    for path, source, line, (typ, name, arity, generic, scope) in facts["cs_use"]:
        options = [
            (p, k)
            for p, k, lo, hi, g in declarations.get((qualify(typ, imports(path, scope)), name), ())
            if lo <= arity <= hi and (not generic or generic == g)
        ]
        if len(options) == 1 and options[0][0] != path:
            edges.add((path, source, "cs_calls", options[0][1], line))

    # Count all visible implementations, including alternatives with no
    # recognizable transaction save. A missing sink cannot disambiguate DI.
    implementations = defaultdict(list)
    for path, owner, _, (interface, scope) in facts["cs_implementation"]:
        implementations[interface].append((qualify(interface, imports(path, scope)), owner))
    saves = defaultdict(list)
    for path, owner, line, _ in facts["cs_save"]:
        saves[owner].append((path, line))
    for path, source, line, (interface, target, scope) in facts["cs_enqueue"]:
        choices = implementations[interface]
        if len(choices) != 1:
            continue
        typ, provider = choices[0]
        if not typ or typ != qualify(interface, imports(path, scope)):
            continue
        matches = saves[provider]
        if len(matches) != 1:
            continue
        sink, at = matches[0]
        edges.add((path, source, "queues_event", target, line))
        db.execute(
            "INSERT INTO bindings VALUES(?,?,?,?,?)",
            (path, json.dumps([source, target]), "di_outbox", json.dumps([sink, at]), line),
        )
    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)", sorted(edges))
