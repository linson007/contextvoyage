# 13 · Engineering and operational readiness

**Recommendation** — Keep the current application architecture for the next iteration. Fix the demonstrated report-finalization problem, then isolate indexing work that scales with the whole workspace. Require evidence from an operated pilot before introducing mandatory release controls.

## Maintainability

- The top-level Python package alone has 141 tracked Python files and 47,475 lines including comments and whitespace. [engine.py](../../contextvoyage/engine.py) has 1,648 lines spanning schema setup, refresh, CLI assembly and dispatch. [hub.py](../../contextvoyage/hub.py) has 1,504 and [graph.py](../../contextvoyage/graph.py) 1,413. The 3,050 lines in [web.js](../../contextvoyage/web.js) account for over half of the 5,998 lines in the top-level web JavaScript files. Use measured change cost to prioritize refactoring.
- The generated CLI and site schema tables are a good reuse pattern. In contrast, the sequence “construct report, finalize summary, attach baseline” crosses modules and permits [inconsistent results](11-hybrid-indexing.md). Put the final consistency step behind a single callable with unchanged external shape. Add contract tests before separating parser construction from execution.
- For a language addition use one checklist covering file recognition, optional dependencies, parser failure, scopes, relation provenance, stale caller deletion, editor paths, dashboard coverage, client schema, negative controls and a clean-rebuild comparison. The existing [contributor guide](../../CONTRIBUTING.md) covers much of this. Add one worked narrow example and name the owning modules.
- Improve the fast feedback loop. Separate core, language/toolchain, integration and release gates in contributor output. Report skips by missing capability. A green minimal suite alone leaves substantial optional behavior untested.

## Verification ledger

| Check | Outcome on this checkout |
|---|---|
| Core-only Python 3.13.7, source suite | 1,278 discovered, 831 passed, 447 optional skips. The current checkout was imported, with a clean wheel environment providing the interpreter. |
| Expanded suite | 1,278 discovered, 1,277 passed, one DuckDB skip. The entire 12-test context-next module then passed with DuckDB installed, covering the skipped case. |
| Initial sandbox run | 13 local socket permission errors and 117 skips. The expanded rerun had local socket access, Go and semantic dependencies. No application edits were needed. |
| PostgreSQL | All 47 tests in the hub module passed with a disposable PostgreSQL 16 container configured. Other individual fixtures may still exercise SQLite. Container stopped after use. |
| Browser, docs and editor | Private dashboard including setup, organization and compiled checks passed. Authenticated portal fixture and all 51 local site pages passed. 2,064 references and 45 MCP schemas checked. Six automation and two editor tests passed. |
| Packaging | A clean Git archive produced the wheel and source archive. [Distribution verification](../../scripts/check_dist.py) passed including installed CLI and Compact evidence. [PyPI comparison](evidence/published.json) verified the wheel checksum and all 175 uncompressed entries. |
| CI tooling | Pinned Ruff syntax and F checks passed on package, tests and benchmarks. 151 files passed the package and selected benchmark/test format check. Targeted mypy passed on 15 files with untyped-body notes. JavaScript syntax checks passed. |
| Release performance | [Six local checks](evidence/release.json) were inside the preferred targets. Compact is just 34 bytes below the 6,000-byte target. |
| Reproduction failures | [Historical paths](02-website-and-documentation.md#broken-historical-replay-d1) were wrong. Running npm inside the original compiler folder and preserving JAVA_HOME fixed the comparison setup. A first Explore run lacked Go. A clean install test incorrectly supplied a client with status and was corrected. |

## Operational posture

[Release policy](../../CONTRIBUTING.md#publish-to-pypi) and [publishing workflow](../../.github/workflows/publish.yml) separate verification from the publishing identity. A push to main may release every new first-parent commit. This assessment did not stage, commit, push, stamp a version, change a chart or alter an index format. No staged-change or release-only commands were applicable.

The [deployment guide](../../architecture/DEPLOYMENTS.md) restricts the directory and optional mutable review portal to one query replica. Independent read replicas require appropriate snapshot affinity. Check publication freshness separately from a live process and a recent replica sync. The configured maximum sync age can allow serving a last-good graph. Choose a positive threshold for the intended operational policy and test how the proxy treats unready replicas.

For an upgrade, freeze writes, record expected repository heads and policy versions, back up directory, review history, hub and required configuration separately, then follow the [upgrade](../../architecture/READINESS.md#upgrade-and-rollback) and [restore](../../architecture/DEPLOYMENTS.md#verify-and-roll-back) guides. Verify a known citation, negative grant case and old/new revision through CLI, MCP and browser before reopening traffic. Roll back on missing coverage, divergent decisions, stale evidence or failed access checks. Record recovery time and acceptable data loss with the service owner.

## Limits

This host was macOS arm64 with Node 26, Python 3.13, JDK 21 and temporary Go 1.27.5. No independent Linux or Python 3.9 run, coverage percentage, production deployment, live Kubernetes failover, multi-day soak, external SSO, independent browser accessibility certification or public release was performed. Compose and Helm fixtures validate configuration. They do not establish running-cluster availability.
