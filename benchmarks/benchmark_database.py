"""Replay selected column and mapper citations at one public JPetStore revision."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph
from contextvoyage.git_sources import git, revision

HEAD = "09d46b522219b7a6f8c01d1f22951a58b5136597"
DOMAIN = "src/main/java/org/mybatis/jpetstore/domain/"
# Selected by reading the SQL projection, assignments and predicates. These
# are regression checks on a development sample, not a held-out evaluation.
SITES = (
    ("Account", 33, "account.addr1", "inferred_column", "Account.address1"),
    ("Account", 85, "account.addr1", "binds_column", "AccountMapper.updateAccount.address1"),
    ("Category", 32, "category.catid", "filters_column", "CategoryMapper.getCategory"),
    ("Item", 31, "item.supplier", "schema_property", "Item.supplierId"),
    ("Item", 34, "product.descn", "schema_property", "Item.product.description"),
    ("Item", 63, "inventory.qty", "schema_property", "Item.quantity"),
    ("LineItem", 34, "lineitem.orderid", "filters_column", "LineItemMapper.getLineItemsByOrderId"),
    ("Order", 51, "orders.totalprice", "schema_read", "OrderMapper.getOrder"),
    ("Order", 96, "orders.totalprice", "writes_column", "OrderMapper.insertOrder"),
    ("Product", 30, "product.descn", "inferred_column", "Product.description"),
    ("Sequence", 34, "sequence.nextid", "writes_column", "SequenceMapper.updateSequence"),
)


def measure(root):
    if revision(root) != HEAD:
        raise ValueError("Use the pinned mybatis/jpetstore-6 commit " + HEAD)
    with closing(sqlite3.connect(":memory:")) as db:
        result = engine.index(db, root, True)
        if result["errors"] or revision(root) != HEAD:
            raise ValueError("Check the pinned revision and install the language parsers")
        tables = graph.run(db, "database_schema")["items"]
        by_name = {row["name"]: row["table"] for row in tables}
        missing = []
        for mapper, line, target, role, label in SITES:
            table, field = target.split(".")
            page = graph.run(db, "database_schema", table=by_name[table], column=field, limit=200)
            if not any(
                row["path"].endswith("/" + mapper + "Mapper.xml")
                and row["line"] == line
                and row["relation"] == role
                and row["detail"].endswith(label)
                for row in page["items"]
            ):
                missing.append([mapper, line, target])

        def count(sql):
            return db.execute(sql).fetchone()[0]

        properties = {
            s.partition("#")[2]
            for (s,) in db.execute(
                "SELECT DISTINCT src FROM edges WHERE path LIKE '%Mapper.xml' AND rel IN ('inferred_column','schema_property')"
            )
        }
        java = {}
        unmatched = []
        for prop in sorted(properties):
            model, member, *_ = prop.split(".")
            if model not in java:
                source = git(root, "show", f"{HEAD}:{DOMAIN}{model}.java").decode()
                java[model] = {
                    name.casefold()
                    for name in re.findall(r"\bpublic\s+[\w<>.]+\s+(?:get|is|set)(\w+)\s*\(", source)
                }
            if member.casefold() not in java[model]:
                unmatched.append(prop)
        return dict(
            revision=HEAD,
            tables=count("SELECT count(DISTINCT dst) FROM edges WHERE rel='defines_table'"),
            columns=count("SELECT count(DISTINCT dst) FROM edges WHERE rel='defines_column'"),
            xml_statements=count(
                "SELECT count(*) FROM bindings WHERE role='mapper_statement' AND path LIKE '%Mapper.xml'"
            ),
            interface_links=count("SELECT count(*) FROM edges WHERE rel='maps_statement'"),
            xml_columns_without_ddl=count("""SELECT count(*) FROM (
                 SELECT dst FROM edges WHERE path LIKE '%Mapper.xml' AND dst LIKE 'column:%' AND dst NOT LIKE '%.*'
                 EXCEPT SELECT dst FROM edges WHERE rel='defines_column')"""),
            inferred_properties=len(properties),
            missing_top_level_accessors=unmatched,
            selected_sites=len(SITES),
            missing_sites=missing,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    result = measure(parser.parse_args().checkout)
    print(json.dumps(result, indent=2))
    if (
        result["missing_sites"]
        or result["missing_top_level_accessors"]
        or result["xml_columns_without_ddl"]
        or not result["xml_statements"] == result["interface_links"] == 25
    ):
        raise SystemExit(1)
