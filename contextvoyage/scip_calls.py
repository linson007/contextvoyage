"""Join global SCIP occurrences to named declarations and direct call syntax."""

from pathlib import Path

from contextvoyage import context, languages

GRAMMARS = {".java": "java", ".ts": "typescript", ".tsx": "tsx", ".go": "go"}
DECLARATIONS = {
    "method_declaration",
    "constructor_declaration",
    "function_declaration",
    "method_definition",
    "generator_function_declaration",
}
BOUNDARIES = {
    "class_body",
    "lambda_expression",
    "interface_body",
    "enum_body",
    "func_literal",
    "function_expression",
    "arrow_function",
    "generator_function",
}


def callee_name(node):
    if node.type == "method_invocation":
        return languages.field(node, "name")
    if node.type != "call_expression":
        return None
    target = languages.field(node, "function")
    if target is None:
        return None
    if target.type == "member_expression":
        target = languages.field(target, "property")
    elif target.type == "selector_expression":
        target = languages.field(target, "field")
    if target and target.type in ("identifier", "property_identifier", "field_identifier"):
        return target


def sites(db, prefix, commit, path):
    """Yield (definition, name node, None) or (caller, invocation node, target)."""
    grammar = GRAMMARS.get(Path(path).suffix)
    if not grammar or not context.active(db):
        return
    try:
        parser = languages.parser(grammar)
    except ImportError:
        return
    source = "\n".join(
        body
        for (body,) in db.execute(
            """SELECT body FROM chunks JOIN code_search ON code_search.rowid=id
            WHERE path=? ORDER BY start""",
            (path,),
        )
    )
    if not source:
        return
    root = parser.parse(source.encode()).root_node
    if root.has_error:
        return
    positions = {}
    for line, col, symbol, role in db.execute(
        """SELECT line,col,symbol,role FROM occurrences WHERE path=? AND prefix=? AND head=?
           AND role IN ('definition','reference')""",
        (path, prefix, commit),
    ):
        positions.setdefault((line - 1, col, role), set()).add(symbol)
    lines = source.split("\n")

    def lookup(name, role):
        if name:
            row, col = name.start_point
            # SCIP producers may use different character encodings.
            if lines[row][:col].isascii():
                matches = positions.get((row, col, role), set())
                if len(matches) == 1:
                    return next(iter(matches))

    stack = [(root, None)]
    while stack:
        node, caller = stack.pop()
        declaration = None
        if node.type in DECLARATIONS:
            declaration = node
        elif node.type in BOUNDARIES:
            caller = None
            if (
                node.type in ("arrow_function", "function_expression")
                and node.parent.type == "variable_declarator"
            ):
                declaration = node.parent
        if declaration:
            name = languages.field(declaration, "name")
            caller = lookup(name, "definition")
            if caller:
                yield caller, name, None
        elif caller:
            target = lookup(callee_name(node), "reference")
            # Go conversions T(x) have call syntax but reference a type descriptor.
            if target and not (grammar == "go" and target.endswith("#")):
                yield caller, node, target
        stack.extend((child, caller) for child in node.named_children)
