"""Source contracts for typed .NET event buses and explicit EF Core table mappings."""

import re

from contextvoyage.aspnet_conventions import compact
from contextvoyage.dotnet_http import LEAVES, args, direct, unit
from contextvoyage.grpc_links import nodes
from contextvoyage.languages import field, string, text
from contextvoyage.orm import mapping, table_name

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


def alternatives(expr, call):
    """An exhaustive assignment pair is evidence of alternatives, never a definite destination."""
    if expr.type != "identifier":
        return []
    statement = call.parent
    if statement.type == "await_expression":
        statement = statement.parent
    block = statement.parent
    if statement.type != "expression_statement" or block.type != "block":
        return []
    name = text(expr)
    declarations = [
        n
        for n in block.named_children
        if n.type == "local_declaration_statement" and compact(n) == "IntegrationEvent" + name + ";"
    ]
    if len(declarations) != 1:
        return []
    pairs = []
    for node in block.named_children:
        if node == declarations[0]:
            continue
        if node.type == "if_statement" and declarations[0].end_byte < node.start_byte < statement.start_byte:
            for branch in ("consequence", "alternative"):
                arm = field(node, branch)
                if not arm or arm.type != "block" or len(arm.named_children) != 1:
                    return []
                stmt = arm.named_children[0]
                if stmt.type != "expression_statement":
                    return []
                assignment = stmt.named_children[0]
                if (
                    assignment.type != "assignment_expression"
                    or text(field(assignment, "left")) != name
                    or text(field(assignment, "operator")) != "="
                ):
                    return []
                right = field(assignment, "right")
                if right.type != "object_creation_expression" or not (event := allocation(right, call)):
                    return []
                pairs.append(event)
        elif not stable(node, name):
            return []
    return pairs if len(pairs) == 2 and pairs[0] != pairs[1] else []


def sql_commands(path, owner, body, connections, sources):
    """A single constant CommandText on an executed local command. No substitution or DB access."""
    from contextvoyage.schemas import sql

    for block in nodes(body, "block", skip=LEAVES):
        available = set(connections)
        commands = set()
        assignments = {}
        unsafe = set()
        for statement in block.named_children:
            variables = list(nodes(statement, "variable_declarator", skip=("block", *LEAVES)))
            if statement.type == "local_declaration_statement" and len(variables) == 1:
                variable = variables[0]
                name = text(field(variable, "name"))
                value = compact(variable.named_children[-1])
                if any(value == src + ".CreateConnection()" for src in sources) and all(
                    stable(s, name) for s in block.named_children if s != statement
                ):
                    available.add(name)
                if any(value == conn + ".CreateCommand()" for conn in available) or re.fullmatch(
                    r"new(?:Sql|Npgsql|Sqlite)Command\(\)", value
                ):
                    if all(stable(s, name) for s in block.named_children if s != statement):
                        commands.add(name)
            for assignment in nodes(statement, "assignment_expression"):
                target = field(assignment, "left")
                if text(target) in commands:
                    unsafe.add(text(target))
                if target.type != "member_access_expression" or text(field(target, "name")) != "CommandText":
                    continue
                name = text(field(target, "expression"))
                if name not in commands:
                    continue
                rhs = field(assignment, "right")
                if (
                    name in assignments
                    or assignment.parent != statement
                    or text(field(assignment, "operator")) != "="
                    or statement.type != "expression_statement"
                ):
                    unsafe.add(name)
                    continue
                query = string(rhs)
                if (
                    rhs.type == "raw_string_literal"
                    and text(rhs).startswith('"""')
                    and not text(rhs).startswith('""""')
                ):
                    query = text(rhs)[3:-3]
                if query and len(query) <= 65536:
                    assignments[name] = (query, rhs.start_point.row)
                else:
                    unsafe.add(name)
            for execution in nodes(statement, "invocation_expression", skip=("block", *LEAVES)):
                fn = field(execution, "function")
                if (
                    not fn
                    or fn.type != "member_access_expression"
                    or not re.fullmatch(
                        r"Execute(?:Reader|NonQuery|Scalar)(?:Async)?", text(field(fn, "name"))
                    )
                ):
                    continue
                name = text(field(fn, "expression"))
                if name in assignments and name not in unsafe:
                    query, offset = assignments.pop(name)
                    for source, relation, table, line in sql(path, query):
                        if source.startswith(("file:", "sql:")):
                            source = owner
                        yield source, relation, table, offset + line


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
        if b"CommandText" in body.text:
            types = {
                n: t
                for t, n in [*parameters(primary), *parameters(field(method, "parameters"))]
                if stable(body, n)
            }
            connections = {
                n
                for n, t in types.items()
                if t in ("DbConnection", "SqlConnection", "NpgsqlConnection", "SqliteConnection")
            }
            sources = {n for n, t in types.items() if t in ("DbDataSource", "NpgsqlDataSource")}
            yield from sql_commands(path, owner, body, connections, sources)
        if not params and not buses and b"AddSubscription" not in body.text:
            continue
        builders = {k for k, t in params.items() if t == "IEventBusBuilder"}
        yield from subscriptions(path, owner, body, builders)
        senders = buses | {k for k, t in params.items() if t == "IEventBus"}
        configure = text(field(method, "name")) == "Configure" and len(entities) == 1
        tables = []
        properties = []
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
                if not event and len(values) == 1:
                    for possible in alternatives(values[0], call):
                        yield owner, "may_publish", topic(path, possible), line
                yield owner, "publishes", topic(path, event) if event else f"unresolved:{owner}:{line}", line
            elif (
                configure
                and text(name) == "ToTable"
                and params.get(receiver) == "EntityTypeBuilder<" + next(iter(entities)) + ">"
            ):
                values = args(call)
                table = None
                if len(values) in (1, 2) and direct(call):
                    table = table_name(string(values[0]), string(values[1]) if len(values) == 2 else "")
                tables.append((table, line, receiver))
            elif configure and text(name) == "HasColumnName" and direct(call):
                values = args(call)
                access = field(member, "expression")
                if len(values) != 1 or not string(values[0]) or access.type != "invocation_expression":
                    continue
                fn = field(access, "function")
                selector = args(access)
                if (
                    fn.type != "member_access_expression"
                    or text(field(fn, "name")) != "Property"
                    or len(selector) != 1
                ):
                    continue
                prop = re.fullmatch(r"(" + IDENT + r")=>\1\.(" + IDENT + r")", compact(selector[0]))
                if prop:
                    properties.append((text(field(fn, "expression")), prop[2], string(values[0]), line))
        if len(tables) == 1:
            table, line, builder = tables[0]
            if table:
                # Preserve the established single-name EF declaration.
                relation = "maps_table" if "." in table else "defines_table"
                yield owner, relation, "table:" + table, line
                for receiver, prop, col, n in properties:
                    if builder == receiver:
                        yield from mapping(path, next(iter(entities)), table, prop, col, n)
