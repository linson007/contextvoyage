"""Join single-valued framework injections inside one top-level permission scope."""

import ast
import json
import posixpath
import re
from collections import Counter, defaultdict, deque
from pathlib import PurePosixPath

from contextvoyage import py_links


def record(ports, role, owner, line, *items):
    ports.append((json.dumps(items, separators=(",", ":")), "di_" + role, owner, line))


def fastapi(path, tree, ports, module):
    """Seed dependency chains only at explicit FastAPI or APIRouter route decorators."""
    parts = list(PurePosixPath(path).with_suffix("").parts)
    unit = parts.pop(0) if len(parts) > 1 else ""
    if len(parts) > 1 and parts[0] == "src":
        parts.pop(0)
    package = parts[:-1]
    if parts[-1] == "__init__":
        parts.pop()
    aliases = py_links.imports(tree.body, package, "")
    declarations = Counter(n.name for n in tree.body if isinstance(n, (*py_links.FUNCTION, ast.ClassDef)))

    def reference(expr):
        names = []
        while isinstance(expr, ast.Attribute):
            names.append(expr.attr)
            expr = expr.value
        if not isinstance(expr, ast.Name):
            return
        name = expr.id
        if name in aliases:
            if aliases[name] and not module.lookup(name).is_assigned():
                return ".".join(aliases[name] + names[::-1])
        elif not names and declarations[name] == 1 and not writes[name]:
            return ".".join(parts + [name])

    routers = set()
    annotated = {}
    writes = Counter(
        node.id
        for stmt in tree.body
        if isinstance(stmt, (ast.Assign, ast.AnnAssign))
        for node in (stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target])
        if isinstance(node, ast.Name)
    )
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            target = stmt.targets[0] if isinstance(stmt, ast.Assign) else stmt.target
            if not isinstance(target, ast.Name) or writes[target.id] != 1:
                continue
            if isinstance(stmt.value, ast.Subscript):
                annotated[target.id] = stmt.value
            if isinstance(stmt.value, ast.Call) and reference(stmt.value.func) in (
                "fastapi.FastAPI",
                "fastapi.APIRouter",
            ):
                routers.add(target.id)
    for fn in tree.body:
        if not isinstance(fn, py_links.FUNCTION) or declarations[fn.name] != 1:
            continue
        owner = f"python:{path}.{fn.name}"

        def dependency(call, fallback=None, line=None):
            if not isinstance(call, ast.Call) or reference(call.func) != "fastapi.Depends":
                return
            args = [*call.args, *(kw.value for kw in call.keywords if kw.arg == "dependency")]
            if len(args) > 1 or any(k.arg is None for k in call.keywords):
                return
            provider = reference(args[0] if args else fallback)
            if provider:
                scope = (
                    provider.removeprefix(unit + ".")
                    if unit and provider.startswith(unit + ".")
                    else provider
                )
                keys = sorted({unit + "/@export:" + ref for ref in (provider, scope)})
                record(ports, "depends", owner, line or call.lineno, *keys)

        for decorator in fn.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            func = decorator.func
            if not (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id in routers
                and func.attr
                in {"get", "post", "put", "patch", "delete", "options", "head", "api_route", "websocket"}
            ):
                continue
            record(ports, "route", owner, decorator.lineno)
            for kw in decorator.keywords:
                if kw.arg == "dependencies" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    for item in kw.value.elts:
                        dependency(item)
        args = fn.args
        positional = args.posonlyargs + args.args
        defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults + args.kw_defaults
        for arg, default in zip(positional + args.kwonlyargs, defaults):
            annotation = arg.annotation
            if isinstance(annotation, ast.Name) and annotation.id in annotated:
                annotation = annotated[annotation.id]
            if (
                isinstance(annotation, ast.Subscript)
                and isinstance(annotation.slice, ast.Tuple)
                and reference(annotation.value) in ("typing.Annotated", "typing_extensions.Annotated")
            ):
                base, *markers = annotation.slice.elts
                for marker in markers:
                    dependency(marker, base, arg.lineno if annotation is not arg.annotation else None)
            dependency(default, annotation)


def python_links(db, facts, link):
    waiting = deque(owner for _, owner, _, _ in facts["route"])
    requests = defaultdict(list)
    for path, owner, line, keys in facts["depends"]:
        requests[owner].append((path, line, keys))
    seen = set()
    while waiting:
        owner = waiting.popleft()
        if owner in seen:
            continue
        seen.add(owner)
        for path, line, keys in requests[owner]:
            candidates = [
                row
                for key in keys
                for row in db.execute(
                    "SELECT path,node,line FROM bindings WHERE symbol=? AND role='definition'", (key,)
                )
            ]
            if len(candidates) == 1:
                provider, target, n = candidates[0]
                link(path, owner, line, "fastapi", "Depends", target, provider, n)
                waiting.append(target)


def nestjs(path, root, ports):
    """Match module-local providers using concrete class references and literal injection tokens."""
    from contextvoyage.languages import field, string, text

    imports = {}
    decorators = {}
    classes = []

    def local(name):
        return f"typescript:{path}.{name}"

    def arguments(node):
        args = field(node, "arguments")
        return [v for v in args.named_children if v.type != "comment"] if args else []

    def tags(nodes):
        for tag in nodes:
            if tag.type == "decorator" and tag.named_children:
                call = tag.named_children[0]
                name = text(field(call, "function"))
                if name in decorators:
                    yield decorators[name], arguments(call)

    def token(node):
        value = string(node)
        if value is not None:
            return "literal:" + value if re.fullmatch(r"[\w.:-]{1,160}", value) else None
        if node.type not in ("type_identifier", "identifier"):
            return None
        return imports.get(text(node))

    def pairs(obj):
        if obj.type != "object":
            return {}
        result = {}
        for item in obj.named_children:
            if item.type == "comment":
                continue
            if item.type != "pair":
                return {}
            key = text(field(item, "key"))
            if key in result:
                return {}
            result[key] = field(item, "value")
        return result

    for stmt in root.named_children:
        if stmt.type == "import_statement":
            src = string(field(stmt, "source")) or ""
            if text(stmt).startswith("import type "):
                continue
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), src))
            if dest.endswith(".js"):
                dest = dest[:-3]
            for clause in stmt.named_children:
                for group in clause.named_children:
                    if group.type != "named_imports":
                        continue
                    for item in group.named_children:
                        if item.type != "import_specifier" or text(item).startswith("type "):
                            continue
                        name = text(field(item, "name"))
                        alias = text(field(item, "alias")) or name
                        if src == "@nestjs/common":
                            decorators[alias] = name
                        elif src.startswith(("./", "../")):
                            imports[alias] = "typescript:" + dest.removesuffix(".ts") + ".ts." + name
        node = field(stmt, "declaration") if stmt.type == "export_statement" else stmt
        if node and node.type == "class_declaration":
            name = text(field(node, "name"))
            imports[name] = local(name)
            classes.append((local(name), node, stmt))
    for owner, node, stmt in classes:
        record(ports, "ts_class", owner, node.start_point.row + 1)
        markers = dict(tags(stmt.named_children))
        if stmt != node:
            markers.update(tags(node.named_children))
        args = markers.get("Module", [])
        if len(args) == 1:
            settings = pairs(args[0])
            for key in ("providers", "controllers", "imports", "exports"):
                values = settings.get(key)
                if not values or values.type != "array":
                    continue
                for item in values.named_children:
                    line = item.start_point.row + 1
                    ref = token(item)
                    if key == "providers":
                        spec = pairs(item)
                        if ref:
                            record(ports, "provider", owner, line, ref, ref, "class")
                        elif "provide" in spec and (ref := token(spec["provide"])):
                            impl = token(spec["useClass"]) if "useClass" in spec else None
                            record(ports, "provider", owner, line, ref, impl, "useClass")
                    elif ref:
                        record(ports, key, owner, line, ref)
        for method in field(node, "body").named_children:
            if method.type != "method_definition" or text(field(method, "name")) != "constructor":
                continue
            for param in field(method, "parameters").named_children:
                if param.type != "required_parameter":
                    continue
                attrs = dict(tags(param.named_children))
                annotation = field(param, "type")
                if "Inject" in attrs:
                    ref = token(attrs["Inject"][0]) if len(attrs["Inject"]) == 1 else None
                elif annotation and len(annotation.named_children) == 1:
                    ref = token(annotation.named_children[0])
                else:
                    continue
                if ref:
                    record(ports, "ts_param", owner, param.start_point.row + 1, ref)


def nest_links(facts, link):
    classes, owners, providers, imports = (defaultdict(list) for _ in range(4))
    for path, node, line, _ in facts["ts_class"]:
        classes[node].append((path, line))
    for _, module, _, (node,) in facts["controllers"]:
        owners[node].append(module)
    for path, module, line, (token, impl, kind) in facts["provider"]:
        providers[module, token].append((impl, kind, path, line))
        if impl:
            owners[impl].append(module)
    for _, module, _, (peer,) in facts["imports"]:
        imports[module].append(peer)
    exports = {(module, token) for _, module, _, (token,) in facts["exports"]}
    for path, node, line, (token,) in facts["ts_param"]:
        if len(owners[node]) != 1 or len(classes[node]) != 1:
            continue
        module = owners[node][0]
        choices = providers[module, token] or [
            item for peer in imports[module] if (peer, token) in exports for item in providers[peer, token]
        ]
        if len(choices) == 1:
            target, kind, source, n = choices[0]
            if target and len(classes[target]) == 1:
                link(path, node, line, "nestjs", kind, target, *classes[target][0], source, n)


def resolve(db):
    db.execute("DELETE FROM edges WHERE rel IN ('injects','cs_calls','queues_event')")
    db.execute("DELETE FROM bindings WHERE role='di_outbox'")
    db.execute("DELETE FROM bindings WHERE role GLOB 'di_*' AND (role GLOB 'di_proof_*' OR role='di_origin')")
    units = defaultdict(lambda: defaultdict(list))
    for path, role, node, line, symbol in db.execute(
        "SELECT path,role,node,line,symbol FROM bindings WHERE role GLOB 'di_*'"
    ):
        prefix = path.partition("/")[0] if "/" in path else ""
        units[prefix][role[3:]].append((path, node, line, json.loads(symbol)))

    seen = set()

    def link(path, owner, line, framework, kind, target, provider, n, registration=None, at=None):
        if owner == target or (path.partition("/")[0] if "/" in path else "") != (
            provider.partition("/")[0] if "/" in provider else ""
        ):
            return
        key = json.dumps([owner, target])
        if (path, key, line) in seen:
            return
        seen.add((path, key, line))
        db.execute("INSERT INTO edges VALUES(?,?,'injects',?,?)", (path, owner, target, line))
        proof = dict(framework=framework, kind=kind, provider=dict(path=provider, line=n))
        if registration:
            proof["registration"] = dict(path=registration, line=at)
            # Changing a module or registration affects the consuming class.
            db.execute("INSERT INTO bindings VALUES(?,'','di_origin',?,?)", (registration, owner, at))
        db.execute(
            "INSERT INTO bindings VALUES(?,?,?,?,?)",
            (path, key, "di_proof_" + framework, json.dumps(proof), line),
        )

    from contextvoyage.dotnet import dotnet_links

    for facts in units.values():
        python_links(db, facts, link)
        nest_links(facts, link)
        dotnet_links(db, facts, link)


def proof(db, path, line, owner, target):
    row = db.execute(
        "SELECT node FROM bindings WHERE path=? AND symbol=? AND line=? AND role GLOB 'di_proof_*'",
        (path, json.dumps([owner, target]), line),
    ).fetchone()
    if not row:
        return
    info = json.loads(row[0])
    for key in ("provider", "registration"):
        if key in info:
            file = db.execute("SELECT digest FROM files WHERE path=?", (info[key]["path"],)).fetchone()
            if not file:
                return
            info[key]["digest"] = file[0]
    return info
