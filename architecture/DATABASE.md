# Database schema and column impact

Before changing a column, find its definition, the queries that depend on it, and the names developers use for it in code. ContextVoyage reads the selected source files offline. It never connects to your application database, runs a migration, evaluates mapper expressions or imports a model class.

After [upgrading](../GUIDE.md#upgrade-contextvoyage), refresh all selected repositories together. In `SELECT zone FROM trips WHERE zone = 'East'` the projection and predicate both refer to `trips.zone`. Timestamp expressions such as `started_at AT TIME ZONE 'UTC'` do not add a column called `zone`.

## Try the dashboard

Open **Explore → Database** in Teams or Enterprise, or [try the read-only Commerce demo](https://linson007.github.io/contextvoyage/dashboard.html?view=database). Search for `OrderSummary.totalAmount`, choose `sales.orders`, then select `total_amount`. The definition is a decimal. The MyBatis result label is `amount`, the DTO property is `totalAmount` and the Python property is `total`. A second mapper statement writes the column. A wildcard export appears separately under **Possible uses**.

[![Column impact with SQL, MyBatis, Python and wildcard citations](database.png)](database.png)

Choose a file and line to check the evidence. Source availability depends on what the index retains. Choose **Affected services** to trace named dependencies across the workspace, or **View graph links** to inspect incoming and outgoing links. Use **All tables** to change scope. Select `customer_id` and follow the link to `sales.customers.id` to inspect a foreign key in either direction. The team selector filters the files supplying the evidence. Only folder grants restrict access.

## Reproduce a review locally

From a ContextVoyage checkout with Python 3.9+ and SQLite, run this example in a shell. The two folders deliberately share a database called `shop`. All inputs are synthetic and the index stays outside the source folder.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/src/db" "$trial/src/orders"
db="$trial/graph.sqlite"
cat > "$trial/src/contextvoyage.services.json" <<'JSON'
{"services": [], "defaults": {"database": "shop"}}
JSON
cat > "$trial/src/db/schema.sql" <<'SQL'
SET search_path TO sales;
CREATE TABLE orders (
    id BIGINT PRIMARY KEY,
    total_amount DECIMAL(12,2) NOT NULL,
    status VARCHAR(24)
);
SQL
cat > "$trial/src/orders/OrderMapper.xml" <<'XML'
<mapper namespace="shop.OrderMapper">
  <resultMap id="summary" type="OrderSummary">
    <result column="amount" property="totalAmount"/>
  </resultMap>
  <sql id="fields">o.id, o.total_amount AS amount</sql>
  <select id="find" resultMap="summary">
    SELECT <include refid="fields"/> FROM sales.orders o WHERE o.id = #{id}
  </select>
  <update id="adjust">
    UPDATE sales.orders SET total_amount = #{totalAmount} WHERE id = #{id}
  </update>
  <select id="export">SELECT * FROM sales.orders</select>
  <select id="status">SELECT status FROM sales.orders</select>
</mapper>
XML
python3 -m contextvoyage --db "$db" index "$trial/src" --code
python3 -m contextvoyage --db "$db" database_schema --query OrderSummary.totalAmount
python3 -m contextvoyage --db "$db" database_schema --table table:shop/sales.orders
python3 -m contextvoyage --db "$db" database_schema --table table:shop/sales.orders --column total_amount
python3 -m contextvoyage --db "$db" simulate_proposal remove_column table:shop/sales.orders --replacement total_amount
python3 -m contextvoyage --db "$db" impact_summary --node column:shop/sales.orders.total_amount
```

The first line of `db/schema.sql` puts the declaration in `sales`, so the bare `orders` table matches the mapper's `sales.orders`. Check line 4 for the type. In `orders/OrderMapper.xml`, line 3 maps the result, line 5 supplies the projection and line 10 writes the value. Line 12 is a possible use. The status-only statement on line 13 belongs to the table review and contributes no named use of `total_amount`. The XML alone works with the core install. Omit `--code` to avoid retaining searchable source.

## Choose the right scope

- **Database** defaults to the service root. For example, `table:~orders/sales.orders` belongs to the Orders folder in the Commerce workspace. Two services with the same table name stay separate until you declare the same `database` in their [service registry](ENTERPRISE.md). Prefer per-service values when a workspace spans databases. A registry default applies throughout its folder unless overridden.
- **Table** retains an explicit schema prefix. A [file-local search path](#sql-coverage) can qualify bare table names in DDL. Otherwise `sales.orders`, `archive.orders` and `orders` remain distinct. The index lowercases simple identifiers, including quoted names, backticks and brackets. Verify case-sensitive names separately.
- **Column** uses the table identity plus the field name. Start with a returned table ID and use an unqualified column name in the detail request. Use the returned `column:` identifier with `impact_summary`, `references` or `find_path`. A column search can start at a property, file, statement, service or SQL identifier.

## Read CLI and MCP evidence

The full read-only MCP profile exposes `database_schema`. The CLI uses the same inputs. With a saved workspace use `contextvoyage database_schema --workspace shop`. For MCP, start with `{}`, then pass `{"table":"table:shop/sales.orders"}` and finally `{"table":"table:shop/sales.orders","column":"total_amount"}`.

| Result | How to use it |
| --- | --- |
| Table list | Compare the database, service names, number of distinct named columns and relation counts. A table may have uses without DDL. |
| Column list | Check types, key membership, mapped properties and foreign key endpoints. Table citations show up to 12 sites. Column summaries sample up to 10 values per list and set `sampled` if a list is longer. Service samples include up to 20 names. |
| Column evidence | Verify the path, line, file digest, service and owners. `exact` counts facts naming this field, including declarations and inferred mappings. Multiple facts can share a line. Inspect `relation` and `provenance` before describing a use. `possible` counts table-wide warnings. |
| Removal simulation | Set `operation` to `remove_column`, `node` to the table ID and `replacement` to the current column name. `impact` follows the column through the dependency graph. `details.column_impact` contains the first evidence page. `details.table_references` gives the broader table context. |

Use `query` on lists only. Each page accepts `limit` from 1 to 200. Pass `next_offset` as the next `offset` and pin `snapshot_info.generation` with `expected_generation`. Restart on a generation mismatch. Inspect `gaps`, parse errors, excluded repositories and stale revisions. An unknown column or incomplete coverage cannot clear a migration.

### SQL coverage

[SQL column definitions and constraints](https://www.postgresql.org/docs/current/sql-createtable.html) can name several fields together. ContextVoyage records membership in primary, unique and foreign keys, explicit `NOT NULL`, common types and precision, simple indexes, and paired foreign key columns when both sides have equal length. Membership in a composite unique key does not imply that each member is unique by itself.

The SQL reader recognizes literal `CREATE TABLE`, common [`ALTER TABLE` actions](https://www.postgresql.org/docs/current/sql-altertable.html), simple `CREATE INDEX`, and reads from view queries. It records both sides of a column rename. The `types` list can include the original type and types from `ALTER COLUMN … TYPE`, `MODIFY` or `CHANGE`. Use the source lines to establish migration order. A change to a default records the action without copying the value into the graph.

`SET search_path TO sales` or `SET search_path = sales` supplies one schema for later bare table names in the same file. This covers `CREATE TABLE`, `ALTER TABLE`, `DROP TABLE`, index targets and foreign key references. Explicit prefixes always win. For example, after that setting, `ALTER TABLE orders ADD customer_id bigint REFERENCES crm.customers(id)` links `sales.orders.customer_id` to `crm.customers.id`.

Another simple setting replaces the schema. `RESET search_path`, `RESET ALL`, `DEFAULT`, schema lists, string values, placeholders and transaction-local settings clear the hint. Queries keep the table names written in their own SQL. The reader does not consult server settings, follow synonyms or replay transactions.

Queries can supply projections, filter and join predicates, two-table `JOIN ... USING`, grouping and ordering, explicit insert lists, simple `RETURNING` projections, updates and deletes. An update can both read and write the same field. A row delete can filter on a field without specifically updating it. `COUNT(*)` does not select every column.

- Qualified fields follow table aliases. A bare field in a join can produce an **inferred** use if all participating tables have column declarations and only one declares the field. Ambiguous, incomplete and conditional joins retain uncertainty. Inferred matches depend on the available migration files.
- Wildcard reads, positional inserts and unresolved SQL stay separate from named facts. Complex scopes such as nested queries, CTEs and set operations can yield only table evidence. Computed table names can leave no identifiable table at all.
- The reader does not replay migrations in version order. It can show several declarations, a drop and an old name together. Dialect extensions, stored procedures, function indexes, computed columns, ORM-generated statements and arbitrary strings in application code can be missed. [SQL telemetry](CONTEXT.md#reconcile-database-access) remains table-level.

### MyBatis coverage

The [MyBatis XML reference](https://mybatis.org/mybatis-3/sqlmap-xml.html) distinguishes a result label from a Java property. In the example above, `amount` comes from `o.total_amount AS amount`. ContextVoyage follows that label through a direct projection to the database column. A calculated projection can reference several inputs. Its label alone does not establish a one-to-one mapping.

- The XML reader requires a mapper namespace. It handles select, insert, update and delete statements, CDATA, local SQL fragments and includes, simple `#{...}` bindings, result maps, inheritance, named constructor arguments and nested associations or collections with column prefixes. A fragment citation points at the fragment itself.
- A named object `resultType` supplies inferred property names from direct result labels. Verify the Java spelling, case, underscore conversion and type aliases. Explicit result maps over a single wildcard also supply inferred candidates. Duplicate result labels, expressions, nested selects and cross-file fragments can prevent a mapping.
- [Dynamic SQL](https://mybatis.org/mybatis-3/dynamic-sql.html) may contain conditional fragments. The parser can retain literal references and adds uncertainty. It never evaluates OGNL, branch conditions, providers or `${...}` substitutions. Inspect these statements manually. Custom scripting languages and programmatic SQL builders are outside coverage.
- Literal [Java mapper annotations](https://mybatis.org/mybatis-3/java-api.html) support `@Select`, `@Insert`, `@Update`, `@Delete` and direct `@Results` entries. Strings, arrays and text blocks can contain [`<script>` elements](https://mybatis.org/mybatis-3/dynamic-sql.html#script). The parser accepts escaped double quotes. Other Java escape sequences, computed expressions and malformed scripts can leave gaps.
- With the Java parser, a unique top-level `*Mapper`, `*Dao`, `*DAO` or annotated mapper interface can link to a statement by module, namespace and method ID. Overloads and competing definitions can prevent a link. Add [Java compiler analysis](COMPILER.md) with `--java` and the required classpath to follow supported callers through `java_calls` and `maps_statement`.

### ORM coverage

A mapping describes a property. Only separate query evidence establishes a read or write in the index. The readers use literal source syntax. They cannot reproduce runtime conventions, generated models or custom naming strategies. An omitted column name can yield an `inferred_column` candidate. A column can have separate SQL `types` and `model_types`. An ORM declaration can supply key membership, an index or explicit nullability even when no migration is visible. Check the citation to see where the constraint was declared.

| Source | Patterns recognized |
| --- | --- |
| [SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html) | `__tablename__`, literal schema options, `Column` and `mapped_column` assignments, literal `ForeignKey` targets |
| [Django](https://docs.djangoproject.com/en/5.2/ref/models/fields/) | Explicit `Meta.db_table`, field calls, `db_column` and conventional foreign key suffixes |
| [Prisma](https://www.prisma.io/docs/orm/prisma-schema/data-model/database-mapping) | Scalar fields, `@map`, `@@map`, `@@schema`, simple key lists and single-line `@relation` entries between models in the same file |
| [Jakarta Persistence](https://jakarta.ee/specifications/persistence/3.2/apidocs/jakarta.persistence/jakarta/persistence/Column.html) | Literal `@Table` with annotated fields or getters, including `@Column`, named `@JoinColumn` and IDs |
| [MyBatis-Plus](https://baomidou.com/en/reference/annotation/) | `@TableName`, `@TableId` and `@TableField`. Fields marked `exist=false` are skipped |
| [TypeORM](https://typeorm.io/docs/entity/entities/) | Named `@Entity`, column decorators, primary columns and named join columns |
| [EF Core](https://learn.microsoft.com/en-us/ef/core/modeling/entity-properties) | `[Table]`, `[Column]` and [direct builder mappings](INJECTION.md#typed-events-and-table-mappings). Executed literal ADO.NET commands can add SQL evidence |

## Review migrations

Compare two snapshots built with matching extractor settings. The [change reviewer](../contextvoyage/review.py) flags missing column declarations, changes to a single declared type and added drop, rename and alter statements. Check the cited side, the old and new types when supplied, and the current references. Where available, `migration_action` identifies the new name, a type or a constraint operation.

The comparison samples up to eight named sites and three possible uses per affected column. Look for `column_sites` in workspace changes and `head_context` in a two-index report. The dashboard review and Markdown export also show those two groups. A file move or a squashed migration can look like a removed declaration. The reviewer requires an explicit statement to identify a rename.

Before approving a migration, verify the deployed migration order, constraints, wildcard and positional SQL, code generated at build time, reporting jobs and readers outside the selected repositories. Test the old and new readers and writers against the intended migration sequence.

## Check SQL against SQLite

A [regression test](../tests/test_database.py) prepares 31 fixed statements with `EXPLAIN` on an empty, in-memory SQLite database. It compares the fields reported by [SQLite's authorizer](https://www.sqlite.org/c3ref/c_alter_table.html) with ContextVoyage's named reads and update targets. Preparing the examples exposed a missed comparison with `IS DISTINCT FROM`. With that fix, the sets agree on all 31 examples. The check groups projections, joins and filters as reads. It cannot validate insert targets because SQLite reports inserts by table.

Run `python3 -m unittest tests.test_database.Database.test_sqlite_statement_access` with SQLite 3.39 or newer. The test uses only fixed synthetic SQL. The indexer never submits project SQL to an engine.

## MyBatis sample study

The [pinned JPetStore checkout](https://github.com/mybatis/jpetstore-6/tree/09d46b522219b7a6f8c01d1f22951a58b5136597) contains seven XML mappers, Java interfaces, model classes and SQL scripts. The first inspection exposed comma-separated joins, nested quoted labels and `resultType` mappings. These cases informed the implementation. This is a development sample.

| Check | Result |
| --- | --- |
| Distinct declared tables and columns | 13 tables, 86 columns |
| Mapper methods linked to XML statements | 25 of 25 |
| [Selected source citations](../benchmarks/benchmark_database.py) across the seven mappers | 11 of 11 |
| Named mapper columns absent from the indexed declarations | 0 |
| Distinct inferred property paths with a case-insensitive top-level Java accessor match | 72 of 72 |

For example, [OrderMapper.xml](https://github.com/mybatis/jpetstore-6/blob/09d46b522219b7a6f8c01d1f22951a58b5136597/src/main/resources/org/mybatis/jpetstore/mapper/OrderMapper.xml#L51) selects a bare `TOTALPRICE` from a join. Both tables have definitions and only `orders` declares it. The result is an inferred read. [ItemMapper.xml](https://github.com/mybatis/jpetstore-6/blob/09d46b522219b7a6f8c01d1f22951a58b5136597/src/main/resources/org/mybatis/jpetstore/mapper/ItemMapper.xml#L34) uses a nested result label. A matching top-level accessor cannot verify a nested object or its runtime mapping. These checks cannot measure the number of missed references in other applications.

To replay with the [language extra](../GUIDE.md#install-from-this-checkout), run the following from a ContextVoyage checkout. The replay reads committed files and does not build or run JPetStore.

```sh
sample=$(mktemp -d)
git init -q "$sample"
git -C "$sample" fetch --depth 1 https://github.com/mybatis/jpetstore-6.git 09d46b522219b7a6f8c01d1f22951a58b5136597
git -C "$sample" checkout -q --detach FETCH_HEAD
python3 -m benchmarks.benchmark_database "$sample"
```

## Refresh a shared index

Refresh the whole workspace with its original flags. The extractor fingerprint changes and the SQLite index stays on format 35. Reimport compiler exports. Use matching publisher, hub and reader versions, republish each repository and resync shared hosts. Restart dashboards and MCP servers. Old snapshots lack the new evidence.

SQL, XML, Prisma and Python extraction use the core install. Java, C# and TypeScript use the existing `languages` extra. No new database driver is required. Review [gateway grants](../GATEWAY.md#limit-tools-and-check-service-health) and [source retention](../SECURITY.md#what-stays-on-disk). Names, paths, parameters and owners can be sensitive even in a source-free publication. Searchable source can include SQL and XML when enabled. Prisma files supply structured facts only.
