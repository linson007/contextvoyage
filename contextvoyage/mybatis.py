"""Read mapper XML without loading a DTD, running scripts or evaluating OGNL."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from xml.parsers import expat

from contextvoyage.sql_columns import NAME, Token, analyze, tokenize


@dataclass
class Element:
    tag: str
    attributes: dict
    line: int
    children: list = field(default_factory=list)

    def elements(self):
        return (c for c in self.children if isinstance(c, Element))


def document(source):
    parser = expat.ParserCreate()
    root = Element("", {}, 1)
    stack = [root]

    def start(tag, attrs):
        if len(stack) > 64:
            raise ValueError("Mapper XML depth exceeded")
        item = Element(tag, attrs, parser.CurrentLineNumber)
        stack[-1].children.append(item)
        stack.append(item)

    def data(body):
        items = stack[-1].children
        physical = parser.CurrentLineNumber
        if not items or isinstance(items[-1], Element):
            items.append(([physical], []))
        # Expat decodes character references and removes comments. A newline
        # in the rendered SQL need not advance the source line, and a comment
        # can advance several source lines without adding any SQL characters.
        lines, chunks = items[-1]
        if lines[-1] != physical:
            if chunks and not chunks[-1].endswith("\n"):
                chunks.append("\n")
                lines.append(physical)
            else:
                lines[-1] = physical
        chunks.append(body)
        lines.extend(range(physical + 1, physical + 1 + body.count("\n")))

    def reject(*args):
        raise ValueError("Mapper entities are not supported")

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda _: stack.pop()
    parser.CharacterDataHandler = data
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(source, True)
    except expat.ExpatError as exc:
        raise ValueError("Malformed mapper XML") from exc
    return next(root.elements())


def statement_tokens(node, remaining, lookup=None):
    """Share the XML grammar between mapper files and literal Java scripts."""
    conditional = False

    def expand(item, depth=0):
        nonlocal remaining, conditional
        remaining -= 1
        if remaining < 0:
            raise ValueError("Mapper expansion limit")
        if depth > 24:
            yield Token("dynamic!", item.line)
            return
        if item.tag == "include":
            fragment = lookup("sql", item.attributes.get("refid", "")) if lookup else None
            if fragment:
                yield from expand(fragment, depth + 1)
            else:
                yield Token("dynamic!", item.line)
            return
        if item.tag in ("bind", "selectKey"):
            return
        if item.tag in ("if", "choose", "foreach", "when", "otherwise", "trim", "where", "set"):
            conditional = True
        if item.tag in ("where", "set"):
            yield Token(item.tag, item.line)
        if item.tag == "trim":
            yield from tokenize(item.attributes.get("prefix", "").replace("\n", " "), item.line)
        for part in item.children:
            if isinstance(part, Element):
                yield from expand(part, depth + 1)
            else:
                lines, chunks = part
                text = "".join(chunks)
                remaining -= len(text)
                if remaining < 0:
                    raise ValueError("Mapper expansion limit")
                for token in tokenize(text):
                    yield token._replace(line=lines[token.line - 1])
        if item.tag == "trim":
            yield from tokenize(item.attributes.get("suffix", "").replace("\n", " "), item.line)

    tokens = list(expand(node))
    return tokens, conditional, remaining


def mapper(path, source, ports=None):
    if not re.search(r"<mapper\s", source):
        return
    root = document(source)
    namespace = root.attributes.get("namespace", "")
    if root.tag != "mapper" or not NAME.fullmatch(namespace):
        return
    definitions = {}
    for item in root.elements():
        key = item.tag, item.attributes.get("id")
        if item.tag in ("sql", "resultMap") and key[1]:
            definitions[key] = item if key not in definitions else None

    def lookup(tag, ref):
        return definitions.get((tag, ref.removeprefix(namespace + ".")))

    # Bound repeated expansion across the whole document, including empty includes.
    remaining = max(50000, len(source) * 16)

    def properties(item, prefix="", column_prefix="", depth=0, ancestors=()):
        nonlocal remaining
        if depth > 16 or id(item) in ancestors:
            return
        ancestors = (*ancestors, id(item))
        overrides = {child.attributes.get("property") for child in item.elements()}
        if "extends" in item.attributes and (parent := lookup("resultMap", item.attributes["extends"])):
            for label, prop, line in properties(parent, prefix, column_prefix, depth + 1, ancestors):
                if prop.removeprefix(prefix).split(".")[0] not in overrides:
                    yield label, prop, line
        for entry in item.elements():
            remaining -= 1
            if remaining < 0:
                raise ValueError("Mapper expansion limit")
            attrs = entry.attributes
            name = attrs.get("property", attrs.get("name", ""))
            label = column_prefix + attrs.get("column", "")
            if entry.tag == "constructor":
                yield from properties(entry, prefix, column_prefix, depth + 1, ancestors)
            elif not NAME.fullmatch(name):
                continue
            elif entry.tag in ("association", "collection"):
                nested = lookup("resultMap", attrs["resultMap"]) if "resultMap" in attrs else entry
                if nested and "select" not in attrs:
                    yield from properties(
                        nested,
                        prefix + name + ".",
                        column_prefix + attrs.get("columnPrefix", ""),
                        depth + 1,
                        ancestors,
                    )
            elif (
                entry.tag in ("result", "id", "arg", "idArg")
                and "column" in attrs
                and NAME.fullmatch(label)
                and "." not in label
            ):
                yield label, prefix + name, entry.line

    operations = {"select", "insert", "update", "delete"}
    frequency = Counter(item.attributes.get("id") for item in root.elements() if item.tag in operations)
    for item in root.elements():
        if item.tag not in operations:
            continue
        method = item.attributes.get("id", "")
        if not NAME.fullmatch(method):
            method = str(item.line)
        statement = f"mybatis:{path}#{namespace}.{method}"
        if ports is not None and method.isidentifier() and frequency[method] == 1:
            ports.append((namespace + "." + method, "mapper_statement", statement, item.line))
        results = []
        inferred = ""
        mapping = lookup("resultMap", item.attributes.get("resultMap", ""))
        if mapping:
            model = mapping.attributes.get("type", "")
            model = model if NAME.fullmatch(model) else mapping.attributes["id"]
            if NAME.fullmatch(model):
                results = [
                    (label, f"mybatis:{path}#{model}.{name}", line)
                    for label, name, line in properties(mapping)
                ]
        elif "resultMap" not in item.attributes and item.tag == "select":
            typename = item.attributes.get("resultType", "")
            # Object result labels are possible bean property names. Scalar
            # and container aliases do not imply a bean.
            if (
                NAME.fullmatch(typename)
                and typename.split(".")[-1][:1].isupper()
                and not typename.startswith(("java.", "javax."))
                and typename.lower()
                not in {
                    "int",
                    "integer",
                    "long",
                    "boolean",
                    "double",
                    "byte",
                    "float",
                    "short",
                    "char",
                    "character",
                    "object",
                    "string",
                    "bigdecimal",
                    "biginteger",
                    "date",
                    "map",
                    "hashmap",
                    "list",
                    "arraylist",
                    "collection",
                    "resultset",
                }
            ):
                inferred = f"mybatis:{path}#{typename}"
        tokens, conditional, remaining = statement_tokens(item, remaining, lookup)
        yield from analyze(
            path,
            tokens,
            statement=statement,
            results=results,
            conditional=conditional,
            ports=ports,
            model=inferred,
        )


def interface(path, item, ports):
    """Bind only top-level Java methods. An overload cannot select an XML statement by ID."""
    from contextvoyage.languages import field as attr
    from contextvoyage.languages import text
    from contextvoyage.orm import java_annotations

    model = text(attr(item, "name"))
    if item.parent.type != "program" or not attr(item, "body"):
        return
    declarations = [
        m for m in attr(item, "body").named_children if m.type == "method_declaration" and not attr(m, "body")
    ]
    annotated = {"Select", "Insert", "Delete", "Update"}
    if not (
        model.endswith(("Mapper", "Dao", "DAO"))
        or "Mapper" in dict(java_annotations(item))
        or any(annotated.intersection(dict(java_annotations(m))) for m in declarations)
    ):
        return
    package = next((text(c) for c in item.parent.named_children if c.type == "package_declaration"), "")
    prefix = package.removeprefix("package").strip().rstrip(";").strip()
    namespace = prefix + "." + model if prefix else model
    if not NAME.fullmatch(namespace):
        return
    # Detect overloads before exporting facts. Two declarations can share a
    # line, in which case a DISTINCT signed publication would hide the conflict.
    frequency = Counter(text(attr(m, "name")) for m in declarations)
    for member in declarations:
        name = text(attr(member, "name"))
        if not name.isidentifier() or frequency[name] != 1:
            continue
        symbol = namespace + "." + name
        ports.append((symbol, "mapper_method", f"java:{path}.{model}.{name}", member.start_point.row + 1))
        annotations = [a for kind, a in java_annotations(member) if kind in annotated]
        if len(annotations) == 1:
            ports.append(
                (
                    symbol,
                    "mapper_statement",
                    f"mybatis:{path}#{model}.{name}",
                    annotations[0].start_point.row + 1,
                )
            )


def resolve(db, catalog):
    """Rebuild same-module pairs. Never copy a peer's name into searchable words."""
    db.execute("DELETE FROM edges WHERE rel='maps_statement'")
    statements = defaultdict(list)
    methods = defaultdict(list)
    for path, symbol, role, node, line in db.execute(
        "SELECT path,symbol,role,node,line FROM bindings WHERE role IN ('mapper_method','mapper_statement')"
    ):
        key = (catalog.module(path), symbol)
        collection = methods if role == "mapper_method" else statements
        collection[key].append((path, node, line))
    for key, entries in statements.items():
        if len(entries) != 1 or len(methods.get(key, ())) != 1:
            continue
        path, method, line = methods[key][0]
        statement = entries[0][1]
        # Annotation providers, dynamic names and empty statements have no
        # indexed SQL to follow. Do not create dangling graph nodes for them.
        if db.execute(
            "SELECT 1 FROM edges WHERE path=? AND src=? LIMIT 1", (entries[0][0], statement)
        ).fetchone():
            db.execute("INSERT INTO edges VALUES(?,?,'maps_statement',?,?)", (path, method, statement, line))
