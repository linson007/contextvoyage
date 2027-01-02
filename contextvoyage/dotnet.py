"""C# syntax evidence for service registrations, constructors and ASP.NET Core routes."""

import re
from collections import defaultdict

from contextvoyage.injection import record


def parse(path, source, regions, ports):
    from contextvoyage import aspnet, aspnet_conventions, dotnet_calls, dotnet_contracts, dotnet_http, orm
    from contextvoyage.grpc_links import nodes
    from contextvoyage.languages import check_syntax, field, parser, text

    grammar = parser("csharp")
    data = source.encode()
    tree = grammar.parse(data)
    if tree.root_node.has_error:
        from contextvoyage.syntax_retry import retry

        tree = retry(grammar, tree, "csharp", path, data)
    check_syntax(path, tree)
    root = tree.root_node

    def type_name(node):
        name = text(node).removeprefix("global::").removesuffix("?")
        return name if re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name) else None

    def parameter_list(node):
        return next((c for c in node.named_children if c.type == "parameter_list"), None)

    def modifiers(node):
        return {text(c) for c in node.named_children if c.type == "modifier"}

    def constructor(owner, params, scope):
        for param in params.named_children:
            if param.type != "parameter" or any(c.type == "attribute_list" for c in param.named_children):
                continue
            typ = type_name(field(param, "type"))
            if typ:
                record(ports, "cs_param", owner, param.start_point.row + 1, typ, scope)

    def registration(call, scope):
        dotnet_http.registration(call, scope[0], scope[1:], ports, builders)
        member = field(call, "function")
        if not member or member.type != "member_access_expression":
            return
        method = field(member, "name")
        if method.type != "generic_name":
            return
        kind = text(method.named_children[0])
        if kind not in {"AddScoped", "AddSingleton", "AddTransient"}:
            return
        args = method.named_children[-1].named_children
        if len(args) not in (1, 2):
            return
        service, impl = type_name(args[0]), type_name(args[-1])
        if not service:
            return
        receiver = text(field(member, "expression"))
        expression = call.parent
        straight = expression.type == "expression_statement" and expression.parent.type in (
            "block",
            "global_statement",
        )
        parent = expression
        while parent and parent.type not in ("method_declaration", "global_statement"):
            parent = parent.parent
        if parent is None:
            return
        if parent.type == "method_declaration":
            params = field(parent, "parameters")
            if not any(
                text(field(p, "name")) == receiver
                and text(field(p, "type"))
                in ("IServiceCollection", "Microsoft.Extensions.DependencyInjection.IServiceCollection")
                for p in params.named_children
            ):
                return
            straight = straight and expression.parent == field(parent, "body")
        elif receiver not in builders:
            return
        # A factory, instance, or conditional registration can change the selection.
        if not straight or field(call, "arguments").named_child_count:
            impl = None
        record(
            ports, "cs_registration", "csharp:" + path, call.start_point.row + 1, kind, service, impl, scope
        )

    def visit(body, namespace, imports, relative=()):
        children = body.named_children
        directives = [
            c for c in children if c.type == "using_directive" and c.named_children and "=" not in text(c)
        ]
        imports = imports + [text(c.named_children[-1]) for c in directives]
        # Only a using inside the namespace body can refer to its child.
        # Retain the absolute candidate too so competing types prevent a link.
        if namespace:
            relative = (
                *relative,
                *(
                    namespace + "." + text(c.named_children[-1])
                    for c in directives
                    if "::" not in text(c) and not any(t.type == "static" for t in c.children)
                ),
            )
        for item in children:
            if item.type == "file_scoped_namespace_declaration":
                visit(item, text(field(item, "name")), imports, relative)
            elif item.type == "namespace_declaration":
                nested = text(field(item, "name"))
                visit(field(item, "body"), (namespace + "." if namespace else "") + nested, imports, relative)
            elif item.type in (
                "record_declaration",
                "struct_declaration",
                "enum_declaration",
                "delegate_declaration",
            ):
                # These receiver kinds have no method resolver here. A coincident
                # name can make an ordinary class in a different file ambiguous.
                if identity := field(item, "name"):
                    record(
                        ports,
                        "cs_ambiguity",
                        "csharp:" + path,
                        item.start_point.row + 1,
                        dotnet_calls.binding_name(text(identity)),
                    )
            elif item.type in ("interface_declaration", "class_declaration"):
                name = text(field(item, "name"))
                # An alternate spelling can hide a plain receiver in a sibling
                # file. It is a reason to withhold a link, never to create one.
                canonical = dotnet_calls.binding_name(name)
                if canonical != name:
                    record(ports, "cs_ambiguity", "csharp:" + path, item.start_point.row + 1, canonical)
                if regions is not None:
                    regions.append((item.start_point.row + 1, item.end_point.row + 1, "class", name))
                qualified = namespace + "." + name if namespace else name
                owner = "csharp:" + path + "." + qualified
                members = field(item, "body")
                generics = next((c for c in item.named_children if c.type == "type_parameter_list"), None)
                concrete = item.type == "class_declaration" and not modifiers(item) & {"abstract", "static"}
                if not generics:
                    record(ports, "cs_type", owner, item.start_point.row + 1, qualified, concrete)
                if not members:
                    continue
                methods = [c for c in members.named_children if c.type == "method_declaration"]
                primary = parameter_list(item)
                dotnet_calls.collect(
                    path,
                    item,
                    owner,
                    qualified,
                    methods,
                    primary,
                    [namespace, *imports],
                    ports,
                    aliases,
                    regions=regions,
                    relative=relative,
                    type_parameters=generics,
                )
                if generics:
                    continue
                if concrete and "public" in modifiers(item):
                    edges.extend(aspnet.controller(owner, item, methods, imports, ports))
                    aspnet_conventions.transformer(item, qualified, methods, imports, ports)
                for method in methods:
                    params = list(aspnet.endpoint_params(method, imports))
                    block = field(method, "body")
                    if params and block and block.type == "block":
                        edges.extend(aspnet.minimal(owner, block, params))
                constructors = [
                    parameter_list(c)
                    for c in members.named_children
                    if c.type == "constructor_declaration" and "public" in modifiers(c)
                ]
                edges.extend(orm.csharp_model(path, item))
                edges.extend(dotnet_contracts.contracts(path, owner, item, methods, primary))
                if primary:
                    constructors.append(primary)
                    edges.extend(dotnet_http.requests(owner, qualified, primary, members, methods, ports))
                if concrete and len(constructors) == 1:
                    constructor(owner, constructors[0], [namespace, *imports])
                for call in nodes(members, "invocation_expression"):
                    registration(call, [namespace, *imports])
            elif item.type == "global_statement":
                edges.extend(dotnet_contracts.subscriptions(path, "csharp:" + path, item, set()))
                for var in nodes(item, "variable_declarator"):
                    value = var.named_children[-1]
                    name = text(field(var, "name"))
                    if value.type == "invocation_expression" and text(field(value, "function")) in (
                        "WebApplication.CreateBuilder",
                        "Host.CreateApplicationBuilder",
                        "WebAssemblyHostBuilder.CreateDefault",
                    ):
                        builders.add(name + ".Services")
                    elif (
                        value.type == "object_creation_expression"
                        and text(field(value, "type")) == "ServiceCollection"
                    ):
                        builders.add(name)
                for call in nodes(item, "invocation_expression"):
                    registration(call, [namespace, *imports])

    edges = list(aspnet.minimal("csharp:" + path, root))
    aliases = set()
    for directive in nodes(root, "using_directive"):
        global_using = any(c.type == "global" for c in directive.children)
        shadow = None
        if alias := field(directive, "name"):
            shadow = dotnet_calls.binding_name(text(alias))
        elif "=" in text(directive):
            shadow = "*"
        elif any(c.type == "static" for c in directive.children):
            # A static import can introduce nested types or fields from an assembly.
            shadow = "*"
        if shadow:
            aliases.add(shadow)
            if global_using:
                record(ports, "cs_ambiguity", "csharp:" + path, directive.start_point.row + 1, shadow)
        elif global_using and directive.named_children:
            record(
                ports,
                "cs_global",
                "csharp:" + path,
                directive.start_point.row + 1,
                text(directive.named_children[-1]),
            )
    builders = set()
    dotnet_http.startup(root, path, ports)
    visit(root, "", [])
    aspnet_conventions.conventions(root, ports, builders)
    return edges


def dotnet_links(db, facts, link):
    definitions = defaultdict(list)
    for path, owner, line, (name, concrete) in facts["cs_type"]:
        definitions[name].append((owner, path, line, concrete))

    def qualify(name, scope):
        choices = {f"{prefix}.{name}" if prefix else name for prefix in ["", *scope]}
        matches = [n for n in choices if n in definitions]
        if len(matches) == 1 and len(definitions[matches[0]]) == 1:
            return matches[0]

    from contextvoyage import dotnet_calls

    dotnet_calls.resolve(db, facts, qualify)
    registrations = defaultdict(list)
    for path, _, line, (kind, service, impl, scope) in facts["cs_registration"]:
        if key := qualify(service, scope):
            registrations[key].append((kind, qualify(impl, scope) if impl else None, path, line))
    for path, owner, line, (typ, scope) in facts["cs_param"]:
        key = qualify(typ, scope)
        options = registrations.get(key, [])
        if len(options) == 1:
            kind, impl, source, at = options[0]
            if impl:
                target, provider, n, concrete = definitions[impl][0]
                if concrete:
                    link(path, owner, line, "dotnet", kind, target, provider, n, source, at)
