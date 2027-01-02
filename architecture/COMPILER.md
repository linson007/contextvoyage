# What a compiler adds

| What you need | Where to start | What can still be missing |
| --- | --- | --- |
| Find declarations and call syntax without a build | [Language parsers](../GUIDE.md#follow-a-change-across-four-languages) | A matching name can have several definitions |
| Resolve a call using types and imports | [Compiler scope](#choose-a-compiler-scope) | Missing dependencies or a partial compilation unit can hide a target |
| Reuse symbols from a CI indexer | [Import a matching SCIP export](CONTEXT.md#java-and-contract-evidence) | Definitions outside the selected revision or visible folders may be absent |

Two files may both export a function called `lookup`. A caller may import either under the local name `checkStatus`. Searching for names cannot determine which one was called. The optional TypeScript backend asks the type checker for the declaration that supplies the resolved signature.

```mermaid
flowchart LR
    accTitle: A conditional carrier lookup
    accDescr: The TypeScript listener calls lookup through checkStatus. The carrier check depends on the state being pending.
  A["listener.ts · listen"] -->|calls checkStatus| B["status.ts · lookup"]
  B --> C["Carrier check endpoint"]
  D["state parameter"] --> E["state equals pending"]
  E -->|controls| C
```

Run the [compiler example](../GUIDE.md#resolve-typescript-calls-across-files) and inspect the path. The import alias in [listener.ts](../demo/shipping/listener.ts) points to [status.ts](../demo/shipping/status.ts). A static HTTP match alone would reveal the second endpoint without connecting it to the listener.

The [framework resolver](INJECTION.md) can also follow NestJS providers without enabling the TypeScript compiler. FastAPI and C# wiring uses Python AST and the optional C# grammar. For Spring Boot, see [configuration properties and constructor calls](SPRING.md#configuration-properties) and [composed property conditions](SPRING.md#composed-property-conditions).

## Compiler or provider?

In the [provider benchmark](PROVIDERS.md#check-the-compiler-baseline), the native TypeScript checker and Graphify both resolve `listen` to `lookup`. With both enabled, `explore_dependencies` shows one `calls` relationship with separate `ts_calls` and `calls` citations. Inspect the native source line with `get_evidence` and the imported record with `provider_evidence`. A second citation helps trace the source of the result. It does not prove the code ran.

Choose the compiler when you need local argument or return flow. Import an existing provider export when you need its relationships or corroborating citations. Keep using `find_path` for the native graph alone.

## Choose a compiler scope

Use `--compiler-scope` on `index` or `contextvoyage-sync` with `--typescript`, `--go`, `--kotlin` or `--java`. The default is `auto`. Check the effective `compiler_scope` in the index result or `index_status` when compilers are enabled.

| Scope | When to use it | What can resolve together |
| --- | --- | --- |
| `repository` | A fresh Git checkout whose readers may see every module | Root files and all included folders in that checkout. Paths stay relative to the checkout. |
| `workspace` | A directory containing sibling checkouts | Each top-level folder compiles independently. With `--git` only direct checkouts are indexed. Disk indexing also includes ordinary folders and a separate unit for root files. |
| `restricted` | Folder grants, managed refreshes, folder selections or an ordinary directory | Each top-level folder is isolated from its siblings and root files. Nested paths within a folder can still influence one another. |

For example, run one of these from a trusted directory containing a Git checkout named `shop`, with the Go toolchain and language parsers installed.

```sh
contextvoyage --db shop.sqlite index shop --git --go
contextvoyage --db team.sqlite index . --git --go --compiler-scope workspace
contextvoyage --db limited.sqlite index shop --git --go --compiler-scope restricted
```

Automatic selection uses the layout above for fresh indexes. Older indexes keep folder isolation. To upgrade an existing checkout, stop readers, verify whole-repository access and repeat the original command with `--compiler-scope repository`. Changing that boundary rebuilds compiler evidence. Repeat explicit settings on scheduled refreshes, renew optional imports and republish shared snapshots. Use current readers throughout. No new dependencies or index format changes are required.

Repository-wide compilation can reprocess more files after a change. For nested Git worktrees use committed snapshots with `--git`. For independent permissions below a top-level folder, use separate indexes. Java source sets, group validation and classpath restrictions still apply. Imported SCIP records have their own validation rules.

## Implementation

Java, TypeScript and Go record recursive calls at their source lines. See the [public replay](ACCURACY.md#public-scip-replay) for measured accuracy by scope.

1. The indexer assembles TypeScript files for each changed compiler scope from disk or committed Git blobs.
2. [The Node helper](../contextvoyage/compiler/analyze.cjs) creates an in-memory TypeScript program. It loads the pinned compiler from ContextVoyage. Project code, tsconfig plugins and dependencies from the indexed checkout are never executed. The compiler can read the supplied snapshot and its own bundled ES5, collection, iterator and symbol declarations. These preserve local receiver types through arrays and maps.
3. `ts_calls` links caller and resolved declaration. `ts_flows` links simple values to other values or formal parameters. `ts_returns` links a function result to a destination. `ts_controls` links a syntactic guard to a nested action. `ts_http` records a recognized HTTP call with a resolved URL. These facts carry compiler provenance. The separate `ts_workflow` relation infers links for supported workflow patterns. The checker resolves signatures and symbols. ContextVoyage derives control and value relationships from syntax.
4. SQLite stores evidence at the original path and line. A changed signature, renamed export or removed file can invalidate a caller even if the caller has the same digest. Recompiling the affected scope removes obsolete facts inside the same transaction. The refresh count includes files reprocessed for that reason.

The checker can resolve a scoped import such as `@team/lib` when a single indexed `package.json` in the same scope names that package and sits next to `index.ts`. It also looks up subpaths such as `@team/lib/api` in that directory. These source mappings are inferred. A manifest with explicit entry points, exports or type mappings disables this shortcut. Changing the manifest refreshes the scope. The compiler never reads installed packages from the project.

With `--typescript`, place `tsconfig.json` at the root of the compiler scope. For example, index the `shop/` checkout in repository mode to use this `shop/tsconfig.json` across `shop/src/` and `shop/test/`.

```json
{
  "compilerOptions": {
    "baseUrl": "./src",
    "paths": { "@shop/*": ["./domain/*"], "@sales": ["./sales/index"] }
  }
}
```

Exact aliases and trailing `/*` mappings with local targets can override inferred package paths. Absolute paths and parent traversal are ignored. The helper accepts comments and trailing commas. It skips project references, inherited configurations, nested overrides and plugins. Configuration edits invalidate the unit. The code search index omits the configuration text. Calls through overloads require one implementation on the same symbol in the same container. A tagged template can link to its tag function.

The opt-in backend accepts local `.ts`, `.tsx`, `.js`, `.jsx`, `.cjs` and `.mjs` files together. It can link a named export such as `exports.round = function …` to a destructured CommonJS import. An exact incoming compiler call can identify a leaf declaration even when its body calls nothing. Ambiguous declarations and unsupported assignments can remain unresolved. It omits external project library declarations, dynamic dispatch, precise object aliasing and complete control-flow analysis. Scope size affects both peak memory and refresh time. The backend does not claim that the project type-checks or that any path was executed.

Run `.venv/bin/python -m unittest tests.test_compiler -v` to exercise renamed imports, re-exports, unchanged checkouts, rollback, deletion and isolation between folders.

## Trace a qualified API call

Run this from a source checkout with the [optional language dependencies](../GUIDE.md#resolve-typescript-calls-across-files) and Node installed. The example expects sibling Git repositories `web` and `server` under a trusted parent. Use an empty private database outside the source tree.

```sh
(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)
.venv/bin/python -m contextvoyage --db /private/analysis.sqlite index /srv/shop --git --typescript --code
.venv/bin/python -m contextvoyage --db /private/analysis.sqlite dependency_map --kind api --focus web
.venv/bin/python -m contextvoyage --db /private/analysis.sqlite impact_summary --path server/openapi.yml
.venv/bin/python -m contextvoyage.publish_index --strict --output /private/replica.sqlite /private/analysis.sqlite
.venv/bin/python -m contextvoyage web --graph /private/replica.sqlite
```

For a supported TypeScript GET, `ts_http` points to the method and full HTTP URL. An exact match uses that node to start `defines_operation` on the visible OpenAPI 3 specification. Matching includes scheme, host, port and path. Repeated callers can share one contract. A unique `implemented_by` candidate in the same checkout adds an inferred Java handler. The specification remains the provider citation if there is no unique visible handler. A different verb, host or hidden specification cannot supply that link.

An exact operation takes priority. Otherwise a literal GET to `https://warehouse.example/api/items/42` can match a declaration for `/api/items/{id}` on that server. The inferred `ts_http_template` link requires the same verb, scheme, authority and segment count. Each parameter takes one nonempty segment. More exact segments and then more literal characters win. Tied templates produce no inferred link. The match uses visible declarations at query time and does not validate parameter schemas, handler behavior or live traffic.

In **Connections**, expand a pair to check the caller, specification and optional handler. Compare the service and file owner on each side. TypeScript compiler diagnostics, declared contracts and inferred handlers have different evidence quality. A method pair in the [Petclinic evaluation](EVALUATION.md) and a grouped API contract count different things.

The `--code` option retains searchable source so the dashboard can open all three citations. Protect both databases. Publish the replica again after each update. For [managed workspaces](AGENT_CONTEXT.md#language-coverage), `init` and `refresh` remember `--typescript` and `--go` for subsequent refreshes. Both are off by default. Keep using `--typescript` on every run of the separate index command. Source-free readers can trace only published facts. Check compiler coverage with the publisher and inspect cited lines at the indexed revision when source is unavailable. Update hub readers before republishing new Java handler facts.

## Unresolved TypeScript calls

After indexing with `--typescript`, inspect `index_status.typescript_unresolved_calls`. Disabled or older indexes return null. The count covers visited call expressions in visible non-declaration files for which the checker and extractor could not select a supported local body. These diagnostics add no graph edges and do not affect parse errors or `unresolved_targets`. An HTTP edge can coexist with a missing local implementation.

Each file stores a count and up to 25 samples in traversal order. Status returns at most 25 across visible files ordered by path, with `truncated` set when more sites exist. A sample gives a one-based starting line and UTF-16 column, plus the final identifier when available and at most 80 UTF-16 units long. Computed calls can have a null name. Use `path`, `line` and `digest` with `get_evidence` to retrieve the indexed line. Excerpts are untrusted and stop at 400 characters, so long or multiline expressions may be incomplete.

- `no_declaration` means the selected signature lacks a declaration, common for missing imports or dynamic values.
- `no_body` includes ambient declarations and overload signatures.
- `unsupported_declaration` includes inline function expressions outside the supported declaration forms.

These are resolution gaps. They can include valid library calls because the snapshot omits standard and installed libraries. Constructors using `new` and tagged templates are outside this check. A selected body does not guarantee runtime dispatch or successful type checking.

## Express registrations

With the optional grammars, `import express from 'express'` followed by `const router = express.Router()` and `router.search('/items', list)` supplies a `SEARCH /items` handler. This covers registration, without inferring client calls from unrelated `search` methods. A single literal `app.use('/v1', router)` prefix qualifies a local router or a supported relative module. Computed prefixes, conflicting mounts and unresolved route interpolation produce explicit uncertainty. Check runtime middleware, chains of nested routers and configuration separately.

## Python imports and argument flow

For a normal `self.method()` inside a class, ContextVoyage can also infer a receiver link to a unique method on that class or one earlier, locally declared base. This works in a file with no imports. The resolver checks for receiver rebinding and avoids guessing across duplicate declarations or several bases. Runtime overrides, decorators, descriptors and monkey patching can change dispatch. Confirm these inferred sites before editing. See the [coding agent guide](AGENT_CONTEXT.md#language-coverage).

Python uses the standard library's AST and compiler symbol tables. For a module-level import such as `from .money import convert as normalize`, the caller and definition each contribute a row to the indexed bindings table. A lookup joins them on a scoped module name and function name. Positional arguments use numeric slots and keyword arguments use named slots. The lookup excludes an imported name shadowed by a local parameter.

```mermaid
flowchart LR
    accTitle: How a refund reaches billing
    accDescr: The refund function passes total to the value parameter of money.convert. The returned amount feeds the billing API.
    A["refund(total)"] -->|py_calls| B["money.convert(value)"]
    C["total"] -->|py_argument| D["value"]
    B -->|py_result| E["amount"]
    E --> F["Billing API"]
```

The join happens only when the relevant node is visited. Removing the definition removes the call from the next query even when the caller's Git blob is unchanged. The evidence includes a `definition` object for checking the other side with `get_evidence`. Folder filters apply to both rows.

For `from shop.prices import price` in a checkout named `shop`, both `shop/prices.py` and `shop/shop/prices.py` are plausible. A single matching declaration can supply the call. Competing declarations suppress the join until a refresh removes the ambiguity. A function defined directly inside another function or method can use an unshadowed module import. Its caller includes the enclosing names, for example `python:shop/tasks.py.run.quote`.

Use `python3 -m unittest tests.test_py_links tests.test_resolution_replay -v` to check aliases, parameter shadowing, changes to the definition, deleted functions and backward slices. The current resolver covers direct calls from a module, a top-level function or a method of a top-level class, including calls in supported loops, comprehensions and asynchronous expressions. It follows simple actual arguments and results returned directly or assigned directly to one name with or without a type annotation. Calls inside the annotation, nested expressions and unpacking do not supply a direct assignment result edge. Imports can resolve through a unique package path or a supported `src` layout. Dynamic imports, installed packages, arbitrary source roots, conditional function definitions, closures over local imports and polymorphic dispatch can leave gaps. Analyze a parent of checkouts to group a Python package within one top-level folder.

## Python symbol impact

Refresh indexes older than format 35 before running these queries. Supply an exact path relative to the index root and a function, class or method name. For example, in a checkout containing `shop/client.py` and `shop/api.py`, run the following commands.

```sh
contextvoyage --db index.sqlite python_impact shop/client.py Client
contextvoyage --db index.sqlite python_impact shop/client.py Client.post
```

The class query includes imported constructor calls, direct `isinstance` and `issubclass` checks with a single imported type, and explicit `from` imports, including aliases, conditional imports and type-checking blocks. The method query finds direct calls with inferred receivers. Function queries can return both imported calls and explicit imports. The tool separates `referencing_files` with resolved uses from `import_only_files`. It also reports `dependency_files` called or type-checked directly by the requested symbol. Inbound `evidence` and outbound `dependencies` each include up to 100 cross-file links with source and definition locations. Check `truncated` before using the file lists. A reference can be unused. An empty list can also mean the symbol is unresolved or outside the visible scope.

`py_receiver` links use imported constructors, simple parameter annotations, single-assignment locals, fields assigned from a supported constructor in `__init__` and context managers whose matching entry method visibly returns its receiver. Both synchronous and asynchronous contexts are supported. The resolver skips decorated classes and methods, repeated bindings and unsupported factories. Annotations can be inaccurate, and dynamic proxies, inheritance and runtime overrides can change dispatch. These inferred links are available to graph traversal and excluded from static-only code slices. They do not imply argument or return-value flow.

## Kotlin JVM calls

Use `--kotlin` for trusted, self-contained Kotlin/JVM sources. Install the [language extras](../GUIDE.md#install-it-yourself), a full JDK and the [standalone Kotlin distribution](https://kotlinlang.org/docs/command-line.html#manual-install). Make `java` and `kotlinc` available on PATH. An absolute `JAVA_HOME` selects its JDK. The tested combinations include Temurin 21 with [standalone Kotlin 2.2.21](https://github.com/JetBrains/kotlin/releases/tag/v2.2.21) and the [Homebrew Kotlin 2.5.0 package](https://formulae.brew.sh/formula/kotlin). Check the archive checksum before use.

**Check the installation.** On macOS, `brew install kotlin` provides the compiler. Run `command -v kotlinc` and check the JDK selected for this workspace. The indexer follows the launcher symlink without running the wrapper. It looks for `kotlin-compiler.jar` and `kotlin-stdlib.jar` together in `lib/` beside `bin/`, then in `libexec/lib/` under the same prefix. It never combines files from two installations.

Run `ctxv doctor` in a managed Kotlin workspace. A missing library warning means the launcher alone is insufficient. Put the complete installation first on PATH, restart the indexer and retry `ctxv refresh --kotlin`. The preflight checks for files. Use a known caller to verify compilation.

Try this in a private temporary directory. The import gives a different name to the function at the call site.

```sh
work=$(mktemp -d)
mkdir -p "$work/project/ledger"
printf 'package costs\nfun rate(n: Int) = n * 2\n' > "$work/project/ledger/Fees.kt"
printf 'package shop\nimport costs.rate as due\nfun bill(n: Int) = due(n)\n' > "$work/project/ledger/Bill.kt"
ctxv --db "$work/shop.sqlite" index "$work/project" --kotlin --code --compiler-scope restricted
ctxv --db "$work/shop.sqlite" explore rate --sites callers
ctxv --db "$work/shop.sqlite" index_status
```

Look for `ledger/Bill.kt:3`, a `kotlin_calls` relationship with compiler provenance, `analysis.kotlin` set to `jvm_direct_subset` and zero `kotlin_unresolved_calls.count`. Verify the digest and the exact declaration before editing. Omit `--code` for a standalone graph without full source search. The graph still contains paths, names and evidence excerpts.

For a managed project, use `ctxv init --kotlin` or `ctxv refresh --kotlin`. Later CLI and dashboard refreshes remember this choice. Use `ctxv refresh --no-kotlin` to remove the compiled relationships. For standalone indexes, repeat the flag on each `index` or `contextvoyage-sync`. Compiler options on the indexer never require a JDK on a query client.

**What is checked.** Each [compiler unit](#choose-a-compiler-scope) must compile using the JDK and Kotlin standard library alone. The indexer copies only selected `.kt` bytes into a private temporary directory under generated names. It calls the installed compiler and uses its bundled ASM reader to inspect class files as data. It checks JVM owner, name, method descriptor, source file, line table and a corresponding Kotlin call expression. It accepts direct top-level functions and uniquely identified non-overridable methods on ordinary classes. It records a gap when it sees a matching local name but cannot verify that call.

**Limits.** A zero gap count covers only the local candidates checked. It says nothing about reflection, code removed by inlining, anonymous functions, extensions with generated names, compiler-generated bridges, same-owner overloads, external libraries, dynamic dispatch or calls from Java. A line table identifies a line without a column. Repeated calls to the same target on one line share one citation. If closed invocations and matching source occurrences disagree, as with a mix of virtual and fixed receivers, the helper reports a gap. Project builds, scripts, plugins and project classpaths are excluded. The helper never runs the generated application. Compilation or parser failure cancels the refresh. Check the last successful generation, correct the unit or disable this option. For an Android, Gradle or mixed-language project with external dependencies, use syntax mode and verify calls against the project build in your IDE.

**Upgrade and downgrade.** Stop older query processes before enabling this option. Existing syntax indexes keep their format. A compiled Kotlin snapshot has a `35+kt` reader marker because older folder filters cannot hide Kotlin destinations in nested paths. Upgrade every reader and rebuild the affected shards together. For rollback, stop readers, use the current writer to refresh without Kotlin, republish and verify a restricted read before restarting older software. Alternatively restore the previous package and its matching backup. A hub still summarizes internal paths and does not export direct Kotlin calls.

## Java method resolution

To compare native compiler predictions against a separate export, run the [SCIP call benchmark](ACCURACY.md#scip-call-accuracy) for Java, TypeScript or Go.

For a project with a working dependency build, [import a revision-bound scip-java manifest](CONTEXT.md#refresh-compiler-exports-with-git). The Git indexer consumes completed artifacts. The optional [two-project verification](SHADOW.md#compiler-check) builds a provider and client in temporary directories and checks cross-JAR calls. Use the syntax extractors for repositories lacking a build and the local javac helper below for additional source-only resolution.

Add `--java` to `contextvoyage index` or `contextvoyage-sync` with a JDK 17+ installation available on PATH and the language dependencies installed. It can be combined with `--typescript`. Changing compiler flags rebuilds the extraction index.

For a local method call in a Java initializer, the compiler helper uses `<clinit>` for static blocks, `<instance-init>` for instance blocks and `<field:NAME>` for field initializers. Blocks of the same kind share a caller within their class. A local or anonymous class uses its compiler binary name inside `<local:…>`. The name can change after an edit. Deferred lambda bodies in initializers are excluded. Check the cited source line before drawing conclusions about execution order.

The Java parser combines class and method `@Path` values with standard HTTP annotations such as `@GET`. It checks for `jakarta.ws.rs` or `javax.ws.rs` qualification, explicit imports or a single unambiguous wildcard import. A verb on a resource with an unknown path produces an unresolved target. With `--java`, javac also supplies constant strings from the same compilation group, including concatenations. Treat the resulting routes as inferred. Custom verbs, inherited resource methods, subresource locators, runtime registration and deployment prefixes need separate verification.

With the Java grammar, default indexing can follow `@Path(Names.ROOT)` and `@Path("/" + LIST)` into an interface or a non-private `static final String` declaration in the same package and directory. The resolver accepts simple unescaped string literals, concatenation and a single visible inheritance chain. Duplicate types, conflicting imports, multiple bases, computed values and references outside this directory can remain unresolved. The resolver reads indexed inputs with matching digests. Pinned Git indexes use the selected blobs. A new digest during filesystem indexing requires a refresh.

For the [Kill Bill replay](ACCURACY.md#java-compiler-recovery), run `python3 -m benchmarks.benchmark_enterprise --fetch --holdout --project killbill --java-modules --dashboard --strict`. The full check needs the JDK, language parsers, site dependencies and Chrome. The Java helper discards partial output on the known `Types.sideCast` failure. When javac identifies an active file and a cast check in that failure, ContextVoyage may retry the same source set once in a fresh JVM.

The retry only handles simple receivers like `((Row) value).save()` in that file. A temporary `(java.lang.Object)` cast before the identifier lets javac check the outer type without following the incomplete inheritance chain. The source must parse cleanly and contain at most 16 such sites and no Unicode escape sequences. This preserves the declared receiver and method arguments, but can admit a cast a complete build would reject. Treat links as inferred. The checkout and evidence excerpts stay unchanged. The reader maps annotation offsets and call columns back to the original text.

Check `contextvoyage index_status --workspace shop` or the equivalent MCP tool. Within `java_unresolved_calls`, `cast_retry` counts affected files and adjusted receivers after a successful retry. `attribution_failed` counts files and explicit invocations that fall back to syntax analysis if no retry applies or the same crash recurs. The ordinary `count` includes calls with unavailable declarations even after successful attribution. The private dashboard reports both exceptional cases. Counts respect folder grants. Other compiler failures still stop refresh. Verify critical links with the project's dependency build or a revision-bound compiler export.

On upgrade, run a full `contextvoyage refresh` on managed workspaces, recreate standalone compiler indexes with their original flags and rebuild comparison snapshots. Republish shared indexes and restart readers. Refresh syntax-only indexes as well to pick up updated route and parser handling. The SQLite format is unchanged.

### Syntax retries

After a syntax error, the pinned grammars can retry a marker annotation on a final Java varargs parameter (`String @Check... args`), TypeScript wildcard type exports (`export type * from "./types"`), selected Go value allocations and generic method declarations, TypeScript `typeof import(...)` arguments, literal ampersands in JSX, and JavaScript decimal ternaries or declarations named `as`. The retry substitutes equal-length tokens for parsing and restores the source buffer for extraction. It accepts only a tree free of error and missing nodes. Original line numbers and digests stay intact. Type parameters and import types in these retries do not supply type resolution. Run native builds and tests separately.

New SQLite databases store search terms directly under their composite key. Fresh compiler builds create the term lookup index once in the same transaction. Existing indexes retain their original table layout. To measure storage savings, build a separate fresh index with the same flags and revision.

[The Java helper](../contextvoyage/compiler/AnalyzeJava.java) calls javac's parse and analyze phases within one compiler scope at a time. Use `--java-modules` to compile conventional `src/<set>/java` trees separately, or repeat `--java-group` to compile selected source sets together. See the [source-set example](PUBLIC_BENCHMARK.md#java-source-sets). The project classpath is empty by default. The source path stays empty and annotation processing stays disabled even with explicit libraries. It does not execute the project's build or generate bytecode. A user with access to an indexed folder can see method names and source references within that folder.

Managed workspaces remember the compiler settings. For example, from the parent of a checkout named `shop`, run the following with the language parsers and JDK 17+ installed.

```sh
contextvoyage init --yes --client none --java-modules
contextvoyage refresh --java-group shop/api/src/main/java,shop/core/src/main/java
contextvoyage refresh
contextvoyage refresh --no-java-modules
```

Each `--java-group` implies module mode. Supply all desired groups together to replace a saved list. Every root must be workspace-relative, belong to only one group and share a top-level directory with its group. Disabling module mode clears saved groups. Run a full refresh when changing settings. Later edits and deletions recompile the affected units, including their unchanged callers.

- `java_calls` records a resolved local target. When a class declares multiple methods with the same name, the node includes parameter types to distinguish overloads.
- ContextVoyage also uses `java_calls` to connect a production method to nested syntax scopes such as a local variable holding a client response. This extra link is inferred from scope names and compiler evidence. For overloaded methods the call sites must fit one method span. Ambiguous matches and conventional test source trees are skipped.
- `expand_node` and `find_path` can attach `dispatch_candidates` to a `java_calls` edge. Javac checks visible source implementations, including inherited class methods that take precedence over interface defaults. These possible bodies remain outside impact propagation. The search skips a site with more than 128 concrete receiver types or 32 distinct bodies and marks `dispatch_truncated`. Missing candidates do not rule out runtime dispatch. Multiple calls to the same declaration on a line can share candidates.
- `receiver_candidates` maps a suggested body to `local`, `argument` or `array`. The dashboard shows the reason next to the candidate. The helper follows a concrete `new` through up to eight local steps, compares direct allocations supplied to static, final or private methods across the indexed unit, and checks a literal index into an initialized array. Reassignment, mixed or unknown arguments, method references, observed array writes or escapes and repeated calls to the same declaration on a line suppress the corresponding suggestion. Anonymous implementations and variable indexes are unsupported. Other callers and writes can exist outside this unit. Verify runtime behavior before excluding an implementation. Nested folder grants omit these hints.
- [Spring dependency injection](SPRING.md) adds `spring_injection` to eligible calls and can mark a candidate with `spring`. It reports a matched bean, missing candidate, ambiguity or undecided condition. [Compare two configurations](SPRING.md#try-a-payment-service) with `--spring-profile` and an explicit `--spring-properties` file.
- `java_flows` represents simple arguments, locals and returned variables. `java_returns` connects a return value to a local variable or the caller's return.
- The [public benchmark](PUBLIC_BENCHMARK.md#call-recovery-with-optional-analysis) records pinned call sites. Dynamic dispatch can still select another implementation at runtime.

Missing third-party symbols, generated sources, incompatible language levels and unresolved dependencies can leave gaps. A successful run indicates completion of extraction, not compilation of the application. Compiler diagnostics are suppressed. Method names from syntax extraction can still be less specific than overloaded compiler identifiers. Run `.venv/bin/python -m unittest tests.test_java -v` for the overload and invalidation checks.

## Plan Java dependencies

For multi-module builds, index the parent of the checkout. This keeps its modules under one top-level permission boundary. The offline planner reads the current working tree. Start with a clean checkout at the revision you will analyze. For a checkout named `shop` in the current directory, inspect the dependency list first.

```sh
python3 -m contextvoyage.java_build . shop
mkdir -p "$HOME/java-libs"
python3 -m contextvoyage.java_build . shop --output "$HOME/java-libs/source-plan.json"
contextvoyage --db /tmp/shop.sqlite index . --java-classpath "$HOME/java-libs/source-plan.json"
```

The source-only example requires at least one local module dependency. For a build with external dependencies, put approved `artifact-version.jar` files beside the output. Supply a separately verified private `inventory.json` mapping exact coordinates to lowercase SHA-256 values. For example, the [benchmark inventory](../benchmarks/bytecode_projects.json) records `commons-io:commons-io:2.20.0` under `csv.sha256`. Each value must be the full digest of the corresponding file.

```sh
python3 -m contextvoyage.java_build . shop --inventory "$HOME/java-libs/inventory.json" --output "$HOME/java-libs/manifest.json"
contextvoyage --db /tmp/shop.sqlite index . --java-classpath "$HOME/java-libs/manifest.json"
```

Review `dependencies` and `unresolved` before use. By default the planner includes direct links only. Only approved JARs enter the classpath. Empty plans, overlapping classes within one classpath, and digest failures stop creation. Output is exclusive. Choose a new filename when refreshing a plan. You can stage a reviewed plan as the managed `manifest.json` described below. Never use an inventory supplied by an untrusted checkout.

- **Maven** follows literal reactor modules and resolves parent POMs within that reactor by relative path and matching coordinates. An empty `relativePath` disables local inheritance. It handles project properties, parent dependencies and managed versions, and selects unclassified compile and provided JARs, including direct optional ones. A local producer must match group, artifact and version uniquely. A missing external parent can leave versions unresolved.
- **Gradle** reads literal settings includes, top-level `dependencies` blocks, local `apply from: 'dependencies.gradle'`, project references and `gradle/libs.versions.toml` aliases for `api`, `implementation`, `compileOnly` and `compileOnlyApi`. Version catalogs require Python 3.11+ or the optional `tomli` package. Without either, the planner reports skipped aliases and still resolves literal dependencies. Nested closures, multiline declarations, interpolation, custom layouts and scripted dependencies may be skipped. Review the actual build for omissions. No code runs from the checkout.
- **Scope** covers one build and conventional `src/main/java` roots, up to 256 modules and 64 visible source dependencies per consumer. A changed provider triggers recompilation of its connected group. Each consumer receives its own planned sources and approved libraries. Test roots, generated code, unlisted parents, BOM imports, profiles and plugin resolution require separate configuration. The ordinary package graph still reflects individual files.
- **Refresh** the plan manually when modules, build files, inventory or revisions change. Verify it matches the indexed Git revision. A manifest is a static operator input. Indexing does not reevaluate the build. Refresh in full and repeat the option on standalone sync runs. Existing per-root manifests remain valid.

### Follow transitive dependencies

When `shop/app` uses `shop/core` and `core` exposes `shop/api`, inspect the path from `app` through `core` before adding `api` to its compiler inputs.

```sh
python3 -m contextvoyage.java_build . shop --transitive
python3 -m contextvoyage.java_build . shop --transitive --output "$HOME/java-libs/expanded.json"
contextvoyage --db /tmp/shop.sqlite index . --java-classpath "$HOME/java-libs/expanded.json"
```

The report keeps direct `dependencies` separate. Each `transitive` entry lists a `source`, `target` and the intermediate modules or coordinates in `via` for the first selected path. An external coordinate can appear here without a corresponding JAR. Inspect `unresolved` and compare the result with the actual compile classpath. The generated `java-build-1` manifest contains the combined inputs per consumer.

- For [Maven](https://maven.apache.org/guides/introduction/introduction-to-dependency-mechanism.html), only nonoptional compile dependencies propagate. A direct provided or optional dependency remains visible to its own consumer. Exclusions follow each path. The planner applies supported consumer management entries and selects the nearest version, breaking ties by declaration order. Conflicting managed versions for a local producer require review.
- For [Gradle](https://docs.gradle.org/current/userguide/java_library_plugin.html), `api` and `compileOnlyApi` propagate to consumers. `implementation` and `compileOnly` stay local. Resolve competing versions before generating the plan. This approximation omits variants, constraints and custom resolution rules.
- Traversal stops with an error beyond 32 links or 4,096 queued or visited dependency states per consumer. Cycles cannot add the consumer to its own inputs.

To traverse an external artifact, independently approve its `artifact-version.pom` and record the SHA-256 of that file in `poms.json` under its exact `group:artifact:version`. Use the same JSON structure as the JAR inventory with separate digest values. Keep the lock beside the POMs outside the indexed workspace. Parent POMs also need pins. The planner checks coordinates, rejects DTDs, and accepts up to 256 descriptors of at most 1 MiB each and 32 MiB total. It never downloads missing files. A POM pin only authorizes metadata. Supply each approved JAR separately.

```sh
python3 -m contextvoyage.java_build . shop --transitive \
  --poms "$HOME/java-libs/poms.json" --inventory "$HOME/java-libs/inventory.json" \
  --output "$HOME/java-libs/with-libraries.json"
```

See the [five-project validation](ACCURACY.md#java-receivers-and-module-visibility) for measured coverage and limitations.

## Java library calls

Use JDK 17+ and the `languages` extra. Choose trusted dependency archives from the build of the analyzed revision. Place a JSON manifest beside the approved JARs outside the indexed tree. For a checkout containing `src/main/java` and an existing `$HOME/java-libs/rates.jar`, create the manifest after independently verifying the artifact.

```sh
python3 - <<'LOCK'
import hashlib, json
from pathlib import Path

jar = Path.home() / "java-libs" / "rates.jar"
lock = {"src/main/java": {jar.name: hashlib.sha256(jar.read_bytes()).hexdigest()}}
jar.with_name("manifest.json").write_text(json.dumps(lock, indent=2))
LOCK
contextvoyage --db /tmp/shop.sqlite index . --java-classpath "$HOME/java-libs/manifest.json"
contextvoyage --db /tmp/shop.sqlite index_status
```

- Keys are exact workspace-relative source roots. When indexing the parent of `shop`, use `shop/src/main/java`. Give test sources their own entry. Multiple JARs can share a root. Unlisted roots get no libraries. The option implies `--java-modules` and excludes `--java-group`. Pass it on every standalone `index` or `contextvoyage-sync` invocation.
- For a managed workspace, start with `contextvoyage init --yes --client none --java-modules`. Find its ID with `contextvoyage workspaces list`. Create `<id>.classpath` beside `<id>.sqlite` in the private dashboard home. Copy the manifest and JARs into this directory, then run `contextvoyage refresh` from the workspace root. CLI, dashboard and MCP readers use the same graph. The browser cannot supply library paths. Move the directory away and refresh in full to revert to source-only analysis. The operator owns these files even after removing a workspace.
- Each `java_external_calls` edge carries the caller's source line. Its target has the form `java-jar:<sha256>:lib.Cost#read(I)I`. This JVM signature means one integer parameter and an integer result. For an explicitly qualified inherited call, the target can name the supplied receiver type and `declared_by` identifies the original member, including a `java-platform:` supertype when applicable. Direct platform calls remain outside the library graph. Requery saved targets after a refresh because their binary owner may have changed. Use `expand_node` on the exact target with direction `backward` to find callers. A positive count of visible stored library edges appears in `java_unresolved_calls.library_edges`. The separate `count` measures unresolved invocations. Repeated calls on one line can collapse to one edge.
- A lock change invalidates old Java results. Digest mismatches and duplicate class definitions within a source set abort refresh. Limits are 256 source sets, 256 filenames, 128 MiB per archive, 16 MiB per class and 512 MiB of class data. Only base classes are available. Version-specific classes in multi-release JARs, module descriptors, manifests and sources are omitted.
- The helper reads class signatures. It does not run Maven, download transitive libraries or execute project code. Dynamic dispatch, missing dependencies, generated sources, JDK methods, constructors as targets and incompatible class versions can leave gaps. See the [published bytecode validation](ACCURACY.md#published-bytecode-validation).

### Maven declarations

The POM reader follows bounded property substitutions within one file, including project coordinates and the declared parent group and version. A single matching `dependencyManagement` entry can supply defaults for a direct dependency. Only unclassified compile and runtime JAR dependencies create ordinary `depends_on` links. Optional dependencies have their own `optional_dependency` relation. Managed entries alone, test dependencies, imported BOMs and profiles do not add a dependency. Missing versions can leave package edges without a version. The reader never loads parent files, settings or the environment. Check the effective build separately for inheritance, plugins and transitive dependencies.

## Go package resolution

Add `--go` to the indexer or poller with the Go toolchain on PATH and the optional language packages installed. Repository and workspace scopes keep each checkout’s go.mod and its subpackages together.

ContextVoyage runs [its own Go helper](../contextvoyage/compiler/analyze_go.go) from a temporary directory. It parses the supplied source text and uses go/types with an in-memory importer. The helper compiles against the Go standard library, with module fetching and toolchain downloads disabled. It does not run application code, build the target project, fetch its dependencies or execute go generate. The first invocation may need time to build the helper.

Local calls emit `go_calls`. Named arguments flowing into parameters, simple assignments and single returns use `go_flows` and `go_returns`. A change to go.mod invalidates the associated scope. Run `.venv/bin/python -m unittest tests.test_go -v` to check an aliased package import, argument and result dependencies, unchanged refresh and removal of a path after a module rename.

Go uses static receiver types to resolve local methods, including embedded methods. An interface call has no concrete body in the graph. Ties at the same embedding depth remain unresolved. Pointer receiver selection depends on the method set and whether a value can be addressed. See the [Go tests](../tests/test_go.py) for source cases and refresh coverage.

See the engineering appendix for [go receiver regression cases](REGRESSIONS.md#go-receiver-regression-cases).

With Go 1.18 or later, direct calls such as `Convert[int](n)` and `p.First[int, string](n, label)` use the instantiation recorded by go/types and the function declaration from the snapshot. Call, argument and result edges share the same declaration across type arguments, so paths can combine different instantiations. A bracketed expression alone is insufficient. Indexed function values and calls through variables holding instantiated functions remain unresolved. Type errors can still leave partial checker information.

The Go checker analyzes production files first. It then checks same-package tests alongside production and external test packages separately. Test helpers stay out of production imports. Test callers can now appear in impact results. Release-only `//go:build` expressions use the local Go toolchain version. Switching toolchains invalidates Go compiler facts on refresh. Platform and custom tags remain unfiltered. For unavailable explicitly aliased imports used in generic arguments, the helper can retain an opaque type name. It supplies no external methods or fields. The checker can recover local calls after a type assertion or inside an unresolved call by checking the expression in its lexical scope. It can read the installed Go toolchain's `sync/atomic` signatures to resolve local calls after `Pointer.Load`. Only local declarations with bodies become call targets. Syntax extraction can still recognize common HTTP calls. Build tags, workspace replacements and multiple return values need further validation. Go compilation is optional. Ordinary syntax extraction does not require an installed Go toolchain.

## Java builder and test calls

When a missing argument type causes javac to lose a builder’s result type, the analyzer can continue from a resolved local method returning its own declaring type. Each following step must be an unambiguous public instance method returning that same type. The retry rejects overloads, generic owners, varargs and incompatible known argument types. It only adds call links. It cannot verify arguments whose types are missing.

Without dependency jars the Java helper supplies minimal in-memory signatures for explicitly imported Mockito verification and AssertJ `ThrowingCallable`. This lets javac type-check the mock receiver and exception-checking lambdas. The models cannot establish that the installed dependency version accepts the test. Model methods never become graph targets. Local source packages take precedence. With a configured classpath only the supplied signatures apply. A Mockito verification cites the verified method line and does not prove that production code ran.

## Unresolved Java and Go calls

With `--java` or `--go`, inspect `index_status.java_unresolved_calls` or `index_status.go_unresolved_calls`. Each field is null when disabled or when the index predates support. Refreshing with the compiler enabled rebuilds older extraction data. An enabled compiler with no visible gaps reports zero and an empty sample list.

Each compiler invocation covers one language within the [selected scope](#choose-a-compiler-scope). Java source sets can further separate invocations and miss calls across groups.

Each language follows the TypeScript evidence contract above. The total counts every visited unresolved source site once, including nested calls and repeated calls on one line. Argument and return analysis do not count sites again. Each file retains its first 25 samples in syntax traversal order. Status filters by repository and language before summing counts and taking up to 25 samples in path order. Each report sets `truncated` when its count exceeds the returned sample size. Any truncated visible report also sets the overall flag. Gaps add no edges, parse errors or `unresolved_targets`.

- Java counts unresolved invocations after checking local declarations and any explicitly supplied library signatures. Local overloads use the selected signature. A call to an interface, abstract or native method links to that declaration, and `java_overrides` links each implementation to it. Impact then follows a changed implementation to callers of the interface. This lists every possible implementation, not the one chosen at run time. Missing symbols and methods outside the configured inputs, including JDK methods, have `no_declaration`. Constructor calls, method references and synthetic invocations such as implicit `super()` are excluded.
- Go counts calls in parsed production and test files, including package initializers and function literals. Only named function bodies supply caller scopes for graph edges. Direct functions and concrete methods require a local body. Interface methods and bodyless functions have `no_body`. Missing identifiers or selectors have `no_declaration`. Function variables, indexed function values and other indirect calls have `unsupported_declaration`. A bracketed call resolves only when go/types confirms instantiation. Samples can name the base identifier of an indexed expression. Built-ins and conversions recognized by go/types are excluded.

Locations use normalized line endings and one-based UTF-16 columns. Supply the sample's path, line and original file digest to `get_evidence`. Editing that file invalidates the digest. Editing a different declaration can change the result while the caller digest stays the same. Compiler recovery can miss calls or misclassify incomplete code, especially conversions involving unknown types. Counts describe static resolution within the supplied snapshot and cannot establish runtime dispatch.

## Additional Java and Go coverage

See the engineering appendix for [further java and go regression cases](REGRESSIONS.md#further-java-and-go-regression-cases).
