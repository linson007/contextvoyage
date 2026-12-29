"""Source contracts for typed .NET event buses and explicit EF Core table mappings."""

import re

from depvoyage.aspnet_conventions import compact
from depvoyage.dotnet_http import LEAVES, args, direct, unit
from depvoyage.grpc_links import nodes
from depvoyage.languages import field, string, text

IDENT = r"[A-Za-z_]\w*"
EVENT = re.compile(r"[A-Za-z_]\w*IntegrationEvent")
SUBSCRIBE = re.compile(r"AddSubscription<([A-Za-z_]\w*IntegrationEvent),[A-Za-z_]\w*Handler>")


def parameters(params):
    if params:
        for p in params.named_children:
            if p.type == "parameter" and field(p, "type"):
                yield compact(field(p, "type")), text(field(p, "name"))


def stable(scope, name):
    """Reject shadowing, assignment and by-reference writes, even in nested blocks."""
    for node in nodes(
        scope,
        "parameter",
        "variable_declarator",
        "assignment_expression",
        "foreach_statement",
        "argument",
        "implicit_parameter",
        "single_variable_designation",
    ):
        if node.type == "argument":
            if re.fullmatch(r"(?:ref|out)\s+" + re.escape(name), text(node)):
                return False
        elif node.type in ("assignment_expression", "foreach_statement"):
            if text(field(node, "left")) == name:
                return False
        elif text(field(node, "name")) == name or text(node) == name:
            return False
    return True


def subscriptions(path, owner, body, builders):
    """Require the two-type registration on a typed builder or a fluent RabbitMQ setup."""
    for call in nodes(body, "invocation_expression", skip=LEAVES):
        member = field(call, "function")
        if not member or member.type != "member_access_expression":
            continue
        name = field(member, "name")
        if not name or name.type != "generic_name":
            continue
        match = SUBSCRIBE.fullmatch(compact(name))
        if (
            not match
            or not field(call, "arguments")
            or field(call, "arguments").named_children
            or not direct(call)
        ):
            continue
        receiver = field(member, "expression")
        while receiver.type == "invocation_expression":
            prior = field(receiver, "function")
            if prior.type != "member_access_expression":
                break
            method = compact(field(prior, "name"))
            if method == "AddRabbitMqEventBus":
                values = args(receiver)
                if len(values) == 1 and string(values[0]):
                    receiver = None
                break
            if not SUBSCRIBE.fullmatch(method):
                break
            receiver = field(prior, "expression")
        if receiver is None or text(receiver) in builders:
            yield owner, "consumes", topic(path, match[1]), name.start_point.row + 1


def topic(path, event):
    # A type name identifies a candidate contract within one top-level workspace
    # scope. Never merge it with a similarly named literal Kafka destination.
    return "topic:dotnet:" + (unit(path) or "~") + ":" + event


def allocation(expr, call):
    if expr.type == "identifier":
        # Only a single local created in the same block before the call.
        statement = call.parent
        if statement.type == "await_expression":
            statement = statement.parent
        if statement.type != "expression_statement" or statement.parent.type != "block":
            return None
        block = statement.parent
        name = text(expr)
        matches = [v for v in nodes(block, "variable_declarator") if text(field(v, "name")) == name]
        if len(matches) != 1:
            return None
        var = matches[0]
        declaration = var.parent.parent
        if (
            declaration.type != "local_declaration_statement"
            or declaration.parent != block
            or len([v for v in var.parent.named_children if v.type == "variable_declarator"]) != 1
            or declaration.end_byte >= statement.start_byte
            or any(not stable(s, name) for s in block.named_children if s != declaration)
        ):
            return None
        expr = var.named_children[-1]
    if expr.type == "object_creation_expression" and field(expr, "type"):
        value = text(field(expr, "type")).rsplit(".", 1)[-1]
        if EVENT.fullmatch(value):
            return value


def contracts(path, owner, item, methods, primary):
    base = next((c for c in item.named_children if c.type == "base_list"), None)
    entities = (
        set(re.findall(r"\bIEntityTypeConfiguration<(" + IDENT + r")>", compact(base))) if base else set()
    )
    members = field(item, "body")
    buses = {name for typ, name in parameters(primary) if typ == "IEventBus" and stable(members, name)}
    for method in methods:
        body = field(method, "body")
        if not body or body.type != "block":
            continue
        params = {
            name: typ
            for typ, name in parameters(field(method, "parameters"))
            if (typ in ("IEventBus", "IEventBusBuilder") or typ.startswith("EntityTypeBuilder<"))
            and stable(body, name)
        }
        if not params and not buses and b"AddSubscription" not in body.text:
            continue
        builders = {k for k, t in params.items() if t == "IEventBusBuilder"}
        yield from subscriptions(path, owner, body, builders)
        senders = buses | {k for k, t in params.items() if t == "IEventBus"}
        configure = text(field(method, "name")) == "Configure" and len(entities) == 1
        tables = []
        if not senders and not configure:
            continue
        for call in nodes(body, "invocation_expression", skip=LEAVES):
            member = field(call, "function")
            if not member or member.type != "member_access_expression":
                continue
            name = field(member, "name")
            receiver = text(field(member, "expression"))
            line = name.start_point.row + 1
            if text(name) == "PublishAsync" and receiver in senders:
                values = args(call)
                event = allocation(values[0], call) if len(values) == 1 else None
                yield owner, "publishes", topic(path, event) if event else f"unresolved:{owner}:{line}", line
            elif (
                configure
                and text(name) == "ToTable"
                and params.get(receiver) == "EntityTypeBuilder<" + next(iter(entities)) + ">"
            ):
                values = args(call)
                table = string(values[0]) if len(values) == 1 and direct(call) else None
                tables.append((table, line))
        if len(tables) == 1:
            table, line = tables[0]
            if table and re.fullmatch(IDENT, table):
                yield owner, "defines_table", "table:" + table.lower(), line
