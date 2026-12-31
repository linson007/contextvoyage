"""Browse visible SQL and mapping evidence in the current read snapshot."""

import re
from collections import Counter, defaultdict
from functools import lru_cache

from contextvoyage.relations import (
    COLUMN_GAPS,
    COLUMN_RELATIONS,
    COLUMN_USES,
    PROVENANCE,
    SCHEMA_LINKS,
    TABLE_READS,
    TABLE_WRITES,
)
from contextvoyage.services import Catalog

TABLE_RELATIONS = TABLE_READS | TABLE_WRITES | {"defines_table", "maps_table"}
SCOPE = (
    "Static source evidence. Definitions may come from different migrations. "
    "Dynamic SQL, conventions and unindexed callers can hide uses. No live schema was checked."
)


def facts(db, table, column):
    """An FK belongs on both columns. Keep the original direction and citation."""
    if column:
        node = "column:" + table[6:] + "." + column
        condition = "(dst IN (?,?) OR (src=? AND rel='references_column'))"
        args = (node, "column:" + table[6:] + ".*", node)
    elif table:
        base = "column:" + table[6:] + "."
        end = base[:-1] + "/"
        condition = "(dst=? OR (dst>=? AND dst<?) OR (src>=? AND src<? AND rel='references_column'))"
        args = (table, base, end, base, end)
    else:
        condition = "(dst GLOB 'column:*' OR dst GLOB 'table:*')"
        args = ()
    order = "ORDER BY e.path,e.line,e.rel,e.src,e.dst" if table else ""
    if column:
        order = """ORDER BY CASE WHEN e.rel='defines_column' THEN 0
            WHEN e.rel IN ('reads_all_columns','uncertain_columns','positional_insert') THEN 2 ELSE 1 END,
            e.path,e.line,e.rel,e.src,e.dst"""
    for path, source, rel, target, line, digest in db.execute(
        f"""SELECT e.path,e.src,e.rel,e.dst,e.line,f.digest FROM edges e
                JOIN files f ON e.path=f.path WHERE {condition} {order}""",
        args,
    ):
        if rel in TABLE_RELATIONS and target.startswith("table:"):
            yield target, "", path, source, rel, target, line, digest
        elif rel in COLUMN_RELATIONS and target.startswith("column:"):
            endpoints = [target]
            if rel == "references_column" and source != target and source.startswith("column:"):
                endpoints.append(source)
            for endpoint in endpoints:
                address, sep, field = endpoint[7:].rpartition(".")
                identity = "table:" + address
                if sep and (not table or identity == table) and (not column or field in (column, "*")):
                    yield identity, field, path, source, rel, target, line, digest


def description(source, rel, target):
    if source.startswith("ddl:"):
        return source.rpartition("#")[2].partition(" ")[2]
    if rel == "references_column":
        return source[7:] + " → " + target[7:]
    if source.startswith(("orm:", "mybatis:", "index:")):
        return source.rpartition("#")[2]
    if source.startswith(("file:", "sql:")):
        return ""
    return source


def review_sites(db, node):
    """Bound the named and possible use samples independently for change reports."""

    def fetch(target, roles, limit):
        rows = db.execute(
            f"""SELECT path,line,src,rel,dst,digest FROM edges JOIN files USING(path)
                   WHERE (dst=? OR (src=? AND rel='references_column'))
                     AND rel IN ({",".join("?" for _ in roles)})
                   ORDER BY path,line,src,rel,dst LIMIT ?""",
            (target, target, *sorted(roles), limit + 1),
        ).fetchall()
        return [
            dict(
                path=p,
                line=n,
                source=s,
                relation=r,
                target=t,
                digest=d,
                provenance=PROVENANCE.get(r, "static"),
            )
            for p, n, s, r, t, d in rows[:limit]
        ], len(rows) > limit

    locations, more = fetch(node, COLUMN_USES, 8)
    possible, more_possible = fetch(node.rpartition(".")[0] + ".*", COLUMN_GAPS, 3)
    return dict(
        locations=locations,
        possible_locations=possible,
        truncated=more or more_possible,
        scope="Named references and possible uses in current files. Check database_schema for the full list.",
    )


def database_schema(db, table=None, column=None, query=None, offset=0, limit=50, *, team=""):
    """List tables, then columns, then exact sites plus separately labeled possible uses."""
    if (
        not all(v is None or isinstance(v, str) and len(v) <= 512 for v in (table, column, query))
        or not isinstance(team, str)
        or type(offset) is not int
        or offset < 0
        or type(limit) is not int
        or not 1 <= limit <= 200
    ):
        raise ValueError("Invalid database filters or page.")
    if table is not None and (not table.startswith("table:") or not table[6:]):
        raise ValueError("Choose an exact table: identifier from database_schema.")
    if column is not None and (not table or not re.fullmatch(r"[a-zA-Z_][\w$]*", column)):
        raise ValueError("Choose a table and one unqualified column name.")
    if column and query:
        raise ValueError("Use query when listing tables or columns.")
    column = column.lower() if column else None
    catalog = Catalog(db)
    view = "evidence" if column else "columns" if table else "tables"
    terms = (query or "").casefold().split()
    gaps = []
    items = []
    table_evidence = []
    errors = db.execute("SELECT count(*) FROM files WHERE error IS NOT NULL").fetchone()[0]
    if errors:
        gaps.append("parse_errors")
    counts = Counter()
    totals = defaultdict(Counter)
    details = defaultdict(lambda: defaultdict(set))
    matched = set()
    exact = possible = 0

    @lru_cache(maxsize=4096)
    def service(path):
        return catalog.component_name(path)

    @lru_cache(maxsize=4096)
    def allowed(path):
        return not team or team in catalog.teams(path)

    for identity, field, path, source, rel, target, line, digest in facts(db, table, column):
        if not allowed(path):
            continue
        if column:
            uncertain = rel in COLUMN_GAPS
            counts[rel] += 1
            if offset <= exact + possible < offset + limit:
                owners, _ = catalog.owners(path)
                items.append(
                    dict(
                        path=path,
                        line=line,
                        digest=digest,
                        service=service(path),
                        owners=owners,
                        source=source,
                        target=target,
                        relation=rel,
                        possible=uncertain,
                        provenance=PROVENANCE.get(rel, "static"),
                        detail=description(source, rel, target),
                    )
                )
                if source.startswith("mybatis:") and rel not in (
                    "maps_column",
                    "inferred_column",
                    "binds_column",
                    "schema_property",
                ):
                    pair = db.execute(
                        """SELECT e.path,e.line,f.digest,e.src FROM edges e JOIN files f USING(path)
                      WHERE e.rel='maps_statement' AND e.dst=? LIMIT 1""",
                        (source,),
                    ).fetchone()
                    if pair and allowed(pair[0]):
                        items[-1]["mapper_method"] = dict(zip(("path", "line", "digest", "node"), pair))
            exact += not uncertain
            possible += uncertain
            continue
        if table and field in ("", "*"):
            counts[rel] += 1
            possible += field == "*"
            if len(table_evidence) < 12:
                table_evidence.append(
                    dict(path=path, line=line, digest=digest, service=service(path), relation=rel)
                )
            continue
        key = field if table else identity
        totals[key][rel] += 1
        record = details[key]
        if table:
            if rel == "defines_column":
                if kind := description(source, rel, target):
                    record["types"].add(kind)
            elif rel == "alters_column":
                action = description(source, rel, target)
                if action.startswith("type "):
                    record["types"].add(action[5:])
            elif rel == "model_type":
                record["model_types"].add(description(source, rel, target).partition(" ")[2])
            elif rel in ("maps_column", "inferred_column", "schema_property"):
                record["properties"].add(description(source, rel, target))
            elif rel == "references_column":
                if source == "column:" + identity[6:] + "." + field:
                    record["references"].add(target)
                else:
                    record["referenced_by"].add(source)
        elif field and field != "*":
            record["columns"].add(field)
        record["services"].add(service(path))
        if terms:
            text = " ".join((identity, field, path, source, target, service(path))).casefold()
            if all(term in text for term in terms):
                matched.add(key)
    if column:
        total = exact + possible
        if not exact:
            gaps.append("column_level_usage")
        if not counts["defines_column"]:
            gaps.append("column_definition_missing")
        if counts["defines_column"] > 1:
            gaps.append("multiple_column_definitions")
        if counts["inferred_column"] or counts["schema_property"]:
            gaps.append("verify_naming_conventions")
        if any(counts[role] for role in SCHEMA_LINKS):
            gaps.append("check_inferred_table")
        if any(counts[k] for k in ("drops_column", "renames_column", "renamed_column", "alters_column")):
            gaps.append("verify_migration_order")
    else:
        keys = sorted(matched if terms else totals)
        total = len(keys)
        for key in keys[offset : offset + limit]:
            entry = details[key]
            data = dict(
                counts=dict(sorted(totals[key].items())),
                services=sorted(entry["services"])[:20],
                service_count=len(entry["services"]),
            )
            if table:
                data.update(column=key, node="column:" + table[6:] + "." + key)
                samples = ("types", "model_types", "properties", "references", "referenced_by")
                for name in samples:
                    data[name] = sorted(entry[name])[:10]
                data["sampled"] = any(len(entry[name]) > 10 for name in samples)
            else:
                database, _, name = key[6:].rpartition("/")
                data.update(table=key, database=database, name=name, columns=len(entry["columns"]))
            items.append(data)
    if possible:
        gaps.append("possible_column_uses")
    if table and not total and not counts:
        gaps.append("no_visible_matches")
    result = dict(
        view=view,
        table=table,
        column=column,
        items=items,
        total=total,
        offset=offset,
        next_offset=offset + limit if offset + limit < total else None,
        scope=SCOPE,
        gaps=gaps,
        counts=dict(sorted(counts.items())),
        possible=possible,
        parse_errors=errors,
    )
    if table and not column:
        result.update(
            table_evidence=table_evidence, table_evidence_omitted=sum(counts.values()) - len(table_evidence)
        )
    if column:
        result.update(
            node="column:" + table[6:] + "." + column,
            exact=exact,
            status="review_required" if exact else "unknown",
        )
    return result
