"""Line- and byte-preserving retries for syntax outside the pinned grammars."""

import re

# Only the parameter list is hidden, never the receiver, parameters or body.
METHOD = re.compile(
    rb"\bfunc[ \t]+\([^\n()]+\)[ \t]+\w+(?P<params>\[\w+[ \t]+(?:\[\])?\w+(?:\.\w+)?"
    rb"(?:[ \t]*\|[ \t]*(?:\[\])?\w+(?:\.\w+)?)*\])(?=[ \t]*\()"
)
IMPORT_TYPE = re.compile(rb"""<\s*typeof\s+(import\(\s*(?:'[^'\\\r\n]+'|"[^"\\\r\n]+")\s*\))(?=\s*>)""")
VARARGS = re.compile(
    rb"(?P<marker>@[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)[ \t]*\.\.\.[ \t]*[A-Za-z_$][\w$]*$"
)
ALLOCATE = re.compile(rb"\bnew(?=[ \t]*\()")
DECIMAL = re.compile(rb"\?\.(\d+)(?=[: \t])")


def errors(root):
    pending = [root]
    while pending:
        node = pending.pop()
        if node.is_error or node.is_missing:
            yield node
        else:
            pending.extend(c for c in node.children if c.has_error or c.is_missing)


def retry(parser, tree, language, path, source):
    """Require a clean second parse. Node.text still reads the original bytes."""
    data = bytearray(source)
    allocations = []
    range_vars = []
    if language == "java":
        # The parser treats literal NUL as EOF. Validate the token type after retry.
        if b"\0" in source:
            data[:] = source.replace(b"\0", b"x")
        # The grammar mistakes the ellipsis after a type-use annotation
        # for part of a qualified annotation name. Keep the spread itself.
        for node in errors(tree.root_node):
            # Java translates Unicode escapes before lexing. A generated
            # escaped quote can spell its backslash with a Unicode escape.
            literal = rb"'\u005c''"
            if node.is_error and node.text.startswith(literal):
                data[node.start_byte : node.start_byte + len(literal)] = rb"'\''" + b" " * (len(literal) - 4)
                continue
            if not node.parent or node.parent.type != "formal_parameters" or not node.is_error:
                continue
            match = VARARGS.search(node.text)
            if not match or node.next_sibling is None or node.next_sibling.type != ")":
                continue
            start, end = match.span("marker")
            data[node.start_byte + start : node.start_byte + end] = b" " * (end - start)
    elif language == "csharp":
        # The grammar sometimes reads a query beginning with from _ in
        # as a lambda. Require the recovered token to be a LINQ range variable.
        for node in errors(tree.root_node):
            start = node.start_byte
            if (
                node.is_error
                and node.parent
                and node.parent.type == "lambda_expression"
                and start >= 5
                and data[start - 5 : start + 5] == b"from _ in "
            ):
                data[start] = ord("q")
                range_vars.append(start)
    elif language == "kotlin":
        # A parenthesized suspend function type can be parsed as nullable
        # with a missing '?'. Leave the function type and all expressions intact.
        for node in errors(tree.root_node):
            parent = node.parent
            if not (node.is_missing and node.type == "?" and parent and parent.type == "nullable_type"):
                continue
            children = parent.named_children
            if len(children) != 2:
                continue
            modifier, wrapped = children
            if (
                modifier.type == "type_modifiers"
                and modifier.text == b"suspend"
                and wrapped.type == "parenthesized_type"
                and wrapped.named_child_count == 1
                and wrapped.named_children[0].type == "function_type"
                and not wrapped.has_error
            ):
                data[modifier.start_byte : modifier.end_byte] = b"       "
    elif language == "go":
        for match in ALLOCATE.finditer(source):
            start = match.start()
            token = tree.root_node.descendant_for_byte_range(start, start + 3)
            if token.type not in ("identifier", "new"):
                continue
            # Leave allocations of slice, array and struct types to the built-in grammar.
            if re.match(
                rb"new[ \t]*\(\s*(?:\[|struct\b|map\b|interface\b|chan\b)", source[start : start + 80]
            ):
                continue
            data[start] = ord("N")
            allocations.append(start)
        for match in METHOD.finditer(source):
            start, end = match.span("params")
            params = match["params"]
            if not parser.parse(b"package p\nfunc f" + params + b"() {}\n").root_node.has_error:
                data[start:end] = b" " * len(params)
    elif language in ("typescript", "tsx"):
        if path.endswith((".ts", ".tsx")):
            # Limit the retry to a type-only wildcard re-export with
            # a module string. No runtime import or binding is synthesized.
            for node in errors(tree.root_node):
                parent = node.parent
                if (
                    node.is_error
                    and node.text == b"type"
                    and parent
                    and parent.type == "export_statement"
                    and node.prev_sibling
                    and node.prev_sibling.type == "export"
                    and node.next_sibling
                    and node.next_sibling.type in ("*", "namespace_export")
                    and parent.child_by_field_name("source")
                ):
                    data[node.start_byte : node.end_byte] = b"    "
            # Some grammar versions reject @((...arrow...)()). Validate
            # the expression separately before reparsing as decorator arguments.
            for node in errors(tree.root_node):
                if not (node.parent and node.parent.type == "decorator" and node.text == b"(("):
                    continue
                start = node.start_byte
                end = source.find(b")())", start)
                if end < 0:
                    continue
                expression = parser.parse(b"const d = " + source[start : end + 4]).root_node
                if expression.has_error or expression.named_child_count != 1:
                    continue
                value = expression.named_children[0].named_children[0].child_by_field_name("value")
                if not value or value.type != "parenthesized_expression":
                    continue
                call = value.named_children[0]
                if (
                    call.type != "call_expression"
                    or call.named_children[0].type != "parenthesized_expression"
                ):
                    continue
                if call.named_children[0].named_children[0].type != "arrow_function":
                    continue
                data[start] = ord("_")
                data[end + 1 : end + 4] = b"   "
            for match in IMPORT_TYPE.finditer(source):
                start, end = match.span(1)
                if b"\n" not in source[start:end]:
                    data[start:end] = b"T" * (end - start)
        if language == "tsx":
            for node in errors(tree.root_node):
                if not node.parent or node.parent.type not in ("jsx_element", "string"):
                    continue
                if node.parent.type == "string" and node.parent.parent.type != "jsx_attribute":
                    continue
                if node.text.startswith(b"&") and not re.search(rb"[<>{}]", node.text):
                    data[node.start_byte : node.end_byte] = node.text.replace(b"&", b"x")
        if path.endswith((".js", ".mjs", ".cjs", ".jsx")):
            for match in DECIMAL.finditer(source):
                data[match.start() + 1] = ord("0")
                if len(match[1]) > 1:
                    data[match.start() + 2] = ord(".")
            for match in re.finditer(rb"\b(?:let|const|var)\s+(as)(?=\s*=)", source):
                data[match.start(1)] = ord("A")
    if data == source:
        return tree

    # The Python binding retains the source buffer for Node.text. Restore it
    # before extracting any names, literal values, snippets or locations.
    candidate = parser.parse(data)
    data[:] = source
    if candidate.root_node.has_error:
        return tree
    if language == "java" and b"\0" in source:
        # Check once per fragment, even when a string contains thousands of NULs.
        start = source.find(b"\0")
        while start >= 0:
            token = candidate.root_node.descendant_for_byte_range(start, start + 1)
            if token.type != "string_fragment" or token.end_byte <= start:
                return tree
            start = source.find(b"\0", token.end_byte)
    for start in range_vars:
        token = candidate.root_node.descendant_for_byte_range(start, start + 1)
        if token.type != "identifier" or not token.parent or token.parent.type != "from_clause":
            return tree
    for start in allocations:
        token = candidate.root_node.descendant_for_byte_range(start, start + 3)
        call = token.parent
        if call and call.type == "call_expression":
            args = call.child_by_field_name("arguments")
            if len([c for c in args.named_children if c.type != "comment"]) != 1:
                return tree
    return candidate
