# 06 · Language support and limits

**Key result** — All eight languages located the requested declaration. With the language dependencies present and compilers disabled, two of eight linked the original cross-file caller. Enabling applicable compiler helpers raised that to six of eight. These fractions describe only these eight examples. Project-wide recall remains unknown.

## Controlled experiment

[Fixture source](evidence/languages.py) · [13 outcomes](evidence/languages.jsonl) · [Compiler guide](../../architecture/COMPILER.md)

Each example declares `quoteCost` and calls it from another file. We record the exact caller line and relation, replace the invocation with a constant, leave the original spelling in a comment and compare the refreshed edge table and selected answer fields to a clean rebuild. The C# static-class example is an additional control. No source projects were executed.

| Language | Grammar or native only | Strongest tested result | Replacement and clean rebuild | Maturity for this task |
|---|---|---|---|---:|
| Python | Linked | `py_calls` | Equal | 3 |
| Java | Unresolved, compiler disabled | `java_calls` with JDK | Equal | 3 |
| TypeScript | Unresolved, compiler disabled | `ts_calls` with Node helper | Equal | 3 |
| JavaScript | Unresolved, compiler disabled | `ts_calls` with Node helper | Equal | 3 |
| Go | Unresolved, compiler disabled | `go_calls` with Go | Equal | 3 |
| Rust | Linked declared module | `rust_calls` | Equal | 2 |
| C# | No visible caller for static method on ordinary class | `cs_calls` only after making its class static | Equal | 2 |
| Kotlin | Declaration, unresolved, empty gaps | No Kotlin compiler path | Equal | 1 |

No control retained a spurious caller. Equal results after replacement can also reflect an originally missing link. A passing rebuild comparison establishes consistency for that fixture only. Ratings are reviewer judgments combining the probes and existing regression suites. Scale 0 unsupported, 1 extraction, 2 useful subset, 3 common tested cases, 4 broad production evidence, 5 independent validation across representative projects. No language was assigned 4 or 5 from these tests.

**C#** — The documented [static class constraint](../../architecture/INJECTION.md#c-sharp-static-calls) explains the miss. The same ordinary-class example produces `no_visible_callers` and an empty gap list. In [dotnet_calls.py](../../contextvoyage/dotnet_calls.py), both the containing class and the member must be static for this cross-file path. Expose that limitation in the result. Test qualified imports, shadowing, conflicting overloads, partial classes and multiple projects before broadening resolution.

**Kotlin** — The example found the method but could not establish its caller. Mark the declaration-only boundary explicitly and offer a literal search follow-up. Validate package imports, extensions, overloads and Java interop before advertising typed reachability.

## What the broader implementation covers

This second matrix maps evidence sources. A blank claim would imply more certainty than the available test data. “Unrated” means no same-task cross-language measurement here.

| Area | Evidence in this checkout | Important boundary |
|---|---|---|
| Symbols, types and inter-file calls | [Python](../../tests/test_py_links.py), [JVM](../../tests/test_java_receivers.py), [TS and JS](../../tests/test_compiler.py), [Go](../../tests/test_go.py), [Rust](../../tests/test_rust_links.py), [SCIP](../../tests/test_scip_manifest.py) | Syntax, locally resolved calls and externally indexed definitions have different provenance. Resolution is sensitive to grouping, imports and revisions. |
| Frameworks and APIs | [FastAPI, NestJS, .NET](../../architecture/INJECTION.md), [Spring](../../architecture/SPRING.md), [Go gRPC](../../tests/test_service_links.py), [HTTP clients](../../tests/test_dotnet_http.py) | A route match can be a candidate. Runtime registration, dispatch and actual network delivery require other evidence. |
| Events, schemas and jobs | [Event contracts](../../tests/test_event_contracts.py), [Kafka and changes](../../tests/test_consumer_review.py), [Spring Batch and XML](../../architecture/BATCHES.md) | Dynamic topics, generated names, wildcards and environment overrides need explicit unresolved controls. |
| SQL, ORM and mappings | [Database tests](../../tests/test_database.py), [MyBatis and Python](../../architecture/DATABASE.md) | Separate a literal column read from possible wildcard use and a dynamic query. |
| Configuration, manifests and ownership | [Coverage](../../tests/test_workspace_coverage.py), [Spring properties](../../tests/test_spring_context.py), [service mapping](../../tests/test_service_context.py) | YAML, XML, CODEOWNERS and dependency declarations can contribute evidence without establishing executable source coverage. General infrastructure-as-code support is unrated. |
| Suggested tests | [Selection](../../contextvoyage/test_selection.py), [consumer review](../../tests/test_consumer_review.py) | Test discovery is advisory. Benchmark affected tests independently from whether a test passed. |

**Next validation** — Freeze a grid by language, framework, compiler mode and repository layout. Include at least 20 positive and 20 similar negative cases per priority cell plus a held-out repository. Score exact sites, extra targets, abstentions, stale links, source availability and test recommendation precision separately. Keep unsupported cells visible. Require the old negative controls to remain clean and publish confidence intervals before changing a maturity grade.
