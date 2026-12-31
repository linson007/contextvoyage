"""Source-local model declarations. A mapping alone never establishes a query."""

import ast
import re

from contextvoyage.sql_columns import IDENT, NAME, analyze, column, tokenize


def table_name(name, schema=""):
    if not name or not NAME.fullmatch(name) or schema is None:
        return None
    if schema and (not re.fullmatch(IDENT, schema) or "." in name):
        return None
    return (schema + "." + name if schema else name).lower()


def mapping(path, model, table, prop, name, line, *, explicit=True, kind=None, flags=(), reference=None):
    if name and re.fullmatch(IDENT, name) and re.fullmatch(IDENT, prop):
        owner = f"orm:{path}#{model}.{prop}"
        target = column(table, name.lower())
        yield owner, "maps_column" if explicit else "inferred_column", target, line
        # Preserve the declared model type separately. A Java Long or a
        # Prisma Decimal is not sufficient to recover the deployed SQL type.
        if kind and NAME.fullmatch(kind):
            yield owner + " " + kind, "model_type", target, line
        for flag in flags:
            yield owner, flag, target, line
        if reference and "." in reference and NAME.fullmatch(reference):
            yield owner, "foreign_key", target, line
            yield target, "references_column", "column:" + reference.lower(), line


def python_name(expr):
    return getattr(expr, "attr", getattr(expr, "id", ""))


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def assignments(cls):
    for member in cls.body:
        if isinstance(member, ast.Assign) and len(member.targets) == 1:
            target = member.targets[0]
        elif isinstance(member, ast.AnnAssign):
            target = member.target
        else:
            continue
        if isinstance(target, ast.Name):
            yield target.id, member.value


def python_models(path, tree):
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        fields = dict(assignments(cls))
        meta = next(
            (dict(assignments(c)) for c in cls.body if isinstance(c, ast.ClassDef) and c.name == "Meta"), {}
        )
        django = "db_table" in meta
        node = meta.get("db_table") if django else fields.get("__tablename__")
        if not node:
            continue
        schema = ""
        options = fields.get("__table_args__")
        if isinstance(options, ast.Tuple) and options.elts:
            options = options.elts[-1]
        if isinstance(options, ast.Dict):
            schema = next(
                (literal(v) for k, v in zip(options.keys, options.values) if literal(k) == "schema"), ""
            )
        table = table_name(literal(node), schema)
        if not table:
            continue
        yield "orm:" + path + "#" + cls.name, "maps_table", "table:" + table, node.lineno
        for prop, call in fields.items():
            if not isinstance(call, ast.Call):
                continue
            fn = python_name(call.func)
            args = {k.arg: k.value for k in call.keywords}
            name = prop
            explicit = False
            flags = []
            reference = None
            kind = None
            for key, expected, role in (
                ("primary_key", True, "primary_key"),
                ("unique", True, "unique_key"),
                ("null" if django else "nullable", False, "not_null"),
                ("db_index" if django else "index", True, "indexes_column"),
            ):
                option = args.get(key)
                if isinstance(option, ast.Constant) and option.value is expected:
                    flags.append(role)
            if django:
                if fn in ("OneToOneField", "ForeignKey"):
                    name += "_id"
                elif not fn.endswith("Field") or fn == "ManyToManyField":
                    continue
                if "db_column" in args:
                    name, explicit = literal(args["db_column"]), True
                kind = fn
            elif fn in ("Column", "mapped_column"):
                if "name" in args:
                    name, explicit = literal(args["name"]), True
                elif call.args and isinstance(call.args[0], ast.Constant):
                    name, explicit = literal(call.args[0]), True
                elif call.args and isinstance(call.args[0], (ast.JoinedStr, ast.BinOp, ast.Starred)):
                    continue
                for arg in call.args:
                    if isinstance(arg, ast.Call) and python_name(arg.func) == "ForeignKey" and arg.args:
                        reference = literal(arg.args[0])
                    elif not kind:
                        typename = python_name(arg.func if isinstance(arg, ast.Call) else arg)
                        if (
                            typename
                            and typename[0].isupper()
                            and typename not in ("CheckConstraint", "Identity", "Computed", "Sequence")
                        ):
                            kind = typename
            else:
                continue
            if None not in args:
                yield from mapping(
                    path,
                    cls.name,
                    table,
                    prop,
                    name,
                    call.lineno,
                    explicit=explicit,
                    kind=kind,
                    flags=flags,
                    reference=reference,
                )


def prisma(path, source):
    # Only model blocks and scalar fields. Datasource URLs, defaults, relation
    # objects and generator settings do not become graph records.
    scalar = {"String", "Int", "BigInt", "Float", "Decimal", "Boolean", "DateTime", "Json", "Bytes"}

    # Keep literal mapping arguments while masking comments and braces in
    # quoted defaults. Preserve newlines so the model and fields stay citable.
    def clean(match):
        value = match[0]
        if value.startswith('"'):
            return value.replace("{", " ").replace("}", " ")
        return "\n" * value.count("\n")

    def name(key, text, default):
        match = re.search(key + r'\s*\(\s*"([^"]*)"\s*\)', text)
        return match[1] if match else default

    def names(text):
        return [v.strip() for v in text.split(",")]

    source = re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)', clean, source)
    models = {}
    relations = []
    previous, line_no = 0, 1
    for block in re.finditer(r"(?m)^[ \t]*model\s+(\w+)\s*\{([^{}]*)\}", source):
        model = block[1]
        body = block[2]
        line_no += source.count("\n", previous, block.start(2))
        previous = block.start(2)
        table = table_name(name("@@map", body, model), name("@@schema", body, ""))
        if not table or re.search(r"(?m)^\s*@@ignore\b", body):
            continue
        yield "orm:" + path + "#" + model, "maps_table", "table:" + table, line_no
        if model in models:
            models[model] = {}
            continue
        fields = models[model] = {}
        for line, raw in enumerate(body.split("\n"), line_no):
            masked = re.sub(r'"(?:\\.|[^"\\])*"', '""', raw)
            if re.search(r"@ignore\b", masked):
                continue
            field = re.match(r"\s*(\w+)\s+(\w+)\b", raw)
            if field and field[2] in scalar:
                prop = field[1]
                target = name("@map", raw, prop)
                if not re.fullmatch(IDENT, target):
                    continue
                fields[prop] = column(table, target.lower())
                flags = [
                    role
                    for tag, role in (("id", "primary_key"), ("unique", "unique_key"))
                    if re.search(r"@" + tag + r"\b", masked)
                ]
                yield from mapping(
                    path,
                    model,
                    table,
                    prop,
                    target,
                    line,
                    explicit="@map" in masked,
                    kind=field[2],
                    flags=flags,
                )
            elif field and "@relation" in masked:
                local = re.search(r"\bfields\s*:\s*\[([^\]]+)\]", masked)
                remote = re.search(r"\breferences\s*:\s*\[([^\]]+)\]", masked)
                if local and remote:
                    relations.append((model, names(local[1]), field[2], names(remote[1]), line))
            elif key := re.match(r"\s*@@(id|unique|index)\s*\(\s*\[([^\]]+)\]", masked):
                role = {"id": "primary_key", "unique": "unique_key", "index": "indexes_column"}[key[1]]
                for prop in names(key[2]):
                    if prop in fields:
                        yield f"orm:{path}#{model}.{prop}", role, fields[prop], line
    for model, props, other, keys, line in relations:
        local = models[model]
        remote = models.get(other, {})
        if len(props) == len(keys) and all(p in local for p in props) and all(k in remote for k in keys):
            for prop, key in zip(props, keys):
                yield f"orm:{path}#{model}.{prop}", "foreign_key", local[prop], line
                yield local[prop], "references_column", remote[key], line


def java_annotations(item):
    from contextvoyage.languages import field, text

    for group in item.named_children:
        if group.type != "modifiers":
            continue
        for annotation in group.named_children:
            if annotation.type in ("annotation", "marker_annotation"):
                yield text(field(annotation, "name")).split(".")[-1], annotation


def java_args(annotation):
    from contextvoyage.languages import field, text

    args = field(annotation, "arguments")
    result = {}
    for arg in args.named_children if args else ():
        if arg.type == "element_value_pair":
            result[text(field(arg, "key"))] = field(arg, "value")
        elif "comment" not in arg.type:
            result["value"] = arg
    return result


def java_model(path, item):
    from contextvoyage.languages import field, string, text

    annotations = dict(java_annotations(item))
    table_attr = annotations.get("Table") or annotations.get("TableName")
    if not table_attr or not field(item, "body"):
        return
    attrs = java_args(table_attr)
    table = table_name(
        string(attrs.get("name", attrs.get("value"))), string(attrs["schema"]) if "schema" in attrs else ""
    )
    if not table:
        return
    model = text(field(item, "name"))
    yield f"orm:{path}#{model}", "maps_table", "table:" + table, table_attr.start_point.row + 1
    for member in field(item, "body").named_children:
        if member.type not in ("field_declaration", "method_declaration"):
            continue
        decorators = dict(java_annotations(member))
        if "Transient" in decorators:
            continue
        attr = next(
            (
                decorators[k]
                for k in ("Column", "JoinColumn", "TableField", "TableId", "Id", "Basic")
                if k in decorators
            ),
            None,
        )
        if not attr:
            continue
        options = java_args(attr)
        if "table" in options or text(options.get("exist")) == "false":
            continue
        named = options.get("name", options.get("value"))
        if member.type == "method_declaration":
            getter = re.fullmatch(r"(?:get|is)([A-Z]\w*)", text(field(member, "name")))
            if not getter or field(member, "parameters").named_child_count:
                continue
            prop = getter[1][0].lower() + getter[1][1:]
        else:
            props = [text(field(c, "name")) for c in member.named_children if c.type == "variable_declarator"]
            if len(props) != 1:
                continue
            prop = props[0]
        if "JoinColumn" in decorators and not named:
            continue
        flags = []
        if "Id" in decorators or "TableId" in decorators:
            flags.append("primary_key")
        if text(options.get("nullable")) == "false":
            flags.append("not_null")
        if text(options.get("unique")) == "true":
            flags.append("unique_key")
        yield from mapping(
            path,
            model,
            table,
            prop,
            string(named) if named else prop,
            attr.start_point.row + 1,
            explicit=bool(named),
            kind=text(field(member, "type")) if "JoinColumn" not in decorators else None,
            flags=flags,
        )


def java_statement(value):
    """Keep physical source lines across arrays, comments and text blocks."""
    from contextvoyage.languages import text
    from contextvoyage.mybatis import document, statement_tokens

    parts = value.named_children if value.type == "element_value_array_initializer" else [value]
    first = previous = value.start_point.row
    chunks = []
    for part in parts:
        if "comment" in part.type:
            continue
        if part.type != "string_literal":
            return None
        raw = text(part)
        literal = raw[3:-3] if raw.startswith('"""') else raw[1:-1]
        # XML attributes and quoted SQL identifiers may use escaped quotes.
        # Leave other Java escape sequences to the compiler.
        literal = literal.replace(r"\"", '"')
        if "\\" in literal:
            return None
        chunks.extend(("\n" * (part.start_point.row - previous) or " ", literal))
        previous = part.end_point.row
    sql = "".join(chunks)
    if not re.match(r"\s*<script(?:\s|>)", sql):
        return tokenize(sql, first + 1), False
    try:
        script = document(sql)
        tokens, conditional, _ = statement_tokens(script, max(50000, len(sql) * 16))
    except ValueError:
        # One unsupported script must not discard unrelated Java symbols.
        return None
    return (t._replace(line=t.line + first) for t in tokens), conditional


def java_mapper(path, item, ports):
    from contextvoyage.grpc_links import nodes
    from contextvoyage.languages import field, string, text

    model = text(field(item, "name"))
    for method in field(item, "body").named_children:
        if method.type != "method_declaration":
            continue
        annotations = dict(java_annotations(method))
        queries = [annotations[k] for k in ("Select", "Insert", "Update", "Delete") if k in annotations]
        if len(queries) != 1:
            continue
        value = java_args(queries[0]).get("value")
        if not value:
            continue
        parsed = java_statement(value)
        if parsed is None:
            continue
        tokens, conditional = parsed
        statement = f"mybatis:{path}#{model}." + text(field(method, "name"))
        results = []
        if "Results" in annotations:
            for entry in nodes(annotations["Results"], "annotation"):
                if text(field(entry, "name")).split(".")[-1] != "Result":
                    continue
                args = java_args(entry)
                label, prop = string(args.get("column")), string(args.get("property"))
                if label and prop and NAME.fullmatch(prop) and re.fullmatch(IDENT, label):
                    results.append((label, statement + "." + prop, entry.start_point.row + 1))
        yield from analyze(
            path, tokens, statement=statement, results=results, ports=ports, conditional=conditional
        )


def decorators(item):
    from contextvoyage.languages import field, string, text

    for d in item.named_children:
        if d.type != "decorator" or not d.named_children:
            continue
        call = d.named_children[0]
        if call.type != "call_expression":
            continue
        options = {}
        for arg in field(call, "arguments").named_children:
            if arg.type == "object":
                for pair in arg.named_children:
                    if pair.type == "pair":
                        value = field(pair, "value")
                        key = text(field(pair, "key"))
                        options[key] = (
                            text(value) if key in ("nullable", "unique", "primary") else string(value)
                        )
            elif arg.type == "string":
                options["value"] = string(arg)
        yield text(field(call, "function")).split(".")[-1], (options, d.start_point.row + 1)


def typescript_model(path, item):
    from contextvoyage.languages import field, text

    attrs = dict(decorators(item))
    if item.parent.type == "export_statement":
        attrs.update(decorators(item.parent))
    if "Entity" not in attrs:
        return
    settings, line = attrs["Entity"]
    table = table_name(settings.get("name", settings.get("value")), settings.get("schema", ""))
    if not table:
        return
    model = text(field(item, "name"))
    yield f"orm:{path}#{model}", "maps_table", "table:" + table, line
    for member in field(item, "body").named_children:
        if member.type != "public_field_definition":
            continue
        prop = text(field(member, "name"))
        for kind, (args, line) in decorators(member):
            if kind in ("Column", "PrimaryColumn", "PrimaryGeneratedColumn", "JoinColumn"):
                if kind != "JoinColumn" or "name" in args:
                    flags = []
                    if kind in ("PrimaryColumn", "PrimaryGeneratedColumn") or args.get("primary") == "true":
                        flags.append("primary_key")
                    if args.get("unique") == "true":
                        flags.append("unique_key")
                    if args.get("nullable") == "false":
                        flags.append("not_null")
                    yield from mapping(
                        path,
                        model,
                        table,
                        prop,
                        args.get("name", prop),
                        line,
                        explicit="name" in args,
                        kind=args.get("type")
                        or args.get("value")
                        or (text(field(member, "type")).lstrip(": ") if kind != "JoinColumn" else None),
                        flags=flags,
                    )


def csharp_attributes(item):
    from contextvoyage.languages import field, string, text

    for group in item.named_children:
        if group.type != "attribute_list":
            continue
        for attr in group.named_children:
            if attr.type != "attribute":
                continue
            values = {}
            for args in attr.named_children:
                if args.type == "attribute_argument_list":
                    for arg in args.named_children:
                        if arg.type == "attribute_argument" and arg.named_children:
                            values[text(field(arg, "name")) or "value"] = string(arg.named_children[-1])
            yield (
                text(field(attr, "name")).split(".")[-1].removesuffix("Attribute"),
                (values, attr.start_point.row + 1),
            )


def csharp_model(path, item):
    from contextvoyage.languages import field, text

    attrs = dict(csharp_attributes(item))
    if "Table" not in attrs:
        return
    args, line = attrs["Table"]
    table = table_name(args.get("value"), args.get("Schema", ""))
    if not table:
        return
    model = text(field(item, "name"))
    yield f"orm:{path}#{model}", "maps_table", "table:" + table, line
    for member in field(item, "body").named_children:
        if member.type != "property_declaration":
            continue
        props = dict(csharp_attributes(member))
        if ("Column" in props or "Key" in props) and "NotMapped" not in props:
            options, line = props["Column"] if "Column" in props else props["Key"]
            prop = text(field(member, "name"))
            yield from mapping(
                path,
                model,
                table,
                prop,
                options.get("value", prop),
                line,
                explicit="value" in options,
                kind=text(field(member, "type")).rstrip("?"),
                flags=[
                    role for attr, role in (("Key", "primary_key"), ("Required", "not_null")) if attr in props
                ],
            )
