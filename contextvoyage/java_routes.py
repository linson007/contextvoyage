"""Resolve JAX-RS string constants inside one indexed Java package directory.

Read declarations during indexing only. Never persist a table of arbitrary
string literals or use files outside the indexed inputs to supply a definition.
"""

import json
from collections import defaultdict
from hashlib import sha256

from contextvoyage import git_sources
from contextvoyage.languages import (
    annotations,
    field,
    parser,
    resource_route,
    rest_annotations,
    rest_imports,
    string,
    text,
)


def sources(db, root, files, git_mode, overlay):
    if not git_mode:
        from contextvoyage.change_review import working_file

        for path in files:
            if any(p in ("", ".", "..") for p in path.split("/")):
                raise ValueError("Invalid Java package path")
            data = overlay[path] if overlay is not None and path in overlay else working_file(root, path)
            if data is None:
                raise ValueError("Java package changed during indexing. Retry the refresh.")
            yield path, data
        return
    batches = defaultdict(list)
    for path in files:
        prefix, obj = db.execute(
            "SELECT prefix,object FROM git_inventory WHERE key=?", (git_sources.path_key(path.encode()),)
        ).fetchone()
        batches[prefix].append((path, obj[6:]))
    for prefix, entries in batches.items():
        yield from git_sources.blobs(root / prefix, entries)


def declarations(tree):
    package = ""
    excluded = set()
    for node in tree.named_children:
        if node.type == "package_declaration":
            package = text(node.named_children[-1])
        elif node.type == "import_declaration":
            name = text(node).rstrip(";").rpartition(".")[2]
            if name != "*" or any(c.type == "static" for c in node.children):
                excluded.add(name)
    for node in tree.named_children:
        if node.type in ("class_declaration", "interface_declaration"):
            yield (package, text(field(node, "name"))), node, excluded


def parts(node):
    """Include unknown fields to prevent lookup through a shadowing declaration."""
    bases, fields = [], {}
    for clause in node.named_children:
        if clause.type in ("superclass", "extends_interfaces", "super_interfaces"):
            for item in clause.named_children:
                if item.type == "type_list":
                    bases.extend(text(c) for c in item.named_children)
                else:
                    bases.append(text(item))
    for declaration in field(node, "body").named_children:
        if declaration.type not in ("field_declaration", "constant_declaration"):
            continue
        modifiers = {
            item.type for c in declaration.named_children if c.type == "modifiers" for item in c.children
        }
        constant = (
            (declaration.type == "constant_declaration" or {"static", "final"} <= modifiers)
            and text(field(declaration, "type")) in ("String", "java.lang.String")
            and "private" not in modifiers
        )
        for var in declaration.named_children:
            if var.type == "variable_declarator":
                key = text(field(var, "name"))
                fields[key] = field(var, "value") if constant and key not in fields else None
    return bases, fields


class Package:
    def __init__(self):
        self.types = {}
        self.handlers = []
        self.files = {}
        self.origins = set()

    def add(self, path, source, pending):
        data = source.decode().replace("\r\n", "\n").replace("\r", "\n").encode()
        tree = parser("java").parse(data).root_node
        for owner, node, excluded in declarations(tree):
            self.files[owner] = path
            self.types[owner] = (*parts(node), excluded) if owner not in self.types else None
            if pending and node.type == "class_declaration":
                self.handlers.append((owner, node, path, rest_imports(tree)))

    def evaluate(self, owner, expr, depth=0):
        if depth > 20 or expr is None or not self.types.get(owner):
            return None
        if expr.type == "binary_expression" and text(field(expr, "operator")) == "+":
            left = self.evaluate(owner, field(expr, "left"), depth + 1)
            if left is None:
                return None
            right = self.evaluate(owner, field(expr, "right"), depth + 1)
            if right is not None and len(left) + len(right) <= 512:
                return left + right
        elif expr.type == "string_literal":
            value = string(expr)
            return value if value is not None and len(value) <= 512 else None
        elif expr.type == "identifier":
            return self.lookup(owner, text(expr), depth + 1)
        elif expr.type == "field_access" and field(expr, "object").type == "identifier":
            ref = text(field(expr, "object"))
            _, fields, excluded = self.types[owner]
            if ref not in excluded and ref not in fields and "*" not in excluded:
                return self.lookup((owner[0], ref), text(field(expr, "field")), depth + 1)

    def lookup(self, owner, name, depth):
        # A single visible inheritance chain is sufficient. Never choose the
        # first of several interfaces or search other source sets by basename.
        if depth > 20 or not self.types.get(owner):
            return None
        bases, fields, excluded = self.types[owner]
        if name in fields:
            if fields[name] is not None:
                self.origins.add((self.files[owner], fields[name].start_point.row + 1))
            return self.evaluate(owner, fields[name], depth + 1)
        if len(bases) == 1 and bases[0] not in excluded and name not in excluded and "*" not in excluded:
            return self.lookup((owner[0], bases[0]), name, depth + 1)

    def routes(self):
        for owner, node, path, imports in self.handlers:
            if not self.types[owner]:
                continue

            def items(decl, owner=owner, imports=imports):
                return list(
                    rest_annotations(annotations(decl, lambda expr: self.evaluate(owner, expr)), imports)
                )

            self.origins.clear()
            prefixes = [value for name, value, _ in items(node) if name == "Path"]
            prefix_origins = self.origins.copy()
            if len(prefixes) != 1 or prefixes[0] is None:
                continue
            for method in field(node, "body").named_children:
                if method.type != "method_declaration":
                    continue
                scope = "java:" + path + "." + owner[1] + "." + text(field(method, "name"))
                self.origins = prefix_origins.copy()
                values = items(method)
                if sum(name == "Path" for name, _, _ in values) > 1:
                    continue
                for src, _, target, line in resource_route(scope, prefixes[0], values):
                    if target.startswith("route:"):
                        yield (path, src, line), (target, sorted(self.origins))


def refresh(db, root, git_mode=False, stage=None, overlay=None):
    from contextvoyage.engine import store_edge

    touched = None if stage is None else {p.rpartition("/")[0] for p in stage.touched if p.endswith(".java")}
    if overlay is not None:
        touched = {p.rpartition("/")[0] for p in overlay}
    if touched is not None and not touched:
        return
    pending = defaultdict(dict)
    for path, scope, line, original in db.execute(
        "SELECT path,node,line,symbol FROM bindings WHERE role='jaxrs_pending'"
    ):
        directory = path.rpartition("/")[0]
        if touched is None or directory in touched:
            pending[directory][path, scope, line] = original
    if not pending:
        return
    groups = defaultdict(dict)
    for path, digest in db.execute(
        "SELECT path,digest FROM files WHERE path GLOB '*.java' AND error IS NULL"
    ):
        directory = path.rpartition("/")[0]
        if directory in pending:
            groups[directory][path] = digest
    for directory, sites in pending.items():
        package = Package()
        files = groups[directory]
        handlers = {p for p, _, _ in sites}
        for path, data in sources(db, root, files, git_mode, overlay):
            if sha256(data).hexdigest() != files[path]:
                raise ValueError("Java package changed during indexing. Retry the refresh.")
            package.add(path, data, path in handlers)
        targets = dict(package.routes())
        for site, original in sites.items():
            path, scope, line = site
            target, origins = targets.get(site, (original, []))
            db.execute(
                "DELETE FROM bindings WHERE path=? AND node=? AND line=? AND role='jaxrs_origin'", site
            )
            db.executemany(
                "INSERT INTO bindings VALUES(?,?,'jaxrs_origin',?,?)",
                ((path, json.dumps(origin), scope, line) for origin in origins),
            )
            old = db.execute(
                "SELECT dst FROM edges WHERE path=? AND src=? AND line=? AND rel='handles'", site
            ).fetchall()
            if len(old) != 1 or old[0][0] == target:
                continue
            previous = old[0][0]
            db.execute("DELETE FROM edges WHERE path=? AND src=? AND line=? AND rel='handles'", site)
            db.execute("DELETE FROM bindings WHERE path=? AND node=? AND line=? AND role='http_route'", site)
            if not db.execute(
                "SELECT 1 FROM edges WHERE path=? AND dst=? LIMIT 1", (path, previous)
            ).fetchone():
                db.execute("DELETE FROM words WHERE path=? AND node=?", (path, previous))
                db.execute("DELETE FROM concepts WHERE path=? AND node=?", (path, previous))
            store_edge(db, path, scope, "handles", target, line)
            if target.startswith("route:"):
                db.execute("INSERT INTO bindings VALUES(?,?,'http_route',?,?)", (path, target, scope, line))
        if stage is not None:
            stage.dirty.update(("http", "spring"))
