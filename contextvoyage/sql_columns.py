"""Literal SQL declarations and column uses, without executing SQL."""

import json
import re
from collections import defaultdict
from itertools import chain
from typing import NamedTuple

from contextvoyage.relations import SCHEMA_LINKS

IDENT = r"[a-zA-Z_][\w$]*"
NAME = re.compile(IDENT + r"(?:\." + IDENT + ")*")
PART = rf'(?:{IDENT}|"[^"\n]*"|`[^`\n]*`|\[[^\[\]\n]*\])'
LEX = re.compile(
    r"--[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"
    r"(?P<dollar>\$(?:[a-zA-Z_]\w*)?\$)[\s\S]*?(?:(?P=dollar)|\Z)|"
    r"(?:[eENnXxBb])?'(?:''|\\[\s\S]|[^'\\])*(?:'|\Z)|"
    r"(?<![\w.])[\w.]*\$\{[^{}]*\}[\w.]*|#\{[^{}]*\}|::|[:@]\w+|\$\d+|%\(\w+\)s|%s|"
    rf"{PART}(?:[ \t]*\.[ \t]*(?:{PART}|\*))*|"
    r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\S"
)
# Never interpret bind parameters, literals or language keywords as column names.
RESERVED = set(
    """
select distinct all as from join inner outer full left right cross natural lateral using
on where and or not is null true false unknown in like ilike escape between exists any some
case when then else end by group having order asc desc nulls last first limit offset fetch rows
next only for update share of nowait skip locked returning into insert values delete set
default conflict do nothing duplicate key ignore replace merge match over partition range
current row unbounded preceding following filter within collate interval date time timestamp
current_timestamp current_date current_time current_user session_user localtime localtimestamp
cast convert extract year month day hour minute second zone at with recursive union except
intersect window top percent ties distinctrow table references create alter drop truncate
constraint primary unique check foreign index if exists cascade restrict generated always
""".split()
)
CONTEXTUAL = {
    "date",
    "time",
    "timestamp",
    "year",
    "month",
    "day",
    "hour",
    "minute",
    "second",
    "zone",
    "key",
    "first",
    "last",
}
CLAUSES = {
    "from",
    "join",
    "on",
    "where",
    "having",
    "group",
    "order",
    "limit",
    "offset",
    "returning",
    "for",
    "set",
    "using",
    "fetch",
    "window",
}


class Token(NamedTuple):
    value: str
    line: int
    quoted: bool = False
    parameter: str = ""
    spelling: str = ""

    @property
    def key(self):
        return "" if self.quoted else self.value

    @property
    def name(self):
        return bool(NAME.fullmatch(self.value))


def tokenize(source, first=1):
    previous, line = 0, first
    for match in LEX.finditer(source):
        line += source.count("\n", previous, match.start())
        previous = match.start()
        raw = match[0]
        if raw.startswith(("--", "/*")):
            continue
        if raw.startswith("#{"):
            name = raw[2:-1].partition(",")[0].strip()
            yield Token("?", line, parameter=name if NAME.fullmatch(name) else "")
        elif raw.startswith("'") or raw[1:2] == "'" or match.group("dollar"):
            yield Token("?", line)
        elif "${" in raw:
            yield Token("dynamic!", line)
        elif raw == "::":
            yield Token(raw, line)
        elif raw.startswith(("$", ":", "@", "%(", "%s")):
            yield Token("?", line)
        elif raw[0] in '"`[' or raw[0].isalpha() or raw[0] == "_":
            # A dot inside a quoted component is not a schema separator.
            parts = re.findall(PART + r"|\*", raw)
            names = [part[1:-1] if part[0] in '"`[' else part for part in parts]
            if len(names) == 1 and "." in names[0] and NAME.fullmatch(names[0]):
                # A quoted nested result label is valid after AS, but is
                # never a qualified source column.
                yield Token("label!", line, spelling=names[0])
            elif not names or any(not re.fullmatch(IDENT, part) and part != "*" for part in names):
                yield Token("dynamic!", line)
            else:
                spelling = ".".join(names)
                yield Token(spelling.lower(), line, parts != names, spelling=spelling)
        else:
            yield Token(raw, line)


def top(tokens):
    depth = 0
    for i, token in enumerate(tokens):
        if not depth:
            yield i, token.key
        depth += (token.value == "(") - (token.value == ")")
        if depth < 0:
            return


def split(tokens):
    start = 0
    for i, key in top(tokens):
        if key == ",":
            if i > start:
                yield tokens[start:i]
            start = i + 1
    if start < len(tokens):
        yield tokens[start:]


def group(tokens):
    """Return the first parenthesized list and the unconsumed tail."""
    if not tokens or tokens[0].value != "(":
        return [], tokens
    depth = 0
    for i, token in enumerate(tokens):
        depth += (token.value == "(") - (token.value == ")")
        if not depth:
            return tokens[1:i], tokens[i + 1 :]
    return [], []


def names(tokens):
    return [part[0] for part in split(group(tokens)[0]) if part[0].name and len(part) == 1]


def column(table, name):
    return f"column:{table}.{name}"


def type_name(tokens):
    """Allow common type suffixes and precision, never enum or default values."""
    if (
        not tokens
        or not tokens[0].name
        or tokens[0].key
        in {
            "primary",
            "not",
            "unique",
            "references",
            "check",
            "default",
            "constraint",
            "generated",
            "null",
            "as",
            "set",
            "drop",
            "add",
            "restart",
            "using",
        }
    ):
        return ""
    kind = tokens[0].value
    multi = [t.key for t in tokens[:2]] in (
        ["double", "precision"],
        ["character", "varying"],
        ["bit", "varying"],
    )
    if multi:
        kind += " " + tokens[1].key
    length, rest = group(tokens[2 if multi else 1 :])
    if (
        length
        and len(length) <= 3
        and re.fullmatch(r"\d{1,8}(?:,\d{1,8})?", size := "".join(t.value for t in length))
    ):
        kind += "(" + size + ")"
    if tokens[0].key in ("timestamp", "time") and [t.key for t in rest[:3]] in (
        ["with", "time", "zone"],
        ["without", "time", "zone"],
    ):
        kind += " " + rest[0].key + " time zone"
    elif rest and rest[0].key == "unsigned":
        kind += " unsigned"
    return kind


def qualified(schema, name):
    return f"{schema}.{name}" if schema and "." not in name else name


def ddl_schema(tokens, previous):
    """Trust only one literal search_path identifier. Never replay a database session."""
    keys = [t.key for t in tokens[:3]]
    if keys[:2] in (["reset", "search_path"], ["reset", "all"], ["discard", "all"]):
        return ""
    if keys[0] != "set":
        return previous
    if keys[1:2] in (["local"], ["session"]):
        return "" if keys[2:] in (["search_path"], ["schema"]) else previous
    if keys[1:2] == ["schema"]:
        return ""
    if keys[1:2] != ["search_path"]:
        return previous
    if len(tokens) == 4 and keys[2] in ("to", "="):
        value = tokens[3]
        if value.key != "default" and re.fullmatch(IDENT, value.value):
            return value.value
    return ""


def definition(owner, table, part, schema=""):
    """One CREATE or ALTER item. Keep types and key membership, never defaults."""
    if part[0].key == "constraint":
        part = part[2:]
    if not part:
        return
    keys = [t.key for t in part]
    first = part[0]
    local = []
    if first.key in ("primary", "unique", "foreign", "index") or (
        first.key == "key" and "(" in keys and any(t.name for t in group(part[keys.index("(") :])[0])
    ):
        if "(" not in keys:
            return
        pos = keys.index("(")
        local = names(part[pos:])
        relation = {"primary": "primary_key", "unique": "unique_key", "foreign": "foreign_key"}.get(
            first.key, "indexes_column"
        )
        for item in local:
            yield owner, relation, column(table, item.value), item.line
    elif first.key in ("check", "exclude", "like", "partition", "fulltext", "spatial") or not first.name:
        return
    else:
        local = [first]
        target = column(table, first.value)
        kind = type_name(part[1:])
        yield f"ddl:{owner[5:]}#{table}.{first.value} {kind}".rstrip(), "defines_column", target, first.line
        flags = {key: i for i, key in top(part)}
        for key, relation in (
            ("primary", "primary_key"),
            ("unique", "unique_key"),
            ("references", "foreign_key"),
            ("not", "not_null"),
        ):
            if key in flags:
                i = flags[key]
                if key == "not" and keys[i + 1 : i + 2] != ["null"]:
                    continue
                yield owner, relation, target, part[i].line
    if "references" in keys:
        pos = keys.index("references") + 1
        if pos < len(part) and part[pos].name:
            remote = qualified(schema, part[pos].value)
            yield owner, "reads_table", "table:" + remote, part[pos].line
            referenced = names(part[pos + 1 :])
            if len(local) == len(referenced):
                for left, right in zip(local, referenced):
                    yield (
                        column(table, left.value),
                        "references_column",
                        column(remote, right.value),
                        right.line,
                    )


def alteration(owner, table, action, part):
    """Cite both ends of an explicit rename, without replaying migration history."""
    item, rest = part[0], part[1:]
    prefix = f"ddl:{owner[5:]}#{table}."
    if action == "drop":
        yield owner, "drops_column", column(table, item.value), item.line
        return
    if action in ("rename", "change"):
        if action == "rename":
            if not rest or rest[0].key != "to":
                return
            rest = rest[1:]
        if not rest or not rest[0].name:
            return
        new, rest = rest[0], rest[1:]
        if new.value != item.value:
            yield (
                prefix + item.value + " to " + new.value,
                "renames_column",
                column(table, item.value),
                item.line,
            )
            yield (
                prefix + new.value + " from " + item.value,
                "renamed_column",
                column(table, new.value),
                new.line,
            )
        if action == "rename":
            return
        item = new
    first = [t.key for t in rest[:3]]
    detail = ""
    if action in ("modify", "change") or first[:1] == ["type"] or first == ["set", "data", "type"]:
        if action == "alter":
            rest = rest[1 if first[0] == "type" else 3 :]
        if kind := type_name(rest):
            detail = "type " + kind
    elif first and first[0] in ("set", "drop"):
        if first[1:] == ["not", "null"]:
            detail = first[0] + " not null"
        elif first[1:2] == ["default"]:
            detail = first[0] + " default"
    source = prefix + item.value + " " + detail if detail else owner
    yield source, "alters_column", column(table, item.value), item.line


def ddl(owner, tokens, ports, schema=""):
    keys = [t.key for t in tokens]
    if keys[0] == "create" and "index" in keys[:3] and "on" in keys:
        i = keys.index("on")
        if i + 1 >= len(tokens) or not tokens[i + 1].name:
            return
        table = qualified(schema, tokens[i + 1].value)
        index = tokens[i - 1].value if tokens[i - 1].name else ""
        fields = tokens[i + 2 :]
        if fields and fields[0].key == "using":
            fields = fields[2:]
        for part in split(group(fields)[0]):
            if part[0].name and (len(part) == 1 or part[1].key in ("asc", "desc")):
                yield (
                    f"index:{owner[5:]}#{index}",
                    "indexes_column",
                    column(table, part[0].value),
                    part[0].line,
                )
        return
    if keys[0] == "create" and "select" in keys and ("view" in keys[:6] or "table" in keys[:5]):
        start = keys.index("select")
        yield from query(
            owner, "sql:" + owner[5:] + "#" + str(tokens[start].line), tokens[start:], (), False, ports
        )
    if "table" not in keys[:5]:
        return
    i = keys.index("table") + 1
    while i < len(keys) and keys[i] in ("if", "not", "exists", "only"):
        i += 1
    if i >= len(keys) or not tokens[i].name:
        return
    table = qualified(schema, tokens[i].value)
    creating = keys[0] == "create"
    yield owner, "defines_table" if creating else "writes_table", "table:" + table, tokens[i].line
    tail = tokens[i + 1 :]
    if creating:
        if tail and tail[0].value == "(" and not group(tail)[0] and keys[i + 2 : i + 3] != [")"]:
            raise ValueError("Missing SQL column list")
        for part in split(group(tail)[0]):
            yield from definition(owner, table, part, schema)
    elif keys[0] == "alter":
        for clause in split(tail):
            action = clause[0].key
            if len(clause) < 2:
                continue
            if action != "add" and clause[1].key in ("index", "key", "primary", "foreign", "constraint"):
                continue
            start = 1
            while start < len(clause) and clause[start].key in ("column", "if", "not", "exists"):
                start += 1
            part = clause[start:]
            if not part or not part[0].name:
                continue
            if action == "add":
                yield from definition(owner, table, part, schema)
            elif action in ("drop", "alter", "modify", "rename", "change") and part[0].key != "to":
                yield from alteration(owner, table, action, part)


def tables(tokens):
    """Collect literal sources before attributing fields. Suppress local CTE names."""
    ctes = {
        tokens[i].value
        for i in range(1, len(tokens) - 2)
        if tokens[i - 1].key in ("with", ",", "recursive")
        and tokens[i + 1].key == "as"
        and tokens[i + 2].value == "("
    }
    # Keep FROM inside EXTRACT, SUBSTRING and similar functions out of
    # the source list. Preserve tables inside subqueries as possible uses.
    scopes = [""]
    for i, token in enumerate(tokens[:-1]):
        key = token.key
        previous = tokens[i - 1].key if i else ""
        if key == "(":
            scopes.append("")
            continue
        if key == ")":
            if len(scopes) > 1:
                scopes.pop()
            continue
        if key in (
            "select",
            "delete",
            "update",
            "merge",
            "where",
            "having",
            "group",
            "order",
            "limit",
            "set",
            "on",
            "returning",
        ):
            scopes[-1] = key
        if key == "from" and (previous == "distinct" or len(scopes) > 1 and not scopes[-1]):
            continue
        if key in ("from", "join") or key == "," and scopes[-1] == "from":
            relation = "writes_table" if previous == "delete" else "reads_table"
            scopes[-1] = "from"
        elif key == "using" and tokens[0].key in ("delete", "merge"):
            relation = "reads_table"
        elif (
            key == "into"
            and (
                previous in ("insert", "merge", "replace")
                or previous == "ignore"
                and i >= 2
                and tokens[i - 2].key == "insert"
            )
            or key == "update"
            and previous not in ("for", "do", "on", "key")
            or key == "truncate"
        ):
            relation = "writes_table"
        else:
            continue
        pos = i + 1
        if tokens[pos].key in ("only", "table") and pos + 1 < len(tokens):
            pos += 1
        target = tokens[pos]
        if (
            not target.name
            or target.value in ctes
            or target.key
            in (
                "select",
                "set",
                "lateral",
                "values",
                "where",
                "unnest",
                "on",
                "if",
                "of",
                "now",
                "current_timestamp",
            )
        ):
            continue
        if relation == "reads_table" and pos + 1 < len(tokens) and tokens[pos + 1].value == "(":
            continue
        yield pos, relation, target


def projection(part):
    """Separate a result label from a physical field, including implicit aliases."""
    if len(part) >= 3 and part[-2].key == "as" and (part[-1].name or part[-1].value == "label!"):
        return part[:-2], part[-1].spelling
    if (
        len(part) >= 2
        and part[-1].name
        and part[-1].key not in RESERVED
        and (
            part[-2].name
            and part[-2].key not in RESERVED
            or part[-2].value in (")", "?", "end")
            or part[-2].value.isdecimal()
        )
    ):
        return part[:-1], part[-1].spelling
    return part, ""


def binding(statement, t, target):
    if statement.startswith("mybatis:") and t.parameter:
        yield statement + "." + t.parameter, "binds_column", target, t.line


def query(owner, statement, tokens, results, conditional, ports, model=""):
    sources = list(tables(tokens))
    for _, rel, t in sources:
        yield owner, rel, "table:" + t.value, t.line
    if not sources:
        return
    keys = [t.key for t in tokens]
    # Treat an INSERT target list independently of the SELECT's source scope.
    if keys[0] in ("insert", "replace") and sources[0][1] == "writes_table":
        pos, _, table = sources[0]
        items, tail = group(tokens[pos + 1 :])
        if not items:
            yield statement, "positional_insert", column(table.value, "*"), table.line
        else:
            fields = list(split(items))
            values = list(split(group(tail[1:])[0])) if tail and tail[0].key == "values" else []
            for i, part in enumerate(fields):
                if len(part) == 1 and part[0].name:
                    target = column(table.value, part[0].value)
                    yield statement, "writes_column", target, part[0].line
                    if not conditional and len(fields) == len(values) and len(values[i]) == 1:
                        yield from binding(statement, values[i][0], target)
        returning = next((i for i, k in top(tail) if k == "returning"), len(tail))
        if tail and tail[0].key == "select":
            yield from query(owner, statement, tail[:returning], (), conditional, ports)
        if returning < len(tail):
            # RETURNING is a projection on the insert target. Keep its column
            # reads separate from the SELECT supplying the inserted values.
            rest = [Token("select", table.line), *tail[returning + 1 :], Token("from", table.line), table]
            for edge in query(owner, statement, rest, results, conditional, ports, model):
                if edge[1] != "reads_table":
                    yield edge
        if conditional or any(k in keys for k in ("dynamic!", "conflict", "duplicate")):
            yield statement, "uncertain_columns", column(table.value, "*"), table.line
        return
    # Never guess across nested scopes, CTEs, set operations or computed table names.
    # FROM in IS [NOT] DISTINCT FROM belongs to the comparison, not a
    # second source clause. Keep both operands in their original predicate.
    positions = {i: k for i, k in top(tokens) if not (k == "from" and i and keys[i - 1] == "distinct")}
    # Optional MyBatis clauses may supply a dynamic predicate or sort. Keep
    # the literal prefix, and never read through the computed suffix.
    if "dynamic!" in keys:
        cut = keys.index("dynamic!")
        if any(i < cut and k in ("where", "order", "group", "having") for i, k in positions.items()):
            yield from query(owner, statement, tokens[:cut], results, True, ports, model)
            return
    using = [i for i, k in positions.items() if k == "using"]
    join_fields = (
        names(tokens[using[0] + 1 :])
        if (len(using) == 1 and len(sources) == 2 and keys[0] == "select" and "join" in positions.values())
        else []
    )
    complex_query = (
        keys[0] not in ("select", "update", "delete", "insert", "replace")
        or keys.count("select") > int(keys[0] == "select")
        or any(k in keys for k in ("dynamic!", "union", "except", "intersect", "conflict", "duplicate"))
        or bool(using and not join_fields)
        or any(i not in positions for i, _, _ in sources)
    )
    # A derived table or table-valued function cannot be the default
    # owner of a field from the other side of a join.
    if sum(key in ("from", "join") for key in positions.values()) > len(sources):
        complex_query = True
    if complex_query or conditional:
        for _, _, t in sources:
            yield statement, "uncertain_columns", column(t.value, "*"), t.line
    if complex_query:
        return
    for field in join_fields:
        for _, _, table in sources:
            yield statement, "joins_column", column(table.value, field.value), field.line
    aliases = defaultdict(set)
    default = sources[0][2].value if len(sources) == 1 else None
    for pos, _, t in sources:
        j = pos + 1
        if j < len(keys) and keys[j] == "as":
            j += 1
        if j < len(keys) and tokens[j].name and keys[j] not in RESERVED:
            aliases[tokens[j].value].add(t.value)
        else:
            aliases[t.value].add(t.value)
            aliases[t.value.split(".")[-1]].add(t.value)

    ambiguous = set()
    source_names = [s.value for _, _, s in sources]
    can_infer = (
        ports is not None
        and 1 < len(sources) <= 16
        and len(set(source_names)) == len(sources)
        and sum(map(len, source_names)) <= 1024
        and not conditional
    )

    def candidate(node, role, token, line):
        if can_infer and "." not in token.value and len(token.value) <= 256:
            ports.append((json.dumps([role, token.value, *source_names]), "sql_candidate", node, line))

    def resolve(t):
        prefix, sep, name = t.value.rpartition(".")
        if not sep:
            if not default:
                ambiguous.add(t.line)
            return column(default, name) if default else None
        found = aliases.get(prefix, set())
        if len(found) != 1:
            ambiguous.add(t.line)
            return None
        return column(next(iter(found)), name)

    def expression(part, rel):
        for i, t in enumerate(part):
            before = part[i - 1].key if i else ""
            after = part[i + 1].key if i + 1 < len(part) else ""
            contextual = t.key in CONTEXTUAL and (
                len(part) == 1
                or after in ("=", "<", ">", "!", "is", "in", "between", "like")
                or before == "by"
                or before in ("=", ">", "<")
            )
            if (
                not t.name
                or (t.key in RESERVED and not contextual)
                or after == "("
                or before in ("as", "::", "collate", ".")
                or after == "."
            ):
                continue
            if target := resolve(t):
                yield statement, rel, target, t.line
                if after in ("=", "<", ">", "!", "like") and i + 2 < len(part):
                    j = i + 2
                    if part[j].key in ("=", ">") and j + 1 < len(part):
                        j += 1
                    yield from binding(statement, part[j], target)
            elif not default:
                role = {
                    "reads_column": "schema_read",
                    "filters_column": "schema_filter",
                    "joins_column": "schema_join",
                }[rel]
                candidate(statement, role, t, t.line)

    target_table = sources[0][2].value
    labels = defaultdict(list)
    stars = []
    clauses = [i for i, key in positions.items() if key in CLAUSES or key == "select"]
    for start, end in zip(clauses, clauses[1:] + [len(tokens)]):
        keyword = keys[start]
        body = tokens[start + 1 : end]
        if keyword in ("select", "returning"):
            if body and body[0].key in ("distinct", "all"):
                body = body[1:]
            for part in split(body):
                expr, label = projection(part)
                if len(expr) == 1 and (expr[0].value == "*" or expr[0].value.endswith(".*")):
                    t = expr[0]
                    for table in sorted(
                        {s.value for _, _, s in sources} if t.value == "*" else aliases.get(t.value[:-2], ())
                    ):
                        stars.append(table)
                        yield statement, "reads_all_columns", column(table, "*"), t.line
                else:
                    yield from expression(expr, "reads_column")
                    if (
                        len(expr) == 1
                        and expr[0].name
                        and (expr[0].key not in RESERVED or expr[0].key in CONTEXTUAL)
                    ):
                        name = label or expr[0].value.split(".")[-1]
                        labels[name.lower()].append((resolve(expr[0]), expr[0], name))
                    elif label:
                        labels[label.lower()].append(None)
        elif keyword == "set":
            for part in split(body):
                if len(part) >= 3 and part[0].name and part[1].key == "=":
                    target = resolve(part[0]) if "." in part[0].value else column(target_table, part[0].value)
                    if target:
                        yield statement, "writes_column", target, part[0].line
                        if len(part) == 3:
                            yield from binding(statement, part[2], target)
                    yield from expression(part[2:], "reads_column")
        elif keyword in ("where", "on", "having", "group", "order"):
            relation = (
                "joins_column"
                if keyword == "on"
                else "filters_column"
                if keyword in ("where", "having")
                else "reads_column"
            )
            if keyword in ("group", "order", "having"):
                body = [t for t in body if t.value not in labels]
            yield from expression(body, relation)
    if ambiguous:
        for _, _, t in sources:
            yield statement, "uncertain_columns", column(t.value, "*"), min(ambiguous)
    if model:
        results = [
            (key, model + "." + hits[0][2], hits[0][1].line)
            for key, hits in labels.items()
            if len(hits) == 1 and hits[0]
        ]
    for label, prop, line in results:
        hits = labels.get(label.lower(), [])
        if len(hits) == 1 and hits[0] and not stars:
            target, token, _ = hits[0]
            if target:
                yield prop, "inferred_column" if model else "maps_column", target, line
            else:
                candidate(prop, "schema_property", token, line)
        elif not hits and len(stars) == 1:
            yield prop, "inferred_column", column(stars[0], label.lower()), line


def analyze(path, tokens, *, statement=None, results=(), conditional=False, ports=None, model=""):
    """Use one statement scope at a time. Deduplicate repeated facts at one location."""
    owner = "file:" + path
    current = []
    seen = set()
    # A literal `SET search_path TO schema` qualifies later bare DDL names in this file.
    schema = ""
    for token in chain(tokens, (Token(";", 0),)):
        if token.value != ";":
            current.append(token)
            continue
        if current:
            if current[0].key in ("set", "reset", "discard"):
                schema = ddl_schema(current, schema)
                current = []
                continue
            if current[0].key in ("create", "alter", "drop"):
                edges = ddl(owner, current, ports, schema)
            else:
                edges = query(
                    owner,
                    statement or f"sql:{path}#{current[0].line}",
                    current,
                    results,
                    conditional,
                    ports,
                    model,
                )
            for edge in edges:
                key = edge[:3] if edge[1] in ("defines_table", "writes_table", "reads_table") else edge
                if key not in seen:
                    seen.add(key)
                    yield edge
            current = []


def decode_candidate(symbol):
    """The hub accepts only bounded, unqualified fields and literal table names."""
    values = json.loads(symbol)
    if not (
        isinstance(values, list)
        and 4 <= len(values) <= 18
        and all(isinstance(v, str) for v in values)
        and values[0] in SCHEMA_LINKS
        and re.fullmatch(IDENT, values[1])
        and all(NAME.fullmatch(v) for v in values[2:])
        and len(set(values[2:])) == len(values) - 2
    ):
        raise ValueError("Invalid SQL candidate")
    return values


def resolve_candidates(db, scope):
    """Resolve a bare field only if declarations cover every joined table.

    Keep the statement's original uncertainty warning. These links depend
    on the indexed DDL and must disappear if any supporting file is hidden.
    """
    db.execute("DELETE FROM edges WHERE rel GLOB 'schema_*'")
    db.execute("DELETE FROM bindings WHERE role='sql_support'")
    if not db.execute("SELECT 1 FROM bindings WHERE role='sql_candidate' LIMIT 1").fetchone():
        return
    declared = defaultdict(set)
    has_columns = set()
    columns = defaultdict(set)
    changed = set()
    for path, rel, dst in db.execute("""SELECT path,rel,dst FROM edges
            WHERE rel IN ('defines_column','defines_table','drops_column','renames_column','renamed_column')"""):
        if rel == "defines_table" and dst.startswith("table:"):
            declared[dst[6:]].add(path)
        elif dst.startswith("column:"):
            table, _, name = dst[7:].rpartition(".")
            if rel == "defines_column":
                columns[table, name].add(path)
                has_columns.add(table)
            else:
                changed.add((table, name))
    links = set()
    support = set()
    for path, symbol, node, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='sql_candidate'"
    ):
        role, name, *names = decode_candidate(symbol)
        tables = [scope(path) + "/" + t for t in names]
        if any(t not in declared or t not in has_columns or (t, name) in changed for t in tables):
            continue
        matches = [t for t in tables if (t, name) in columns]
        if len(matches) != 1:
            continue
        match = matches[0]
        # Multiple migration snapshots can disagree. Every declaration
        # of the chosen table must independently contain the field.
        if not declared[match].issubset(columns[match, name]):
            continue
        links.add((path, node, role, column(match, name), line))
        for t in tables:
            support.update((path, ref) for ref in declared[t])
    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)", sorted(links))
    db.executemany("INSERT INTO bindings VALUES(?,?,'sql_support','',1)", sorted(support))
