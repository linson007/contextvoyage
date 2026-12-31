"""Syntax-only Rust symbols and conservative calls. Never load Cargo or expand macros."""

import json
import re
from pathlib import PurePosixPath

from contextvoyage.languages import check_syntax, field, parser, text

IDENT = r"[A-Za-z_]\w*"
DIRECT = re.compile(rf"{IDENT}(?:::{IDENT})*")
FORMAT_MACROS = {"println", "print", "eprintln", "eprint", "format", "assert", "assert_eq", "assert_ne"}


def macro_arguments(node):
    """Only direct call-shaped arguments, never text inside a literal or an arbitrary macro."""
    if text(field(node, "macro")) not in FORMAT_MACROS:
        return
    tokens = next((c for c in node.named_children if c.type == "token_tree"), None)
    if not tokens:
        return
    arg = []
    for token in tokens.children[1:]:
        if token.type in (",", ")", "]", "}"):
            if (
                len(arg) >= 2
                and arg[-1].type == "token_tree"
                and arg[-1].child_count
                and arg[-1].children[0].type == "("
            ):
                yield "".join(text(c) for c in arg[:-1]), arg[0].start_point.row + 1
            arg.clear()
        else:
            arg.append(token)


def calls(fn):
    """Skip shadowed names and nested definitions, including parameter callables."""
    shadowed = set()
    sites = []
    nodes = list(fn.named_children)
    while nodes:
        node = nodes.pop()
        if node.type in ("let_declaration", "parameter", "for_expression"):
            shadowed.update(re.findall(IDENT, text(field(node, "pattern"))))
        if node.type in ("use_declaration", "function_item", "mod_item", "closure_expression"):
            # A nested import or closure can bind a different callable with the same name.
            if node.type == "use_declaration":
                shadowed.update(re.findall(IDENT, text(node)))
            else:
                shadowed.add(text(field(node, "name")))
            continue
        if node.type == "call_expression":
            name = field(node, "function")
            if name.type == "generic_function":
                name = field(name, "function")
            sites.append((text(name), node.start_point.row + 1))
        if node.type == "macro_invocation":
            sites.extend(macro_arguments(node))
            continue
        nodes.extend(reversed(node.named_children))
    for name, line in sites:
        if DIRECT.fullmatch(name) and name.partition("::")[0] not in shadowed:
            yield name, line


def imports(arg):
    """Named imports, including a flat list. Skip globs and nested use trees."""
    if group := re.fullmatch(rf"((?:self::)?{IDENT})::\{{([^{{}}]*)\}}", arg):
        for name in group[2].split(","):
            if name.strip():
                yield from imports(group[1] + "::" + name.strip())
    elif match := re.fullmatch(rf"((?:self::)?{IDENT}::{IDENT})(?:\s+as\s+({IDENT}))?", arg):
        yield match[2] or match[1].split("::")[-1], match[1]


def parse(path, source, regions, ports):
    tree = parser("rust").parse(source.encode())
    check_syntax(path, tree)
    file = PurePosixPath(path)
    children = file.parent if file.name in ("lib.rs", "main.rs", "mod.rs") else file.with_suffix("")

    root = file.name in ("lib.rs", "main.rs")

    def visit(body, scope, directory, owner=None, parent=None, *, declarations_only=False):
        modules, aliases = parent or (set(), {})
        for item in body.named_children:
            if item.type == "mod_item" and not field(item, "body"):
                prev = item.prev_named_sibling
                if not prev or prev.type != "attribute_item":
                    module = text(field(item, "name"))
                    modules.add(module)
                    if ports is not None and not scope and root:
                        for child in (directory / (module + ".rs"), directory / module / "mod.rs"):
                            ports.append((module, "rust_module", str(child), item.start_point.row + 1))
            elif item.type == "use_declaration":
                arg = text(field(item, "argument"))
                for key, target in imports(arg):
                    aliases[key] = target if key not in aliases else None
        for item in body.named_children:
            line, end = item.start_point.row + 1, item.end_point.row + 1
            name = text(field(item, "name"))
            block = field(item, "body")
            if item.type == "mod_item" and block:
                visit(block, scope + name + ".", directory / name)
            elif item.type in ("impl_item", "trait_item") and block:
                type_node = field(item, "type")
                borrowed = False
                while type_node and type_node.type == "reference_type":
                    type_node = field(type_node, "type")
                    borrowed = True
                if type_node and type_node.type == "generic_type":
                    type_node = field(type_node, "type")
                typ = name or text(type_node)
                if re.fullmatch(IDENT, typ):
                    if regions is not None:
                        regions.append((line, end, "class", typ))
                    # A trait implementation on &T or &mut T is searchable, but
                    # must never supply call edges for an implementation on T.
                    visit(block, scope, directory, typ, (modules, aliases), declarations_only=borrowed)
            elif item.type == "function_item" and name:
                if regions is not None:
                    regions.append((line, end, "method" if owner else "function", name))
                if ports is None or declarations_only:
                    continue
                node = f"rust:{path}.{scope}" + (owner + "." if owner else "") + name
                ports.append((name, "rust_definition", node, line))
                for target, at in calls(item):
                    target = aliases.get(target, target)
                    if not target:
                        continue
                    target = target.removeprefix("self::")
                    if owner and target.startswith("Self::"):
                        target = owner + target[4:]
                    module, sep, member = target.partition("::")
                    if sep and module == "crate" and "::" not in member:
                        if not root:
                            ports.append((member, "rust_crate_site", node, at))
                            continue
                        candidates = [f"rust:{path}.{member}"]
                    elif sep and module in modules and "::" not in member:
                        base = directory / module
                        candidates = [f"rust:{base}.rs.{member}", f"rust:{base}/mod.rs.{member}"]
                    else:
                        candidates = [f"rust:{path}.{scope}" + target.replace("::", ".")]
                    ports.append((json.dumps(candidates), "rust_call_site", node, at))

    visit(tree.root_node, "", children)
    return []


def resolve(db):
    """Rebuild from complete declarations, so deleted or ambiguous targets disappear."""
    db.execute("DELETE FROM edges WHERE rel='rust_calls'")
    if db.execute("SELECT 1 FROM bindings WHERE role='rust_crate_site' LIMIT 1").fetchone():
        db.execute("""
            INSERT INTO edges(path,src,rel,dst,line)
            WITH root AS (
                SELECT node,min(path) AS path FROM bindings WHERE role='rust_module'
                GROUP BY node HAVING count(*)=1
            )
            SELECT c.path,c.node,'rust_calls',min(d.node),c.line
            FROM bindings c JOIN root ON root.node=c.path
            JOIN bindings d ON d.node='rust:'||root.path||'.'||c.symbol AND d.role='rust_definition'
            WHERE c.role='rust_crate_site' GROUP BY c.rowid HAVING count(*)=1""")
    if not db.execute("SELECT 1 FROM bindings WHERE role='rust_call_site' LIMIT 1").fetchone():
        return
    db.execute("""
        INSERT INTO edges(path,src,rel,dst,line)
        SELECT c.path,c.node,'rust_calls',min(d.node),c.line
        FROM bindings c JOIN json_each(c.symbol) candidate
        JOIN bindings d ON d.node=candidate.value AND d.role='rust_definition'
        WHERE c.role='rust_call_site'
        GROUP BY c.rowid HAVING count(*)=1""")
