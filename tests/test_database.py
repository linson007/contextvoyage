"""Offline SQL, MyBatis and model evidence, including scoped refresh and negative controls."""

import shutil
import sqlite3
import unittest
from contextlib import closing

from contextvoyage import engine, graph, review, review_service, web
from contextvoyage.extractors import extract
from tests.test_enterprise import Workspace
from tests.test_hub import commit
from tests.test_service_links import installed

DDL = """-- CREATE TABLE ignored(secret CHAR(30));
CREATE TABLE sales.customers (
    id BIGINT PRIMARY KEY,
    region VARCHAR(3)
);
CREATE TABLE IF NOT EXISTS "sales"."Orders" (
    id BIGINT,
    customer_id BIGINT NOT NULL,
    total_amount DECIMAL(12, 2) DEFAULT 99,
    status VARCHAR(30) UNIQUE DEFAULT 'private_value',
    PRIMARY KEY (id),
    CONSTRAINT customer_fk FOREIGN KEY (customer_id) REFERENCES sales.customers(id)
);
CREATE INDEX idx_status ON sales.orders(status DESC);
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS note text;
"""
MAPPER = """<?xml version="1.0"?>
<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN" "https://invalid.example/mapper.dtd">
<mapper namespace="shop.OrderMapper">
  <!-- SELECT * FROM ignore -->
  <resultMap id="order" type="Order">
    <id property="orderId" column="order_key"/>
    <result column="amt" property="amount"/>
    <result column="not_selected" property="unrelated"/>
    <association property="customer">
      <result column="location" property="region"/>
    </association>
  </resultMap>
  <sql id="base">o.id AS order_key,
     o.total_amount AS amt</sql>
  <sql id="projection"><include refid="shop.OrderMapper.base"/>, c.region AS location</sql>
  <select id="find" resultMap="order">
    SELECT <include refid="projection"/> FROM sales.orders o
    JOIN sales.customers c ON o.customer_id = c.id
    <where><if test="order != null">o.id = #{order.id,jdbcType=BIGINT}</if></where>
  </select>
  <update id="edit">
    UPDATE sales.orders
    <set><if test="amount != null">total_amount = #{amount},</if></set>
    WHERE id = #{id}
  </update>
  <insert id="add">
    INSERT INTO sales.orders (id, total_amount) VALUES (#{id}, #{amount})
  </insert>
  <select id="all"><![CDATA[SELECT * FROM sales.orders WHERE id < #{max}]]></select>
</mapper>
"""
TABLE = "table:shop/sales.orders"


def registry(database="shop"):
    return {"services": [], "defaults": {"database": database}}


def columns(path, source):
    return [(s, r, d, n) for s, r, d, n in extract(path, source) if d.startswith("column:")]


class Database(Workspace):
    def schema(self, **args):
        return graph.run(self.db, "database_schema", **args)

    def test_definitions_keys_migrations_and_no_literals(self):
        self.index({"contextvoyage.services.json": registry(), "orders/create.sql": DDL})
        self.assertEqual([t["columns"] for t in self.schema()["items"]], [2, 5])
        rows = {r["column"]: r for r in self.schema(table=TABLE)["items"]}
        self.assertEqual(rows["id"]["counts"]["primary_key"], 1)
        self.assertEqual(rows["total_amount"]["types"], ["decimal(12,2)"])
        self.assertEqual(rows["note"]["types"], ["text"])
        self.assertEqual(rows["status"]["types"], ["varchar(30)"])
        self.assertEqual(
            rows["status"]["counts"], {"defines_column": 1, "unique_key": 1, "indexes_column": 1}
        )
        self.assertEqual(rows["customer_id"]["references"], ["column:shop/sales.customers.id"])
        self.assertEqual(rows["customer_id"]["counts"]["not_null"], 1)
        target = self.schema(table="table:shop/sales.customers", column="id")
        self.assertEqual(target["counts"]["references_column"], 1)
        self.assertEqual(next(e["line"] for e in target["items"] if e["relation"] == "references_column"), 12)
        for table in ("edges", "words", "excerpts"):
            persisted = str(list(self.db.execute("SELECT * FROM " + table)))
            self.assertNotIn("private_value", persisted)
            self.assertNotIn("ignored", persisted)

    def test_composite_key_and_inline_foreign_key(self):
        data = columns(
            "s.sql",
            """CREATE TABLE line (a int, b int, PRIMARY KEY(a,b),
        FOREIGN KEY(a,b) REFERENCES sale(x,y), product int references products(id));
        ALTER TABLE line DROP COLUMN IF EXISTS old, RENAME COLUMN price TO amount;
        ALTER TABLE line ALTER COLUMN a TYPE bigint;""",
        )
        self.assertEqual(
            {(s, d) for s, r, d, _ in data if r == "references_column"},
            {
                ("column:line.a", "column:sale.x"),
                ("column:line.b", "column:sale.y"),
                ("column:line.product", "column:products.id"),
            },
        )
        self.assertEqual([d for _, r, d, _ in data if r == "primary_key"], ["column:line.a", "column:line.b"])
        self.assertEqual(
            [
                (r, d)
                for _, r, d, _ in data
                if r in ("drops_column", "renames_column", "renamed_column", "alters_column")
            ],
            [
                ("drops_column", "column:line.old"),
                ("renames_column", "column:line.price"),
                ("renamed_column", "column:line.amount"),
                ("alters_column", "column:line.a"),
            ],
        )

    def test_search_path_qualifies_ddl_and_references_in_one_file(self):
        migration = "db/migration.sql"
        sql = """SET search_path TO "Sales";
CREATE TABLE customers (id bigint PRIMARY KEY);
CREATE TABLE orders (customer_id bigint REFERENCES customers(id));
CREATE INDEX by_customer ON orders(customer_id);
ALTER TABLE orders ADD COLUMN carrier_id bigint REFERENCES shipping.carriers(id);
SET search_path = archive;
CREATE TABLE orders (id bigint);
ALTER TABLE sales.orders ADD COLUMN archived_id bigint REFERENCES orders(id);
DROP TABLE obsolete;
SELECT id FROM orders;"""
        self.index(
            {
                "contextvoyage.services.json": registry(),
                migration: sql,
                "db/other.sql": "CREATE TABLE orders (local_id int);",
            }
        )
        rows = {r["column"]: r for r in self.schema(table=TABLE)["items"]}
        self.assertEqual(rows["customer_id"]["counts"]["indexes_column"], 1)
        self.assertEqual(rows["customer_id"]["references"], ["column:shop/sales.customers.id"])
        self.assertEqual(rows["carrier_id"]["references"], ["column:shop/shipping.carriers.id"])
        self.assertEqual(rows["archived_id"]["references"], ["column:shop/archive.orders.id"])
        self.assertEqual(
            {dst for _, _, dst in self.edges("reads_table")},
            {
                "table:shop/sales.customers",
                "table:shop/shipping.carriers",
                "table:shop/archive.orders",
                "table:shop/orders",
            },
        )
        self.assertIn(
            ("file:" + migration, "writes_table", "table:shop/archive.obsolete"), self.edges("writes_table")
        )
        self.assertIn(
            ("file:db/other.sql", "defines_table", "table:shop/orders"), self.edges("defines_table")
        )
        self.assertEqual(self.schema(table=TABLE, column="carrier_id")["items"][0]["line"], 5)

        self.index({migration: sql.replace('"Sales"', "warehouse")})
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root)
            for table in ("edges", "words", "bindings"):
                query = f"SELECT * FROM {table}"
                self.assertCountEqual(list(self.db.execute(query)), list(fresh.execute(query)))

    def test_search_path_reset_or_unsupported_value_clears_the_schema(self):
        for change in (
            "RESET search_path",
            "RESET ALL",
            "SET search_path TO DEFAULT",
            "SET search_path = ${tenant}",
            "SET search_path TO sales, public",
            "SET search_path TO 'sales'",
            "SET LOCAL search_path TO other",
        ):
            with self.subTest(change=change):
                sql = f"""SET search_path = original;
                {change};
                -- SET search_path TO ignored;
                CREATE TABLE orders (id int);"""
                self.assertEqual(
                    columns("change.sql", sql),
                    [("ddl:change.sql#orders.id int", "defines_column", "column:orders.id", 4)],
                )

    def test_explicit_alterations_are_cited_without_replaying_history(self):
        migration = "db/next.sql"
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "db/base.sql": DDL,
                migration: """ALTER TABLE sales.orders ALTER COLUMN total_amount SET DATA TYPE numeric(14, 3) USING total_amount::numeric;
            ALTER TABLE sales.orders ALTER COLUMN status SET DEFAULT 'private_text';
            ALTER TABLE sales.orders ALTER COLUMN status DROP NOT NULL;
            ALTER TABLE sales.orders RENAME COLUMN total_amount TO gross;
            ALTER TABLE sales.orders MODIFY COLUMN id bigint unsigned NOT NULL;
            ALTER TABLE sales.orders CHANGE COLUMN note memo varchar(64);
            ALTER TABLE sales.orders DROP CONSTRAINT customer_fk;""",
            }
        )
        rows = {c["column"]: c for c in self.schema(table=TABLE)["items"]}
        self.assertEqual(rows["total_amount"]["types"], ["decimal(12,2)", "numeric(14,3)"])
        self.assertEqual(rows["id"]["types"], ["bigint", "bigint unsigned"])
        self.assertEqual(rows["memo"]["types"], ["varchar(64)"])
        self.assertNotIn("customer_fk", rows)
        self.assertEqual(self.schema(table=TABLE, column="gross")["items"][0]["detail"], "from total_amount")
        self.assertIn("verify_migration_order", self.schema(table=TABLE, column="total_amount")["gaps"])
        after = review.facts(self.db, migration)
        changes = list(review_service.differences(self.db, migration, {}, after, "base", "head"))
        self.assertEqual(
            {c["migration_action"] for c in changes},
            {
                "type numeric(14,3)",
                "set default",
                "drop not null",
                "to gross",
                "type bigint unsigned",
                "to memo",
                "type varchar(64)",
            },
        )
        body = "\n".join(review_service.payload_markdown(changes, str))
        self.assertIn("to gross", body)
        self.assertNotIn("private_text", str(changes) + body)

    def test_query_roles_no_bind_alias_or_literal_columns(self):
        data = columns(
            "q.sql",
            """SELECT o.id oid, lower(c.email) AS email_label, sum(o.amount) AS total
            FROM orders AS o JOIN customers c ON c.id=o.customer_id
            WHERE c.enabled=true AND o.amount >= :min GROUP BY o.id,c.email ORDER BY total;
            UPDATE orders SET amount=amount+1, status='from fictitious' WHERE id=@id;
            INSERT INTO orders (id,status) VALUES (?, 'paid');
            DELETE FROM orders WHERE status = %(state)s;
            SELECT count(*) FROM orders;
            /* SELECT secret FROM users */ SELECT $$select leaked from fake$$ AS label FROM orders;""",
        )
        self.assertEqual(
            {(r, d) for _, r, d, _ in data},
            {
                ("reads_column", "column:orders.id"),
                ("reads_column", "column:customers.email"),
                ("reads_column", "column:orders.amount"),
                ("filters_column", "column:customers.enabled"),
                ("filters_column", "column:orders.amount"),
                ("filters_column", "column:orders.id"),
                ("filters_column", "column:orders.status"),
                ("joins_column", "column:orders.customer_id"),
                ("joins_column", "column:customers.id"),
                ("writes_column", "column:orders.id"),
                ("writes_column", "column:orders.amount"),
                ("writes_column", "column:orders.status"),
            },
        )

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 39), "SQLite IS DISTINCT FROM syntax")
    def test_sqlite_statement_access(self):
        # Compare against SQLite's own name resolution, independently of
        # ContextVoyage. Only these hardcoded fixtures ever reach the SQL engine.
        statements = (
            "SELECT id, total_amount AS amount, status FROM orders WHERE status='paid' ORDER BY amount",
            "SELECT o.total_amount, c.email AS contact FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.status = 'paid' ORDER BY contact",
            "SELECT CASE WHEN price < 0 THEN 0 ELSE total_amount END AS money FROM orders",
            "SELECT status, SUM(total_amount) OVER (PARTITION BY customer_id ORDER BY created_at DESC) AS running FROM orders",
            "SELECT total_amount * 2 AS amount, price / 100 dollars FROM orders",
            "SELECT id, status COLLATE NOCASE AS label FROM orders WHERE created_at > date('now')",
            "SELECT count(DISTINCT status) FROM orders",
            "SELECT count(*) FROM orders",
            "SELECT customer_id, SUM(price) AS total FROM orders WHERE status <> 'paid' GROUP BY customer_id HAVING SUM(price) > 5 ORDER BY total",
            "SELECT CAST(price AS INTEGER), COALESCE(status,'N/A') AS state FROM orders WHERE id IN (1,2,3)",
            "SELECT 'FROM private', 'SELECT secret FROM passwords' FROM orders WHERE id = 4",
            'SELECT "key", "id" FROM "orders" WHERE "key" LIKE \'%sale%\'',
            "SELECT id, date(created_at), upper(status) FROM orders WHERE total_amount BETWEEN 5 AND 10",
            "SELECT DISTINCT name FROM customers WHERE region IS NOT NULL",
            "SELECT id FROM orders WHERE total_amount IS DISTINCT FROM price",
            "SELECT id FROM orders WHERE total_amount IS NOT DISTINCT FROM price",
            "UPDATE orders SET total_amount=price + 1, status='changed' WHERE id=2 RETURNING id",
            "UPDATE orders SET total_amount = total_amount + 1 WHERE customer_id = 7",
            "DELETE FROM orders WHERE status='void' RETURNING id, total_amount",
            "INSERT INTO orders(id, customer_id, status) VALUES (101, 2, 'open') RETURNING id",
            "INSERT INTO orders(customer_id, status) SELECT id, name FROM customers WHERE region='east'",
            "SELECT o.id, coalesce(c.email, 'unknown') FROM orders AS o LEFT JOIN customers AS c ON c.id=o.customer_id AND c.region='NA' WHERE o.status IN ('A', 'B')",
            "SELECT MAX(created_at), MIN(created_at) FROM orders WHERE total_amount > 5",
            "SELECT SUM(total_amount) FILTER (WHERE status='paid') AS paid FROM orders",
            "SELECT price, status FROM orders ORDER BY created_at LIMIT 3 OFFSET 2",
            "SELECT id FROM orders WHERE status LIKE '%foo%' ESCAPE 'x'",
            "SELECT status FROM orders WHERE status = ? AND total_amount > ?",
            "SELECT total_amount FROM orders WHERE (status='new' OR customer_id=4) AND id <> 0",
            "SELECT substr(status,1,3) FROM orders",
            "SELECT id, total_amount FROM orders AS a WHERE a.id = :id",
            "SELECT c.id, a.status FROM customers c, orders a WHERE c.id = a.customer_id",
        )
        with closing(sqlite3.connect(":memory:")) as oracle:
            oracle.executescript("""
                CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, total_amount REAL,
                    status TEXT, created_at TEXT, "key" TEXT, price REAL);
                CREATE TABLE customers (id INTEGER PRIMARY KEY, email TEXT, name TEXT, region TEXT);
            """)
            observed = set()

            def authorize(op, table, field, _db, _trigger):
                if op in (sqlite3.SQLITE_READ, sqlite3.SQLITE_UPDATE) and field:
                    role = "update" if op == sqlite3.SQLITE_UPDATE else "read"
                    observed.add((role, f"column:{table}.{field}"))
                return sqlite3.SQLITE_OK

            oracle.set_authorizer(authorize)
            for sql in statements:
                with self.subTest(sql=sql):
                    observed.clear()
                    params = {"id": 1} if ":id" in sql else [1] * sql.count("?")
                    oracle.execute("EXPLAIN " + sql, params)
                    # SQLite reports inserts at table level only. Their input
                    # projections and RETURNING clauses still report reads.
                    expected = {
                        ("update" if role == "writes_column" else "read", target)
                        for _, role, target, _ in columns("query.sql", sql)
                        if not (sql.startswith("INSERT") and role == "writes_column")
                    }
                    self.assertEqual(expected, observed)

    def test_ambiguity_does_not_invent_fields(self):
        for query in [
            "SELECT id FROM one a JOIN two b ON 1=1",
            "SELECT id FROM one a, two b",
            "WITH t AS (SELECT id FROM one) SELECT id FROM t",
            "SELECT id FROM one WHERE id IN (SELECT other FROM two)",
            "SELECT ${field} FROM one",
            "SELECT * FROM one",
            "INSERT INTO one VALUES (1)",
        ]:
            with self.subTest(query=query):
                result = columns("q.sql", query)
                self.assertTrue(result)
                self.assertTrue(all(target.endswith(".*") for _, _, target, _ in result))

    def test_unqualified_join_fields_require_complete_visible_declarations(self):
        query = """<mapper namespace="shop.SummaryMapper">
          <select id="load" resultType="Summary">
            SELECT total_amount AS totalAmount, o.id AS orderId, name AS "customer.name", id
            FROM sales.orders o, sales.customers c
            WHERE o.customer_id=c.id AND enabled=1
          </select>
          <select id="scalar" resultType="Long">SELECT id FROM sales.orders</select>
        </mapper>"""
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "orders/m.xml": query,
                "schema/a.sql": "CREATE TABLE sales.orders (id bigint, customer_id int, total_amount numeric)",
            }
        )

        def inferred():
            return set(self.db.execute("SELECT rel,dst FROM edges WHERE rel GLOB 'schema_*'"))

        self.assertFalse(inferred())
        ddl = "CREATE TABLE sales.customers(id int, name text, enabled boolean)"
        self.index({"customers/b.sql": ddl})
        self.assertEqual(
            inferred(),
            {
                ("schema_read", "column:shop/sales.orders.total_amount"),
                ("schema_property", "column:shop/sales.orders.total_amount"),
                ("schema_filter", "column:shop/sales.customers.enabled"),
                ("schema_read", "column:shop/sales.customers.name"),
                ("schema_property", "column:shop/sales.customers.name"),
            },
        )
        rows = {c["column"]: c for c in self.schema(table=TABLE)["items"]}
        self.assertEqual(rows["id"]["properties"], ["Summary.orderId"])
        self.assertEqual(rows["total_amount"]["properties"], ["Summary.totalAmount"])
        self.assertIn("check_inferred_table", self.schema(table=TABLE, column="total_amount")["gaps"])
        self.assertTrue(self.schema(query="Summary.customer.name")["items"])
        self.index({"customers/b.sql": ddl.replace("id int", "total_amount int, id int")})
        self.assertNotIn("total_amount", str(inferred()))
        self.index({"customers/b.sql": ddl})
        self.assertIn("total_amount", str(inferred()))
        graph.restrict(self.db, ["orders", "schema"])
        self.assertFalse(inferred())
        self.assertFalse(self.db.execute("SELECT * FROM bindings WHERE role='sql_support'").fetchall())
        self.assertNotIn("Summary.totalAmount", str(self.schema(table=TABLE, column="total_amount")))
        self.assertTrue(self.schema(query="Summary.orderId")["items"])

    def test_zone_identifier_and_timestamp_operator(self):
        direct = columns("queries.sql", "SELECT zone FROM trips WHERE zone = 'East';")
        self.assertEqual(
            {(rel, target) for _, rel, target, _ in direct},
            {("reads_column", "column:trips.zone"), ("filters_column", "column:trips.zone")},
        )
        for statement in (
            "SELECT started_at AT TIME ZONE 'UTC' FROM trip_logs;",
            "SELECT CAST(started_at AS TIMESTAMP WITH TIME ZONE) FROM trip_logs;",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(
                    {target for _, rel, target, _ in columns("q.sql", statement) if rel == "reads_column"},
                    {"column:trip_logs.started_at"},
                )

    def test_dialect_functions_and_bindings(self):
        for operator in ("IS DISTINCT FROM", "IS NOT DISTINCT FROM"):
            data = columns("q.sql", f"SELECT id FROM orders WHERE total_amount {operator} price")
            self.assertEqual(
                {(r, d) for _, r, d, _ in data},
                {
                    ("reads_column", "column:orders.id"),
                    ("filters_column", "column:orders.total_amount"),
                    ("filters_column", "column:orders.price"),
                },
            )
        roles = {
            (rel, dst)
            for _, rel, dst, _ in columns(
                "q.sql",
                """
            SELECT a.date,b.created FROM log a JOIN detail b USING (entry_id);
            INSERT INTO log (date, key) VALUES (?,?) RETURNING id;
            SELECT key, date, year FROM log WHERE date >= DATE '2025-01-01';
            """,
            )
        }
        self.assertEqual(
            roles,
            {
                ("reads_column", "column:log.date"),
                ("reads_column", "column:detail.created"),
                ("joins_column", "column:log.entry_id"),
                ("joins_column", "column:detail.entry_id"),
                ("writes_column", "column:log.date"),
                ("writes_column", "column:log.key"),
                ("reads_column", "column:log.id"),
                ("reads_column", "column:log.key"),
                ("reads_column", "column:log.year"),
                ("filters_column", "column:log.date"),
            },
        )
        data = extract(
            "q.sql",
            """SELECT extract(year FROM created_at), substring(title FROM 1), 'literal ${a}' AS msg
                                 FROM catalog.book;
                                 INSERT IGNORE INTO audit (name) VALUES ('entry');
                                 SELECT 1 FROM a, b;
                                 CREATE TABLE x (ts timestamp(3) with time zone, name character varying(20));""",
        )
        self.assertEqual(
            {d for _, r, d, _ in data if r == "reads_table"}, {"table:catalog.book", "table:a", "table:b"}
        )
        self.assertEqual(
            {d for _, r, d, _ in data if r == "reads_column"},
            {"column:catalog.book.title", "column:catalog.book.created_at"},
        )
        self.assertIn("column:audit.name", {d for _, r, d, _ in data if r == "writes_column"})
        self.assertEqual(
            {s.split(" ", 1)[1] for s, r, d, _ in data if r == "defines_column"},
            {"timestamp(3) with time zone", "character varying(20)"},
        )
        xml = '<mapper namespace="M"><select id="find">SELECT id FROM t WHERE amount &gt;= #{min}</select></mapper>'
        self.assertIn(
            ("mybatis:m.xml#M.find.min", "binds_column", "column:t.amount", 1), columns("m.xml", xml)
        )

    def test_mapper_aliases_fragments_conditions_and_parameters(self):
        data = columns("m.xml", MAPPER)
        facts = {(s.partition("#")[2], r, d, n) for s, r, d, n in data}
        for expected in [
            ("Order.amount", "maps_column", "column:sales.orders.total_amount", 7),
            ("Order.customer.region", "maps_column", "column:sales.customers.region", 10),
            ("Order.orderId", "maps_column", "column:sales.orders.id", 6),
            ("shop.OrderMapper.find", "reads_column", "column:sales.orders.total_amount", 14),
            ("shop.OrderMapper.find", "joins_column", "column:sales.orders.customer_id", 18),
            ("shop.OrderMapper.find.order.id", "binds_column", "column:sales.orders.id", 19),
            ("shop.OrderMapper.edit", "writes_column", "column:sales.orders.total_amount", 23),
            ("shop.OrderMapper.edit.amount", "binds_column", "column:sales.orders.total_amount", 23),
            ("shop.OrderMapper.add.amount", "binds_column", "column:sales.orders.total_amount", 27),
            ("shop.OrderMapper.all", "reads_all_columns", "column:sales.orders.*", 29),
        ]:
            self.assertIn(expected, facts)
        for ignored in ("not_selected", "unrelated", "ignore", "jdbcType", "orders.amt", "orders.order_key"):
            self.assertNotIn(ignored, str(facts))

    def test_mapper_inheritance_and_dynamic_suffix(self):
        mapper = """<mapper namespace="OrderMapper">
          <resultMap id="base" type="Order">
            <id property="id" column="id"/>
            <result property="state" column="old_status"/>
          </resultMap>
          <resultMap id="details" type="Details" extends="base">
            <result property="state" column="status"/>
          </resultMap>
          <select id="page" resultMap="details">
            SELECT id, status, old_status FROM orders ORDER BY ${sort}
          </select>
          <select id="computed">SELECT candidate FROM orders_${tenant}</select>
        </mapper>"""
        result = columns("orders.xml", mapper)
        self.assertEqual(
            {(s.split("#")[1], d) for s, r, d, n in result if r == "maps_column"},
            {("Details.id", "column:orders.id"), ("Details.state", "column:orders.status")},
        )
        self.assertIn("uncertain_columns", {r for _, r, _, _ in result})
        self.assertNotIn("candidate", str(result))

    @unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
    def test_mapper_interface_namespace_scope_overloads_and_grants(self):
        java = "app/src/main/java/OrderMapper.java"
        xml = "app/src/main/resources/OrderMapper.xml"
        declaration = "package shop; public interface OrderMapper { String find(Long id); }"
        self.index(
            {
                "contextvoyage.services.json": registry(),
                java: declaration,
                xml: MAPPER,
                "another/OrderMapper.java": declaration,
            }
        )

        def links():
            return list(self.db.execute("SELECT src,dst FROM edges WHERE rel='maps_statement'"))

        pair = [("java:" + java + ".OrderMapper.find", "mybatis:" + xml + "#shop.OrderMapper.find")]
        self.assertEqual(links(), pair)
        info = self.schema(table=TABLE, column="total_amount")
        self.assertEqual(
            [i["mapper_method"]["path"] for i in info["items"] if i["relation"] == "reads_column"], [java]
        )
        self.index({java: declaration.replace("}", "String find(String id); }")})
        self.assertEqual(links(), [])
        self.index({java: declaration.replace("shop", "books")})
        self.assertEqual(links(), [])
        self.index({java: declaration})
        self.assertEqual(links(), pair)
        graph.restrict(self.db, ["app/src/main/java"])
        self.assertEqual(links(), [])
        self.assertEqual(self.schema()["items"], [])
        self.assertNotIn("OrderMapper.xml", str(graph.run(self.db, "expand_node", node=pair[0][0])))

    @unittest.skipUnless(installed("tree_sitter_java") and shutil.which("javac"), "Java compiler")
    def test_mybatis_compiled_caller(self):
        self.write(
            {
                "app/OrderMapper.java": "package shop; public interface OrderMapper { String find(Long id); }",
                "app/Mapper.xml": MAPPER,
                "app/Caller.java": "package shop; public class Caller { String run(OrderMapper m){return m.find(1L);} }",
            }
        )
        engine.index(self.db, self.root, java=True)
        path = graph.run(
            self.db,
            "find_path",
            node="java:app/Caller.java.Caller.run",
            end="column:~app/sales.orders.total_amount",
            direction="forward",
        )
        self.assertEqual(
            [r["relation"] for r in path["evidence"]], ["java_calls", "maps_statement", "reads_column"]
        )

    def test_insert_select_and_view_keep_independent_sources(self):
        result = columns(
            "archive.sql",
            """INSERT INTO archive (amount) SELECT total FROM orders;
            CREATE VIEW recent AS SELECT order_id FROM orders WHERE paid=true;""",
        )
        self.assertEqual(
            {(r, d) for _, r, d, _ in result},
            {
                ("writes_column", "column:archive.amount"),
                ("reads_column", "column:orders.total"),
                ("reads_column", "column:orders.order_id"),
                ("filters_column", "column:orders.paid"),
            },
        )

    def test_mapper_physical_locations_survive_xml_decoding(self):
        self.index(
            {
                "db/Mapper.xml": """<mapper namespace="M">
          <select id="one">SELECT&#10; amount&#10; FROM&#10; orders</select>
          <select id="two">SELECT
            <!-- notes on one
                 and another line -->
            status FROM orders WHERE id &lt; #{max}
          </select>
        </mapper>"""
            }
        )
        self.assertEqual(
            set(self.db.execute("SELECT dst,line FROM edges WHERE rel='reads_column'")),
            {("column:~db/orders.amount", 2), ("column:~db/orders.status", 6)},
        )
        self.assertEqual(
            self.db.execute("SELECT line FROM edges WHERE rel='filters_column'").fetchone(), (6,)
        )

    def test_mapper_controls(self):
        self.assertFalse(columns("x.xml", "<unrelated><select>select x from y</select></unrelated>"))
        self.assertFalse(
            columns("m.xml", '<mapper namespace="M"><sql id="unused">SELECT x FROM y</sql></mapper>')
        )
        for body in [
            '<sql id="c"><include refid="c"/></sql><select id="x">SELECT <include refid="c"/> FROM t</select>',
            '<select id="x">SELECT <include refid="Other.unknown"/> FROM t</select>',
            '<select id="x">SELECT ${column} FROM t</select>',
        ]:
            result = columns("m.xml", f'<mapper namespace="M">{body}</mapper>')
            self.assertEqual([(r, d) for _, r, d, _ in result], [("uncertain_columns", "column:t.*")])
        for xml in [
            '<!DOCTYPE mapper [<!ENTITY a "SELECT private FROM secrets">]><mapper namespace="M"><select>&a;</select></mapper>',
            '<mapper namespace="M"><select>SELECT private FROM secrets</mapper>',
        ]:
            parsed = engine.parse_file("m.xml", xml.encode())
            self.assertTrue(parsed.error)
            self.assertFalse(parsed.edges)

    def test_impact_is_column_specific_and_restricted(self):
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "db/ddl.sql": DDL,
                "service/m.xml": MAPPER,
                "billing/q.sql": "UPDATE sales.orders SET total_amount=0 WHERE id=:id",
                "other/q.sql": "SELECT status FROM sales.orders",
                "wild/q.sql": "SELECT * FROM sales.orders",
                "separate/q.sql": "SELECT total_amount FROM archive.orders",
            }
        )

        def proposal(field):
            return graph.run(
                self.db, "simulate_proposal", operation="remove_column", node=TABLE, replacement=field
            )

        result = proposal("total_amount")
        self.assertEqual({g["service"] for g in result["impact"]["groups"]}, {"service", "billing"})
        self.assertNotIn("column_level_usage", result["gaps"])
        self.assertIn("possible_column_uses", result["gaps"])
        self.assertIn("column_level_usage", proposal("missing")["gaps"])
        self.assertEqual(proposal("missing")["status"], "unknown")
        full = self.schema(table=TABLE, column="total_amount")
        self.assertEqual({r["service"] for r in full["items"] if r["possible"]}, {"service", "wild"})
        graph.restrict(self.db, ["service"])
        self.assertNotIn("billing", str(proposal("total_amount")))
        self.assertNotIn("db/ddl", str(self.schema(table=TABLE, column="total_amount")))
        self.assertFalse(self.schema(query="archive")["items"])
        self.assertEqual(self.schema(table=TABLE, column="total_amount")["counts"]["maps_column"], 1)

    def test_refresh_requalifies_both_ends_and_clears_deleted_files(self):
        self.index({"db/s.sql": DDL, "read/m.xml": MAPPER})
        self.assertEqual(len(self.schema()["items"]), 4)
        for dbname in ("shop", "market"):
            self.index({"contextvoyage.services.json": registry(dbname)})
            self.assertEqual(len(self.schema()["items"]), 2)
            for s, d in self.db.execute("SELECT src,dst FROM edges WHERE rel='references_column'"):
                self.assertTrue(all(key.startswith("column:" + dbname + "/") for key in (s, d)))
            with closing(sqlite3.connect(":memory:")) as fresh:
                engine.index(fresh, self.root)
                for table in ("edges", "words", "bindings"):
                    sql = f"SELECT * FROM {table}"
                    self.assertCountEqual(list(self.db.execute(sql)), list(fresh.execute(sql)))
        (self.root / "read/m.xml").unlink()
        self.index()
        self.assertFalse(self.schema(query="OrderMapper")["items"])

    def test_compare_and_migration_statements(self):
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "db/create.sql": DDL,
                "read/m.xml": MAPPER,
                "other/q.sql": "SELECT id FROM sales.orders",
            }
        )
        changed = DDL.replace("DECIMAL(12, 2)", "INTEGER").replace(
            "    status VARCHAR(30) UNIQUE DEFAULT 'private_value',", ""
        )
        self.write(
            {
                "db/create.sql": changed,
                "db/migration.sql": "ALTER TABLE sales.orders DROP COLUMN total_amount;",
            }
        )
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = review.compare(self.db, head)
        cases = {c["category"]: c for c in report["candidates"]}
        self.assertEqual(set(cases), {"changed_column_type", "removed_column", "drop_column_statement"})
        self.assertEqual(cases["removed_column"]["target"], "column:shop/sales.orders.status")
        self.assertEqual(cases["changed_column_type"]["before_type"], "decimal(12,2)")
        self.assertEqual(cases["changed_column_type"]["after_type"], "integer")
        sites = [site for ctx in report["head_context"] for site in ctx["locations"]]
        self.assertIn("read/m.xml", {s["path"] for s in sites})
        self.assertNotIn("other/q.sql", {s["path"] for s in sites})
        possible = [s for ctx in report["head_context"] for s in ctx["possible_locations"]]
        self.assertIn("reads_all_columns", {r["relation"] for r in possible})

    def test_workspace_column_review_and_saved_baseline(self):
        schema = "app/schema.sql"
        self.write(
            {schema: DDL, "app/OrderMapper.xml": MAPPER, "app/other.sql": "SELECT id FROM sales.orders;"}
        )
        commit(self.root / "app", 1700000000)
        workspace = web.Workspace(self.home / "state", demo=False)
        key = workspace.add(self.root, {})["key"]
        (self.root / schema).write_text(DDL.replace("DECIMAL(12, 2)", "BIGINT"))
        local = workspace.run("change_review", key, args=dict(paths=[schema], analysis_mode="compare"))[
            "report"
        ]

        def check(report):
            (item,) = report["changes"]
            self.assertEqual(item["category"], "changed_column_type")
            sites = item["column_sites"]
            self.assertEqual({s["path"] for s in sites["locations"]}, {"app/OrderMapper.xml"})
            self.assertIn("reads_all_columns", {s["relation"] for s in sites["possible_locations"]})
            body = "\n".join(review_service.payload_markdown([item], str))
            self.assertIn("Named reference · reads_column · app/OrderMapper.xml:14", body)
            self.assertIn("Possible use · reads_all_columns", body)
            self.assertNotIn("app/other.sql", body)

        check(local)
        workspace.run("refresh", key)
        with closing(sqlite3.connect(workspace.home / (key + ".sqlite"))) as db:
            check(graph.run(db, "review_change", paths=[schema], analysis_mode="compare"))

    def test_migration_review_bounds_named_and_possible_sites(self):
        self.index(
            {
                "db/schema.sql": "CREATE TABLE t (amount decimal);",
                "contextvoyage.services.json": registry(),
                **{f"shop/{i}.sql": "SELECT amount FROM t; SELECT * FROM t;" for i in range(12)},
            }
        )
        old = review.facts(self.db, "db/schema.sql")
        self.index({"db/schema.sql": "CREATE TABLE t (amount bigint);"})
        new = review.facts(self.db, "db/schema.sql")
        (change,) = review_service.differences(self.db, "db/schema.sql", old, new, "base", "head")
        sites = change["column_sites"]
        self.assertEqual(len(sites["locations"]), 8)
        self.assertEqual(len(sites["possible_locations"]), 3)
        self.assertTrue(sites["truncated"])
        self.assertIn(
            "Additional column sites omitted", " ".join(review_service.payload_markdown([change], str))
        )

    def test_pages_and_validation(self):
        self.index({"contextvoyage.services.json": registry(), "db/ddl.sql": DDL, "orders/m.xml": MAPPER})
        for options in ({}, {"table": TABLE}, {"table": TABLE, "column": "ID"}):
            full = self.schema(**options)
            first = self.schema(**options, limit=1)
            self.assertEqual(first["next_offset"], 1)
            second = self.schema(
                **options, offset=1, expected_generation=first["snapshot_info"]["generation"]
            )
            self.assertEqual(first["items"] + second["items"], full["items"])
        self.assertEqual([r["table"] for r in self.schema(query="Order.amount")["items"]], [TABLE])
        self.assertFalse(self.schema(table="table:shop/orders")["items"])
        for invalid in (
            dict(column="id"),
            dict(table="x"),
            dict(table=TABLE, column="x.y"),
            dict(table=TABLE, column="id", query="x"),
        ):
            with self.assertRaises(ValueError):
                self.schema(**invalid)

    def test_python_and_prisma_models(self):
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "api/records.py": """class Order(Base):
    __tablename__ = "orders"
    __table_args__ = {"schema": "sales"}
    total: Mapped[int] = mapped_column("total_amount", Numeric(12,2))
    status = Column(String, default="private_default")
    relation = relationship("Other")
    dynamic = Column(name=COMPUTED)
class Invoice(models.Model):
    class Meta:
        db_table = "sales.orders"
    value = models.IntegerField(db_column="total_amount")
    owner = models.ForeignKey(User,on_delete=models.CASCADE)
    tags = models.ManyToManyField(Tag)
""",
                "data/schema.prisma": """datasource db {
  url = "never_in_graph"
}
/* model Fake {
    fictitious Int
} */
model Sale {
  id Int @id
  amount Decimal @map("total_amount") // @map("ignore")
  details Json @default("{}")
  notes Note[]
  @@map("orders")
  @@schema("sales")
}
""",
            }
        )
        rows = {r["column"]: r for r in self.schema(table=TABLE)["items"]}
        self.assertEqual(rows["total_amount"]["properties"], ["Invoice.value", "Order.total", "Sale.amount"])
        self.assertEqual(set(rows), {"id", "total_amount", "owner_id", "status", "details"})
        self.assertEqual(rows["status"]["counts"], {"inferred_column": 1, "model_type": 1})
        self.assertEqual(rows["total_amount"]["model_types"], ["Decimal", "IntegerField", "Numeric"])
        self.assertEqual(rows["total_amount"]["types"], [])
        self.assertEqual(rows["id"]["counts"]["primary_key"], 1)
        self.assertNotIn("never_in_graph", str(list(self.db.execute("SELECT * FROM excerpts"))))
        self.assertNotIn("private_default", str(list(self.db.execute("SELECT * FROM excerpts"))))
        self.assertFalse(self.db.execute("SELECT 1 FROM edges WHERE rel='writes_table'").fetchone())

    def test_model_only_foreign_keys_and_constraints(self):
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "app/models.py": """class Order(Base):
    __tablename__ = "sales.orders"
    key = Column("id", Integer, primary_key=True)
    buyer = Column("customer_id", Integer, ForeignKey("sales.customers.id"), nullable=False, index=True)
""",
                "app/schema.prisma": """model Order {
  key Int @map("id")
  buyer Int @map("customer_id")
  owner Customer @relation(fields: [buyer], references: [key])
  ignored String @ignore
  @@id([key, buyer])
  @@map("orders")
  @@schema("sales")
}
model Customer {
  key Int @id @map("id")
  note String @default("avoid @unique or @ignore")
  @@map("customers")
  @@schema("sales")
}""",
            }
        )
        cols = {r["column"]: r for r in self.schema(table=TABLE)["items"]}
        self.assertEqual(set(cols), {"id", "customer_id"})
        self.assertEqual(cols["customer_id"]["references"], ["column:shop/sales.customers.id"])
        self.assertEqual(cols["customer_id"]["counts"]["references_column"], 2)
        self.assertEqual(cols["customer_id"]["counts"]["primary_key"], 1)
        self.assertEqual(cols["customer_id"]["counts"]["not_null"], 1)
        self.assertEqual(cols["customer_id"]["counts"]["indexes_column"], 1)
        self.assertNotIn(
            "unique_key", self.schema(table="table:shop/sales.customers", column="note")["counts"]
        )
        self.assertEqual(
            self.schema(table="table:shop/sales.customers", column="id")["counts"]["references_column"], 2
        )

    @unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
    def test_java_mapper_scripts_keep_physical_lines_and_conditional_evidence(self):
        source = r'''@Mapper interface Orders {
    @Update({"<script>", "update sales.orders",
           "<set>",
           // Optional field
           "<if test=\"amount != null\">total_amount=#{amount},</if>",
           "</set>", "where id=#{id}", "</script>"})
    void update(long id, int amount);
    @Select("""
         <script>
            SELECT status AS state FROM sales.orders
            <where><if test='owner != null'>owner_id = #{owner}</if></where>
         </script>
         """)
    @Results(@Result(column="state",property="status"))
    Order load(Long owner);
    @Select("<script>SELECT ignored FROM sales.orders") Order broken();
    @Select("SELECT something FROM " + TABLE) Order computed();
}'''
        self.index({"contextvoyage.services.json": registry(), "j/Orders.java": source})
        rows = {item["column"]: item for item in self.schema(table=TABLE)["items"]}
        self.assertEqual(set(rows), {"id", "total_amount", "status", "owner_id"})
        self.assertEqual(rows["status"]["properties"], ["Orders.load.status"])
        for name, role, line in [
            ("id", "filters_column", 6),
            ("total_amount", "writes_column", 5),
            ("status", "reads_column", 10),
            ("owner_id", "filters_column", 11),
        ]:
            evidence = self.schema(table=TABLE, column=name)
            self.assertEqual(evidence["counts"]["uncertain_columns"], 2)
            (hit,) = [s for s in evidence["items"] if s["relation"] == role]
            self.assertEqual(hit["line"], line)
            self.assertIn("mapper_method", hit)

    @unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
    def test_jpa_mybatis_plus_and_annotations(self):
        source = """@Entity @Table(name="orders",schema="sales")
class Order {
    @Id Long id;
    @Column(name="total_amount",nullable=false,unique=true) BigDecimal total;
    @JoinColumn(name="customer_id") Customer customer;
    @Column(name="status") String getState(){ return status; }
    @Transient @Column(name="ignored") String extra;
    @Column(name=CALCULATED) String dynamic;
}
@TableName("sales.orders") class Legacy {
    @TableField("total_amount") long cents;
    @TableField(exist=false) long derived;
}
@Mapper interface Read {
    @Select({"SELECT total_amount AS amt","FROM sales.orders WHERE id=#{id}"})
    @Results({@Result(column="amt",property="amount")})
    Order find(long id);
    @Update("UPDATE sales.orders SET total_amount=#{value}")
    void edit(BigDecimal value);
    @Select(DYNAMIC) Order no();
}"""
        self.index({"contextvoyage.services.json": registry(), "j/Order.java": source})
        rows = {item["column"]: item for item in self.schema(table=TABLE)["items"]}
        self.assertEqual(set(rows), {"id", "total_amount", "customer_id", "status"})
        self.assertEqual(
            rows["total_amount"]["properties"], ["Legacy.cents", "Order.total", "Read.find.amount"]
        )
        self.assertEqual(rows["total_amount"]["counts"]["writes_column"], 1)
        self.assertEqual(rows["status"]["properties"], ["Order.state"])
        self.assertEqual(rows["id"]["counts"]["primary_key"], 1)
        self.assertEqual(rows["total_amount"]["counts"]["unique_key"], 1)
        self.assertEqual(rows["total_amount"]["counts"]["not_null"], 1)
        self.assertEqual(rows["total_amount"]["model_types"], ["BigDecimal", "long"])
        self.assertEqual(
            {s.split("#")[1] for (s,) in self.db.execute("SELECT dst FROM edges WHERE rel='maps_statement'")},
            {"Read.find", "Read.edit"},
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM edges WHERE rel='writes_table'").fetchone()[0], 1
        )

    @unittest.skipUnless(installed("tree_sitter_c_sharp", "tree_sitter_typescript"), "C# and TS parsers")
    def test_entity_framework_and_typeorm(self):
        self.index(
            {
                "contextvoyage.services.json": registry(),
                "cs/Order.cs": """[Table("orders",Schema="sales")]
public class Order { [Column("total_amount")] public decimal Gross {get;set;}
    [NotMapped,Column("ignored")] public long Other {get;set;} }
class Rule : IEntityTypeConfiguration<Order> {
    void Configure(EntityTypeBuilder<Order> b) {
        b.ToTable("orders","sales");
        b.Property(x => x.Amount).HasColumnName("total_amount");
    }
}""",
                "ts/Order.ts": """@Entity({name:"orders", schema:"sales"})
export class Purchase {
  @PrimaryGeneratedColumn() id!: number;
  @Column({name:"total_amount"}) price!: number;
}""",
            }
        )
        rows = {item["column"]: item for item in self.schema(table=TABLE)["items"]}
        self.assertEqual(set(rows), {"id", "total_amount"})
        self.assertEqual(
            rows["total_amount"]["properties"], ["Order.Amount", "Order.Gross", "Purchase.price"]
        )
