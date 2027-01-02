# Contributing to ContextVoyage

[Run local tests](#run-locally) · [Check parser changes](#submit-a-change) · [Build the site](#publish-documentation) · [Prepare a commit](#before-each-commit) · [Verify a release](#check-a-release)

Use synthetic repositories and redacted examples. Report sensitive issues through the [private reporting process](SECURITY.md).

## Repository layout for contributors

Use the [developer reference](architecture/DEVELOPER.md) to look up index tables, source files and detailed query diagrams.

| Directory | Responsibility |
| --- | --- |
| [contextvoyage](contextvoyage) | CLI, indexing, analysis, MCP tools, gateway and synchronization |
| [contextvoyage/compiler](contextvoyage/compiler) and [contextvoyage/providers](contextvoyage/providers) | Optional language helpers and external graph integrations |
| [tests](tests) | Unit and integration tests with shared fixtures in support.py |
| [benchmarks](benchmarks) | Reproducible workloads and incident cases |
| [example](example), [demo](demo) and [examples](examples) | Minimal Python workspace, multilingual workspace and import samples |
| [architecture](architecture) | Product walkthrough, design decisions and operational limits |
| [scripts](scripts) and [requirements](requirements) | Release checks and optional dependencies |

## Run locally

From the repository root, run the core suite with Python 3.9+ and SQLite. CI runs the core suite on Python 3.9 on Linux and the expanded suite on Python 3.13 on Linux and macOS.

```sh
python3 -m unittest discover -v
python3 -m unittest tests.test_gateway -v
python3 -m scripts.check_docs
```

Use Python 3.13 for the expanded suite. Node with npm, Go and a JDK enable compiler checks. Look at the skipped tests to see which integrations ran.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[languages,http,regex,scip]'
(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)
python -m unittest discover -v
python -m benchmarks.benchmark_incidents
```

The [compiler regression appendix](architecture/REGRESSIONS.md) records source cases and refresh coverage.

For [Kotlin JVM calls](architecture/COMPILER.md#kotlin-jvm-calls), install a JDK and a complete Kotlin compiler. Test the standalone `lib/` and Homebrew `libexec/lib/` layouts where available. Check that both JARs come from the same installation. Run `python3 -m unittest tests.test_kotlin_calls tests.test_agent_sites` and `CHECK_KOTLIN=1 node site/check-compiled.cjs` with those tools on PATH. Repeat with `CHECK_KOTLIN=syntax` to verify the compiler-off badges on a normal replica. The enabled run also checks compact word storage. For [compact replica changes](architecture/OPERATIONS.md#compact-a-read-only-replica) run `python3 -m unittest tests.test_compact_replica` and the [paired storage benchmark](architecture/READINESS.md#compare-refresh-and-storage). Check permissions, sort order, publication failure and recovery before comparing speed.

See the [compiler](architecture/COMPILER.md), [semantic search](architecture/DISCOVERY.md) and [provider](architecture/PROVIDERS.md) guides for optional setup.

For deployment changes run `python3 -m unittest tests.test_enterprise_deployment tests.test_enterprise_transfer`. Install the identity extra for signed fixtures. With Compose and Helm available, these tests render manifests without contacting a cluster. Follow the [disposable Commerce rehearsal](architecture/DEPLOYMENTS.md#docker-compose-on-a-laptop) for real PostgreSQL, HTTPS and grants. Use a unique project name, ports, image tag and private configuration outside Git. Only set `CONTEXTVOYAGE_TEST_POSTGRES` to a disposable database dedicated to tests. The hub suite clears its tables.

## Submit a change

Include a focused regression test and explain how to reproduce the issue. For extraction changes, include both an expected relationship and a similar case that should stay unrelated. Check incremental indexing against a fresh index and review the index format version when changing stored data. For MCP changes, update the [user guide](GUIDE.md) tool table and test restricted access.

Run `git diff --check` before submitting. Include the commands you ran and any skipped integrations in your pull request. Keep databases, credentials, private source and local agent settings out of commits.

## Before each commit

Use a full Git checkout. Read [AGENTS.md](AGENTS.md) for the repository checklist. Run `python3 scripts/release.py --next` and stage the updated `contextvoyage/__init__.py` and `deploy/helm/contextvoyage/Chart.yaml` with your changes. Repeating the command before committing yields the same version. Use `--stamp` to prepare the current commit for a build. Run `python3 -m unittest scripts.test_automation` to test the checks without uploading anything.

Run `python3 -m scripts.check_changes` against staged files. CI compares the PR or main push with its base. Application, deployment and packaging changes require a guide or changelog update, or a reason in the commit message. For example, preview an internal refactor with `python3 -m scripts.check_changes --reason "Refactors internal helpers without changing output"`. Add a blank line after the commit summary and include the following trailer.

```text
Docs-impact: Refactors internal helpers without changing output
```

Preserve that trailer on squash merges. The check flags missing review evidence. Reviewers still need to confirm that examples and claims match behavior.

## Check a release

In a clean checkout with the virtual environment active, build the source distribution and wheel, then check the archive contents and smoke-test the wheel in an isolated environment. CI also runs the core suite from the extracted source distribution.

```sh
python -m pip install build
python -m build
python scripts/check_dist.py
```

Keep the fixture list in MANIFEST.in current when adding sample files. The distribution check verifies local link targets in the archived README, main guide, setup prompt, gateway and security guides, changelog and VS Code instructions. The archive includes the editor source and tests. Use a full checkout for contributor workflows, site sources and CI configuration. Review the [release and rollout checks](architecture/READINESS.md) before deploying.

## Publish documentation

The [project site](https://linson007.github.io/contextvoyage/) is built from this checkout. Edit the [user guide](GUIDE.md), gateway, security or contributing guide, or any top-level Markdown file in [architecture](architecture). Stage new architecture guides, screenshots and reviewed benchmark reports before building. The builder rejects untracked local link targets and pins evidence to the build commit. Verify report links again in a clean checkout. The site discovers them with `git ls-files`. Add an entry to `groups` in [the site builder](site/build.mjs) for a specific navigation section. When adding a level-two heading to the user guide, assign it to a section in `guideSections`. Check the outline and add a search test in `site/check.cjs` for any new task shortcuts. Each guide’s **View source** link points to the commit used to build the site.

The [video walkthrough](https://linson007.github.io/contextvoyage/how-it-works.html) uses the Commerce sample. The site build and video renderer run `python3 -m scripts.site_tour` against disposable checkouts. The script checks the route lookup, staging timeout, Explore caller and suggested test. It compares Explore and Review subscriber citations with and without Warehouse. Use the checked sample fields for the public example and keep full responses and local paths out of the site. Edit the chapters in `site/tour.mjs`. With site dependencies, Chrome and FFmpeg with libx264 installed, run `node site/render-tour.mjs` to regenerate `site/tour.mp4` and `site/tour.png`. Inspect all six chapters before rebuilding. Pages uses the checked-in media. Set `TOUR_SHOTS=1` during the site browser check to save desktop and phone previews under /tmp.

The [agent playground](https://linson007.github.io/contextvoyage/playground.html) replays nine Commerce requests checked by `scripts.site_tour` and reuses the Git comparisons from `scripts.dashboard_demo`. Keep the question, CLI command, MCP arguments and explanation in `site/playground.mjs` aligned with the sample. Verify each source link against the pinned checkout and keep `site/playground.js` free of network calls. The site browser checks cover playback, reduced motion and request formats.

The MCP reference uses the full registry, the Explore, Review and Compact profiles and argument schemas from [graph.py](contextvoyage/graph.py). Include every input name in the user guide table. The documentation check compares its Inputs column with the registry. Site search indexes guide headings, selected demo tasks, MCP arguments and flags from fenced shell examples. Search for a flag such as `--gate-on` or combine a tool name with a field, such as `impact_summary --expected_generation`. Keep the notes on argument combinations in `site/build.mjs` aligned with runtime validation.

The site renders the [VS Code guide](editors/vscode/README.md) and [agent setup prompt](setup.md) as HTML. It also copies `setup.md` verbatim for agents. Use absolute project site URLs for links from the raw prompt to other guides. Run `node --test editors/vscode/extension.test.js` for the editor commands. The browser suite checks the command titles against the extension manifest.

The [Enterprise dashboard](https://linson007.github.io/contextvoyage/enterprise-dashboard.html) and [review portal](https://linson007.github.io/contextvoyage/review-portal.html) share one synthetic release. Keep `site/portal-preview.js` read-only and cover all portal tabs in `site/check.cjs`. The build removes the login form and blocks network calls inside the sample frames.

The [public dashboard](https://linson007.github.io/contextvoyage/dashboard.html) reuses the local dashboard HTML, CSS and JavaScript. [The build script](scripts/dashboard_demo.py) creates a disposable Commerce workspace and exports sample query results. Keep the [browser adapter](site/preview.js) and [site checks](site/check.cjs) aligned with changes to the dashboard. Never substitute a developer workspace for the public sample.

For every major feature, operational change or migration, add a dated section at the top of [project updates](CHANGELOG.md). Link to the affected guides and include any required upgrade steps. The newest versioned heading appears on the homepage. Use a single H1 per guide and relative Markdown links. Put public screenshots under `architecture/` and reference them from a guide.

With Node 24 or newer, npm and Python 3.13, run these commands from the repository root.

```sh
python3 -m scripts.check_docs
npm ci --prefix site --ignore-scripts
npm run build --prefix site
python3 -m http.server 8000 --directory site/dist --bind 127.0.0.1
```

Open [the local preview](http://127.0.0.1:8000/). With Chrome installed and the preview running, use `npm run check --prefix site` in another terminal to check the layout, navigation, search and diagrams. The Pages workflow checks pull requests and runs inside Tests on pushes to `main`. It regenerates the Commerce screenshots in its disposable checkout before publishing the site. The browser tests compare the public navigation against the local view registry and explicit local-only exceptions. You can rerun the Pages workflow manually on `main`. Build output and local databases stay out of Git.

Include an `accTitle` and `accDescr` with every Mermaid diagram. The normal browser suite checks diagram descriptions, keyboard scrolling in both directions after resizing, browser shortcuts, zoom and a touch journey from the homepage to a caller on an emulated 390-pixel phone. Set `TOUCH_PREVIEW` to a temporary PNG path to inspect the tap target. The test serves the linked source line locally. The optional checks below exercise the loopback preview. The axe checker reports one row per page and width. Guidepup simulates navigation of five replay states, including a failed parse and a scope change. Both stay outside the site bundle. Review incomplete rules and test with a real screen reader separately. The touch test checks 44-pixel graph controls, both zoom directions, Fit and a tap from the cancellation topic to the Orders file.

```sh
audit=$(mktemp -d)
npm install --prefix "$audit" --ignore-scripts --no-audit --no-fund \
  axe-core@4.10.3 @guidepup/virtual-screen-reader@0.38.0
NODE_PATH="$audit/node_modules" node site/check-accessibility.cjs http://127.0.0.1:8000/
node site/check-diagram-contrast.cjs http://127.0.0.1:8000/
NODE_PATH="$audit/node_modules" node site/check-speech.cjs http://127.0.0.1:8000/
NODE_PATH="$audit/node_modules" AUDIT_COMMERCE=1 node site/check-dashboard.cjs
NODE_PATH="$audit/node_modules" AUDIT_COMMERCE=1 node site/check-portal.cjs
```

The diagram check uses Chrome software rendering at 1,366 and 360 pixels. It expands scroll areas for capture and compares label fill and opacity with the background where pixels change as the ink is hidden. It checks the guide diagrams and the Playground prompt mark. Inspect any missing samples or ratio below 4.5. Layout, reading order, captions and other manual findings still need separate review.

The last two commands add axe checks to [private Commerce states](#dashboard-and-release-checks). Install the identity and language extras first. These fixtures provide their own loopback servers. They do not read the published demo.

The browser suite also checks both **Copy** buttons under [Review two repositories](GUIDE.md#review-two-repositories). To follow that path through a real install, build one trusted local wheel, install uv and leave the local preview running. The optional rehearsal installs the supplied wheel offline in a new temporary home. It compares both copied blocks with the expected commands, then runs only fixed argument lists. It checks the caller, both folder selections, a removal and a parse failure.

```sh
wheel=$(python3 -c 'from pathlib import Path; wheel, = Path("dist").glob("*.whl"); print(wheel.resolve())')
FIRST_USE_WHEEL="$wheel" npm run check --prefix site
```

For a terminal-only rehearsal run `python3 -m benchmarks.benchmark_onboarding --wheel "$wheel"`. Its first-citation time includes the local wheel installation and four CLI processes. It excludes downloading software, installing prerequisites and reading or choosing commands. Measure those with actual newcomers before drawing conclusions about onboarding time.

To run the same site suite in WebKit or Firefox, use the engines pinned by the site's Playwright dependency. Keep the preview running. WebKit on macOS uses Option-Tab to reach links. For Firefox the tested host is Linux with its browser dependencies installed. Both engines exercise the setup copy handler with an in-memory clipboard. Chrome checks native clipboard access. The two-repository rehearsal always captures its own writes.

```sh
export PLAYWRIGHT_BROWSERS_PATH="$(mktemp -d)"
node site/node_modules/playwright-core/cli.js install webkit firefox
SITE_BROWSER=webkit npm run check --prefix site
SITE_BROWSER=firefox npm run check --prefix site
```

## Dashboard and release checks

Run `npm ci --prefix site --ignore-scripts` and `node site/check-dashboard.cjs` with Chrome installed. Set `PYTHON` to an absolute interpreter path to test a specific environment. The check creates and removes its own temporary workspace. It includes `node site/check-setup.cjs` for browser setup, local Git discovery and repository assignments in both deployments.

With the identity extra installed, run `node site/check-portal.cjs` to exercise both authenticated portals against disposable identities and an in-memory ASGI fixture. The public demo reuses the portal UI with read-only sample responses. It has no authenticated backend. With the language extra and TypeScript compiler installed, `node site/check-compiled.cjs` follows the caller, specification and Java handler in a published replica. The dashboard suite includes that check and `node site/check-organization.cjs`, which creates a temporary organization, imports a synthetic Git catalog, indexes three Commerce repositories and checks the Teams selector.

To check the [portal download and local comparison](architecture/ENTERPRISE.md#use-the-private-dashboard) together, run `python3 -m benchmarks.benchmark_published_review --browser` with Chrome, the site dependencies, Git and the identity extra. Add `--cli /absolute/path/to/contextvoyage` to exercise a trusted installed build. The browser downloads a fresh file in each of three independent sessions with different grants, then passes it to the temporary dashboard over loopback. All portal requests use an in-process Commerce fixture. The checker requires 2, 1 and 0 published callers respectively and 0 local callers for the private proposal. It compares the saved database before and after, and rejects requests to any other destination.

To refresh the tracked screenshots, use the bundled disposable Commerce sample. The dashboard, Connections, API and events catalog, batch and export catalog, file review and architecture map show the local dashboard, including local-only navigation. The workspace editor uses portable sample paths. The consumer review shows both prior event subscribers and the suggested test. The change review shows the offline HTML report generated from the same synthetic workflow. Inspect the images before committing them, then rebuild the site.

```sh
PREVIEW=architecture/dashboard.png \
FILE_PREVIEW=architecture/file-review.png \
MAP_PREVIEW=architecture/architecture-map.png \
CHANGE_PREVIEW=architecture/change-review.png \
CONSUMER_PREVIEW=architecture/consumer-review.png \
BATCH_PREVIEW=architecture/batch-exports.png \
API_PREVIEW=architecture/api-events.png \
DATABASE_PREVIEW=architecture/database.png \
DEPENDENCY_PREVIEW=architecture/dependency-map.png \
CONNECTIONS_PREVIEW=architecture/connections.png \
DIRECTORY_PREVIEW=architecture \
SETUP_PREVIEW=architecture/browser-setup.png \
WORKSPACE_PREVIEW=architecture/workspace-management.png \
node site/check-dashboard.cjs
```

To refresh the event payload screenshot, serve the site on port 8000 as described above and run the following commands. Inspect both images before staging the desktop screenshot and rebuilding the site.

```sh
DEMO_SHOTS=1 npm run check --prefix site
cp /tmp/contextvoyage-payload-1350.png architecture/event-payload.png
```

The [enterprise replay](architecture/ACCURACY.md#enterprise-dashboard-study) runs the private dashboard on pinned public repositories. Keep source checkouts, dashboard state and browser URLs out of the public demo. Freeze the manifest before scoring and record any later label corrections. Use fresh projects for independent follow-ups.

Run `python3 -m benchmarks.benchmark_schema_history --fetch --strict` for the [historical schema comparisons](architecture/ACCURACY.md#historical-schema-changes). Keep the pinned parent, child and expected differences together. Do not commit upstream source files.

Run `python3 -m unittest tests.test_database` for SQL and ORM extraction, MyBatis, grants and refresh. Use the [pinned MyBatis replay](architecture/DATABASE.md#mybatis-sample-study) for a second check on a public checkout with the language extra.

See the [event benchmarks](architecture/ACCURACY.md#public-event-benchmark) to replay the pinned Kafka samples. To reproduce the additional call-site sample, install `h11==0.16.0` and `packaging==26.4` in a disposable environment and run `python -m benchmarks.benchmark_fresh_sites`. The first run found 9 of 10 manually labeled calls and 0 of 10 named distractors. The existing function-call scorer missed the SpecifierSet constructor at packaging/requirements.py line 153. These are selected sites in installed distributions outside the earlier benchmark set. They do not establish repository-wide precision or recall.

For the [frozen source evaluation](architecture/ACCURACY.md#frozen-source-validation), use a full checkout of `v1.1.29` and run `python3 -m benchmarks.benchmark_frozen --fetch --frozen --dashboard`. Keep the original manifests and observations unchanged. Record label corrections separately. The runner checks the analyzer fingerprint before and after scoring. Local checkouts can be reused with `--root`.

On the current checkout, run `python3 -m benchmarks.benchmark_frozen --fetch --mounted --dashboard --strict` for the [development replay](architecture/ACCURACY.md#resolution-replay). The runner derives Directus prefixes from the pinned application before indexing. Inspect both `original_exact_matches` and `exact_matches`. Strict checks apply to the mounted comparison. Keep new reports separate from the original results.

For the [published bytecode study](architecture/ACCURACY.md#published-bytecode-validation), use JDK 21 with `javap`, Python 3.13, the language extra, Node, Chrome and site dependencies. Run `python3 -m benchmarks.benchmark_bytecode --fetch --dashboard`. Use `--frozen` in the original release checkout. The [reference generator](benchmarks/bytecode_reference.py) reads only pinned source and published bytecode. Keep first-run results and labels immutable. Record changes after inspecting predictions separately.

For the [Spring injection study](architecture/ACCURACY.md#spring-injection-validation), use the same JDK, parser and browser setup as the receiver study. Run `python3 -m benchmarks.benchmark_spring --root /tmp/dv-spring-projects --fetch --dashboard --strict`. Omit `--fetch` to reuse clean checkouts. Preserve the source labels, injection and provider citations and dynamic factory controls when checking later changes.

For the [receiver and visibility study](architecture/ACCURACY.md#java-receivers-and-module-visibility), use JDK 21, Python 3.13 with language parsers, Node, Chrome and the site dependencies. Run `python3 -m benchmarks.benchmark_receivers --root /tmp/dv-java-projects --fetch --dashboard --strict`. Omit `--fetch` to reuse clean pinned checkouts. Keep the label digest and first report unchanged. Write subsequent results separately. Strict mode checks each selected target, local source visibility, file errors and any requested browsers. Unresolved calls elsewhere in the projects remain visible.

For the [dispatch evaluation](architecture/ACCURACY.md#java-dispatch-validation), use the pinned OPAL JCG checkout. Run `python3 -m benchmarks.benchmark_dispatch /path/to/JCG`. Preserve required and prohibited targets, extra candidate counts and the first measurement. Keep individual review forms and identifying data private. Run `python3 -m benchmarks.benchmark_java_build /path/to/enterprise /path/to/bytecode` for the [build coverage counts](architecture/ACCURACY.md#java-build-coverage). The first directory must contain the pinned Java projects from the enterprise and holdout suites. The second contains the three bytecode checkouts and `jars`.

On a heavily loaded host, set `DV_BENCH_TRACE=1` to inspect dashboard phases. If a dashboard action times out while indexing or loading a large workspace, repeat that project with `DV_BENCH_SLOW_HOST=1`. This allows 120 seconds per browser action instead of 30. Report the retry. It changes no source, layout or timing benchmark assertions.

## Check running Spring contexts

Use JDK 21, Python 3.13 with the language extra, Chrome, Node and site dependencies. Read the [runtime protocol and limitations](architecture/ACCURACY.md#spring-runtime-validation), [probe](benchmarks/ContextProbe.java) and [input pins](benchmarks/runtime_sites.json) first. The `--run` option executes two open-source Spring Boot applications. Use an unprivileged disposable environment without credentials. The upload sample clears and creates a directory under the temporary working directory. Neither sample needs a listener. The temporary directory is not a security sandbox.

```sh
root=$(mktemp -d)
python3 -m benchmarks.benchmark_spring_runtime --root "$root" --fetch --run --dashboard --strict
python3 -m benchmarks.benchmark_injections --root "$root" --fetch --dashboard
```

The first command downloads the pinned Git sources and Maven Central dependencies, checks their digests, compiles with processing disabled and starts both contexts. The second command indexes FastAPI, NestJS and eShopOnWeb without executing their code. Omit `--fetch` to replay clean cached inputs. The launchers write JSON to standard output. Preserve first observations, label subsequent runs separately and report any skipped browser or runtime checks.

## Replay application containers

Review the [observations and limits](architecture/ACCURACY.md#application-container-validation), [pinned inputs](benchmarks/container_sites.json), [launcher](benchmarks/container_runtime.py) and [Dockerfiles](benchmarks/containers/config.Dockerfile) before running. Use a full checkout on a disposable Docker host with BuildKit, JDK 21, Python 3.13 and the language extra. Install the site dependencies and Chrome for `--dashboard`. The release experiment ran on Linux arm64 containers using Docker Desktop. Allow several GB for the image cache.

```sh
root=$(mktemp -d)
python3 -m benchmarks.benchmark_containers --root "$root" --fetch --run --dashboard > "$root/report.json"
```

`--run` is required. The build executes package tools and third-party project files and needs registry access. Do not supply credentials or use a shared production daemon. `--fetch` downloads missing pinned checkouts and the Data Flow server JAR. Omit it to reuse those inputs. A Docker build can still contact registries. Base images, upstream source snapshots and both Spring server artifacts are pinned. The package managers may resolve different transitive dependencies on a new build. See [security precautions](SECURITY.md).

The probe starts each application with no host mounts, published ports or external networking, a read-only filesystem and a writable temporary directory. Docker removes the running containers after exit. Images and build layers can remain on the disposable worker. The private dashboard runs separately on the host. The runner compares the analyzer digest before and after the experiment. Output includes only selected observations and aggregate index information. Preserve the first report. Use a separate output file when testing changes.

The default command checks execution, source integrity, runtime controls and any requested browser checks. For active Spring cases, `factory_source` comes from the runtime factory class and method. Inspect `original_label_agrees` separately. Two Config Server observations correct the original source label, which remains in the frozen manifest for comparison. Inspect each `outcome` for accuracy. Adding `--strict` also requires all active bindings to match and all inactive controls to remain unselected. It exits nonzero for the documented unresolved cases.

To reproduce the [paired Spring comparison](architecture/ACCURACY.md#spring-factory-inventory-replay), keep the default result and rerun the same pinned inputs with registration assistance.

```sh
python3 -m benchmarks.benchmark_containers --root "$root" --run --dashboard \
  --with-factories --strict > "$root/assisted.json"
```

The second command requires the same Docker setup. It generates a separate private inventory for every configuration and checks the dashboard label. The probe captures factory metadata separately from the dependencies used for scoring. The result applies only to assisted inference.

To check the [closed-world model](architecture/ACCURACY.md#spring-closed-world-replay) against the same running applications, omit registration assistance. The probe supplies reference labels only. Keep a separate output file.

```sh
python3 -m benchmarks.benchmark_containers --root "$root" --run --dashboard \
  --closed-world --strict > "$root/closed.json"
```

For the separate [ASP.NET route replay](architecture/ACCURACY.md#aspnet-route-validation), use the same prerequisites and isolation. The [probe image](benchmarks/containers/ApiProbe.Dockerfile) builds Web and PublicApi separately using the same eShopOnWeb snapshot. Pass `--strict` to reject any missing or extra method and path pair.

```sh
root=$(mktemp -d)
python3 -m benchmarks.benchmark_aspnet --root "$root" --fetch --run --dashboard --strict > "$root/routes.json"
```

## Replay typed HTTP clients

Run the [eShop source check](benchmarks/benchmark_aspire.py) from the full ContextVoyage checkout with the C# language extra. The command uses Git, Python and the dashboard browser dependencies. It does not build eShop or require Docker. Omit `--fetch` to reuse a clean pinned checkout named `eShop` under `--root`.

```sh
root=$(mktemp -d)
python3 -m benchmarks.benchmark_aspire --root "$root" --fetch --dashboard --strict > "$root/aspire.json"
```

## Check a local release candidate

Use a trusted checkout, Git and a private temporary directory. Run with Python assertions enabled. The compatibility script imports both versions and checks parser contracts, MCP profiles, the sample's default outputs and error exits. For the caller grid install the language extra, JDK, Go and the pinned TypeScript helper. The optional Roslyn check needs a local `mcr.microsoft.com/dotnet/sdk:8.0` Docker image. It runs offline. Keep Kotlin in the grid to check its syntax-only warning.

```sh
trial=$(mktemp -d)
mkdir "$trial/base"
git archive 6e363ea contextvoyage | tar -x -C "$trial/base"
python3 -m benchmarks.benchmark_cli_compat --baseline "$trial/base"
python3 -m benchmarks.benchmark_caller_matrix
python3 -m benchmarks.benchmark_caller_matrix --syntax
python3 -m benchmarks.benchmark_caller_matrix --kotlin
python3 -m benchmarks.benchmark_caller_runtime --run
python3 -m benchmarks.benchmark_csharp_static
python3 -m unittest tests.test_published_review tests.test_refresh tests.test_explore_session
python3 -m benchmarks.benchmark_client_setup --all-profiles
```

For the last two caller checks, add the [standalone Kotlin compiler](architecture/COMPILER.md#kotlin-jvm-calls). The runtime replay also needs Rust, Node, Python and the cached .NET image. It runs only the fixed, checksum-checked synthetic sources with instrumentation and compares the traces to the index of the original files. Use `--languages py kt` on either command for a subset. The baseline and `--syntax` matrix checks still exercise the Kotlin fallback.

Run [client checks](architecture/AGENT_CONTEXT.md#check-a-project-after-reloading) in a fresh home per profile. Install the identity extra for [one checkout against a signed release](architecture/ENTERPRISE.md#evidence-exchange-v1). The [refresh and storage instructions](architecture/READINESS.md#compare-refresh-and-storage) give the large fixtures and the [recovery rehearsal](architecture/READINESS.md#rehearse-access-and-recovery) covers the SQLite and PostgreSQL stores.

With the three client CLIs installed and approved for the disposable Commerce project, run `python3 -m benchmarks.benchmark_client_setup --clients --all-profiles --claude-loopback`. It exercises the Codex app server directly, scripts one Claude Code MCP request per profile with a local responder and checks Cursor's tool list. This test uses no vendor model to choose tools or answer questions.

For an upgrade and rollback rehearsal, build one wheel from each trusted tree. Use a clean output folder for each because a local candidate can have the same version as the previous package. The runner creates its own virtual environment and performs all installs offline. It checks index reads, three client profiles and the separate project skill upgrade. Use `6e363ea` to test the SQL extractor change and verify that selective refresh waits for a full refresh. Repeat in a fresh directory with `v1.1.85` in place of that revision to check that ordinary indexes still accept a selective refresh in both directions. The rehearsal leaves existing installations alone.

```sh
trial=$(mktemp -d)
mkdir "$trial/previous"
git archive 6e363ea | tar -x -C "$trial/previous"
python3 -m build --wheel --outdir "$trial/before" "$trial/previous"
python3 -m build --wheel --outdir "$trial/after" .
python3 -m benchmarks.benchmark_upgrade "$trial/before"/*.whl "$trial/after"/*.whl
```

For a separate protocol check, build a wheel first. The Python MCP SDK runs only in the test environment and launches four fresh project entries from the installed CLI. It validates discovery and input schemas, checks error recovery, verifies a known caller with a restricted index and tests withholding after a local edit.

```sh
trial=$(mktemp -d)
python3.13 -m venv "$trial/core"
"$trial/core/bin/python" -m pip install --no-index --no-deps dist/*.whl
python3.13 -m venv "$trial/client"
"$trial/client/bin/python" -m pip install mcp==1.30.0 -r requirements/identity.txt
"$trial/client/bin/python" -m benchmarks.benchmark_mcp_sdk "$trial/core/bin/contextvoyage"
"$trial/client/bin/python" -m benchmarks.benchmark_tool_parity "$trial/core/bin/contextvoyage"
```

The second command against the wheel compares every Full tool to its CLI equivalent using disposable Commerce checkouts, a synthetic provider export and a timeout trace. Only `snapshot_info.analyzed_at` is excluded from equality. The core run requires both transports to reject `discover` with the missing-vector diagnostic. Every other call must succeed.

For a language check, install the wheel with the [language dependencies](GUIDE.md#install-it-yourself) and the [compiler helpers](architecture/COMPILER.md) in another environment. Run `"$trial/client/bin/python" -m benchmarks.benchmark_installed_sites /absolute/path/to/ctxv`. It keeps one Explore session open per language through a local edit, refresh, stale-generation request and restore. Add `--older /absolute/path/to/v1.1.85/bin/ctxv` to check that the previous CLI rejects the Kotlin snapshot until a current writer switches it back to syntax mode.

To compare 45 successful calls too, use a separate test environment with the semantic extra and the [cached model](architecture/DISCOVERY.md#try-a-paraphrase).

```sh
python3.13 -m venv "$trial/vector"
"$trial/vector/bin/python" -m pip install -r requirements/semantic.txt dist/*.whl
export CONTEXTVOYAGE_CACHE="$trial/model-cache"
"$trial/vector/bin/python" -I -m contextvoyage.semantic fetch
"$trial/client/bin/python" -m benchmarks.benchmark_tool_parity --semantic "$trial/vector/bin/contextvoyage"
```

The fetch command downloads the two pinned model files into the temporary cache. If you already have a verified cache, export its parent directory containing `minilm` instead and skip the download. The runner checks the files offline and passes the same location to the disposable processes. The wheel verifies the pinned files again before indexing. This comparison concerns transport agreement. Validate the underlying answers independently with the task fixtures below.

### Check a disposable review gateway

Use a **new** [local Commerce Compose pilot](architecture/DEPLOYMENTS.md#docker-compose-on-a-laptop). Stop after the HTTPS check, before shutting down. Keep its shell variables, the checkout's identity extra and the trusted CLI active. These steps register a synthetic version 1 policy on the disposable volume. They enable downloads temporarily. Never run them against an existing installation. Only the SDK step needs the separate client environment above.

```sh
"$trial/client/bin/python" -m benchmarks.benchmark_deployed_review --sdk "$CONTEXTVOYAGE_CONFIG"
python3 -m benchmarks.benchmark_deployed_review --plan > "$trial/plan.json"
docker compose exec -T gateway sh -ec '
  umask 077
  cat > /tmp/commerce-registration.json
  python -m contextvoyage.governance --state /state/private/reviews.sqlite \
    --organization /state/private/organization.sqlite register /tmp/commerce-registration.json
' < "$trial/plan.json"
export CONTEXTVOYAGE_EXISTING_ONLY=true CONTEXTVOYAGE_REVIEWS=true
export CONTEXTVOYAGE_REVIEW_EVIDENCE=false CONTEXTVOYAGE_REVIEW_TOPICS=false
docker compose up -d --no-deps --wait gateway
python3 -m benchmarks.benchmark_deployed_review --disabled "$CONTEXTVOYAGE_CONFIG"
export CONTEXTVOYAGE_REVIEW_EVIDENCE=true
docker compose up -d --no-deps --wait gateway
python3 -m benchmarks.benchmark_deployed_review --enabled "$CONTEXTVOYAGE_CONFIG" \
  --cli "$trial/core/bin/contextvoyage"
export CONTEXTVOYAGE_REVIEW_EVIDENCE=false CONTEXTVOYAGE_REVIEW_TOPICS=true
docker compose up -d --no-deps --wait gateway
python3 -m benchmarks.benchmark_deployed_review --topics "$CONTEXTVOYAGE_CONFIG" \
  --cli "$trial/core/bin/contextvoyage"
export CONTEXTVOYAGE_REVIEW_TOPICS=false
docker compose up -d --no-deps --wait gateway
python3 -m benchmarks.benchmark_deployed_review --disabled "$CONTEXTVOYAGE_CONFIG"
```

Expect two committed citations for the broad grant, zero for Orders alone and zero current consumers in the private proposal. Reconcile four registry reads, two authorized downloads, three download denials and one mismatched grant request in the gateway audit. For live topics expect four successful reads using separate read-only test tokens and three denials including one for the usual pilot token. The release has a synthetic parent pin. Do not use it for approval. Follow the pilot shutdown instructions after testing.

### Check online topic comparisons

Run `python3 -m unittest tests.test_live_topics tests.test_enterprise_deployment`. Install the hub extra and Git. Run `python3 -m benchmarks.benchmark_live_topics` and repeat with `--postgres` when Docker has `postgres:16-alpine`. Use `--cli /absolute/path/to/contextvoyage` to check a matching installed build. The runner creates its own Git repositories, signs publications and starts two temporary HTTPS gateways and a separate recovery process on loopback. It holds an interrupted sync open during concurrent reads. It never uses the operator's registry. Compare each developer result to the independent full rebuild, check both multi-checkout proposals and their unpublished-base controls, account for expected denials and withhold all output during a failed audit write. Keep the small synthetic deadlines separate from a team's actual rollout criteria.

### Score coding tasks locally

Use `python3 -m benchmarks.benchmark_coding_tasks` without options first. This checks the frozen tasks and selected adapters without a model. Run `python3 -m benchmarks.benchmark_explore_session` with `tiktoken==0.12.0` to count prompt tokens for repeated authorized reads. Cache the o200k_base vocabulary before offline runs.

These optional studies use an already provisioned local llama.cpp server on `127.0.0.1:18769` with JSON schema support, reasoning disabled and a 24,576-token context. The guided, patch, evidence and query studies also need the Codex CLI. The harness trusts its own disposable checkout, opens an ephemeral read-only app-server session and calls the MCP server without an account or a Codex model turn. Only the loopback classifier receives the generated evidence.

The Codex test launcher in [benchmarks](benchmarks/) disables apps and plugins for these sessions and allows Git to use only local files. This avoids unrelated plugin checkouts writing to a temporary home during cleanup. Use a CLI that accepts `--disable plugins --disable apps`. Your regular client configuration stays unchanged. Run the eight-project query check without `--model` before collecting measurements. If a run stops, preserve its partial file and the error. Start a fresh comparison when the setup changes.

```sh
trial=$(mktemp -d)
python3 -m benchmarks.benchmark_coding_tasks --model > "$trial/choices.jsonl"
python3 -m benchmarks.benchmark_coding_tasks --summary "$trial/choices.jsonl"
python3 -m benchmarks.benchmark_guided_tasks --prepare > "$trial/packets.json"
python3 -m benchmarks.benchmark_guided_tasks --model "$trial/packets.json" > "$trial/guided.jsonl"
python3 -m benchmarks.benchmark_guided_tasks --summary "$trial/guided.jsonl"
python3 -m benchmarks.benchmark_patch_choices --prepare > "$trial/patches.json"
python3 -m benchmarks.benchmark_patch_choices --model "$trial/patches.json" > "$trial/patches.jsonl"
python3 -m benchmarks.benchmark_patch_choices --summary "$trial/patches.jsonl"
python3 -m benchmarks.benchmark_evidence_sites --prepare > "$trial/sites.json"
python3 -m benchmarks.benchmark_evidence_sites --model "$trial/sites.json" > "$trial/sites.jsonl"
python3 -m benchmarks.benchmark_evidence_sites --summary "$trial/sites.jsonl"
python3 -m benchmarks.benchmark_coding_tasks --labeled > "$trial/adapters.jsonl"
python3 -m benchmarks.benchmark_coding_tasks --model --labeled > "$trial/labeled.jsonl"
python3 -m benchmarks.benchmark_coding_tasks --summary "$trial/labeled.jsonl"
python3 -m benchmarks.benchmark_client_queries
python3 -m benchmarks.benchmark_client_queries --model > "$trial/queries.jsonl"
python3 -m benchmarks.benchmark_client_queries --summary "$trial/queries.jsonl"
```

Preserve the first run. Keep fixed retrieval separate from model choice. The first study supplies arguments for each action, allows one native follow-up and tests predefined replacements at the selected lines. Its generated action labels can differ from the names in the prompt. The second records one answer per query across Git, full file reads, Codex MCP and the brief CLI. The third displays exact action names, shuffles the menu, checks row IDs against source and compares two native choices with the same menu plus Explore. Its 30 matched tasks include 20 prescribed edits and 10 reasons to withhold an edit. The model never runs commands or supplies executable code.

The fourth study holds the query fixed on 60 new tasks, including 24 prescribed edits. It checks the [relationship view](architecture/AGENT_CONTEXT.md#focus-a-model-on-relationship-lines) against the exact same Codex MCP answer. Git context and a full read are additional controls. Review paired outcomes by project and template. The `--labeled` repeat of the first study displays all selectable action names including prefixes. Without `--model` it tries every supplied adapter. Missing provider and trace data can yield tool errors. Keep those separate from a missing adapter. Do not combine results from different menus.

The four recorded responses per question remain the primary comparison. The fourth study also models a host that selects the unabridged answer when the list of relationship lines is empty. It reuses the corresponding original trials. This simulation is a secondary analysis and adds no new model observations.

The query study creates a new Git project and temporary home for every attempt. It measures two reads with model-selected arguments on 32 new tasks. Compare literal search and a single-file read with the same menu plus Explore. A third menu adds query examples. Require exact observed lines and verify 24 prescribed edits against Python syntax trees or SQLite rows. The eight remaining tasks require withholding an edit. Missing names require a search covering that literal across the checkout. Ambiguous definitions require both locations. The report retains query hashes and tool names. No generated code runs.

Run `python3 -m unittest tests.test_benchmark_assessment` to check manifests and scoring offline. Report failed selections, abstentions, unsupported actions, model identity, setup, tokens and wall time. Group repeated templates when interpreting uncertainty. These studies cannot establish independent agent performance in a production account.

### Compare discovery with a known target

Run five separate studies with the local server above. In the first the model selects tools and arguments. In the second the editor supplies the target and relationship. The model selects numbered rows. A fresh read must still agree before the harness checks the prescribed edit. Git receives literal matches plus an alias search. Keep the complete response and surrounding-line controls. The third study reuses the same instructions but the model must select the target using [a focused form](architecture/AGENT_CONTEXT.md#let-the-model-choose-a-relationship).

The fourth study supplies the target, role and [protected files](architecture/AGENT_CONTEXT.md#keep-protected-files-out-of-the-choices) for 30 further projects. Compare filtered sites with the unfiltered menu and with filtered Git, including aliases. Report whether the retrieved rows already give the exact answer and how often the model handles an additional exclusion. Preflight all adapters with known inputs. Do not pool the results or drop failed attempts.

The fifth study compares the [host review helper](architecture/AGENT_CONTEXT.md#withhold-a-decision-without-asking-a-model) with the earlier protected menu, Git with protected rows removed, and accepting every eligible relationship. Use the same assigned target in all four approaches. In 60 of the 120 edits the developer asks to update a single job. Count the 60 controls too. Report how often the model ran, decisions the host withheld, costs per task and per model call, and per-project differences.

```sh
trial=$(mktemp -d)
mkdir "$trial/legacy"
git archive v1.1.85 contextvoyage engine.py pyproject.toml | tar -x -C "$trial/legacy"
python3 -m benchmarks.benchmark_relationships --clients --legacy "$trial/legacy"
python3 -m benchmarks.benchmark_site_choices --clients
python3 -m benchmarks.benchmark_site_forms --clients
python3 -m benchmarks.benchmark_edit_scope --clients
python3 -m benchmarks.benchmark_site_review --clients
python3 -m benchmarks.benchmark_relationships --model --legacy "$trial/legacy" > "$trial/discovery.jsonl"
python3 -m benchmarks.benchmark_relationships --summary "$trial/discovery.jsonl"
python3 -m benchmarks.benchmark_site_choices --model > "$trial/choices.jsonl"
python3 -m benchmarks.benchmark_site_choices --summary "$trial/choices.jsonl"
python3 -m benchmarks.benchmark_site_forms --model > "$trial/forms.jsonl"
python3 -m benchmarks.benchmark_site_forms --summary "$trial/forms.jsonl"
python3 -m benchmarks.benchmark_edit_scope --model > "$trial/scope.jsonl"
python3 -m benchmarks.benchmark_edit_scope --summary "$trial/scope.jsonl"
python3 -m benchmarks.benchmark_site_review --model > "$trial/review.jsonl"
python3 -m benchmarks.benchmark_site_review --summary "$trial/review.jsonl"
```

## Replay source comparisons

Use `python3 -m unittest tests.test_agent_explore tests.test_agent_review tests.test_rust_links` for [coding agent context](architecture/AGENT_CONTEXT.md). The [CodeGraph study](architecture/CODEGRAPH.md) gives the pinned replay commands, task labels, access checks and measurement limits. Run comparisons in a disposable directory. Commit only reviewed aggregates and public question labels. Keep raw tool output, token caches, local indexes and private repositories outside the checkout.

With the [language parsers](requirements/languages.txt), Python 3.14, Chrome and the site browser dependencies installed, run these commands from the ContextVoyage checkout. Use a disposable environment for third-party tools. Repowise writes its own index and setup files, so give it a separate copy. Keep the original Git checkouts clean.

```sh
study=$(mktemp -d)
git clone --depth 1 https://github.com/fastapi/full-stack-fastapi-template.git "$study/template"
git -C "$study/template" fetch --depth 1 origin 7578e890e346fad139e34ce8900fd6b72ef7ccb1
git -C "$study/template" checkout --detach FETCH_HEAD
cp -R "$study/template" "$study/comparison"
uv venv --python 3.13 "$study/rw"
uv pip install --python "$study/rw/bin/python" repowise==0.65.0
(cd "$study/comparison" && "$study/rw/bin/repowise" init --yes --mode fast --no-prose)
python3 -m benchmarks.benchmark_template_calls "$study/template" \
  "$study/comparison/.repowise/wiki.db" --dashboard
git clone --filter=blob:none --no-checkout https://github.com/dotnet/eShop.git "$study/events"
git -C "$study/events" checkout --detach f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd
python3 -m benchmarks.benchmark_dotnet_contracts "$study/events" --dashboard
python3 -m benchmarks.benchmark_outbox "$study/events" --dashboard
```

Compare the [FastAPI sites](architecture/ACCURACY.md#fastapi-call-comparison) and [eShop contracts](architecture/ACCURACY.md#eshop-event-and-table-checks) separately. The SQLite reader accepts a single repository at the pinned commit. Only use an index you generated yourself from that clean revision. The eShop replay copies just the selected files. Neither replay starts the application.

For the [cross-file comparison](architecture/ACCURACY.md#cross-file-call-comparison), start from the same `study` directory and Repowise environment. Install JDK 21, the [TypeScript compiler helper](architecture/COMPILER.md) and the language extra before indexing. Use a fresh directory for each experiment. Each comparison verifies the hash of its committed label file.

```sh
set -e
while read -r project remote revision; do
  git clone --depth 1 "https://github.com/$remote.git" "$study/$project"
  git -C "$study/$project" fetch --depth 1 origin "$revision"
  git -C "$study/$project" checkout --detach FETCH_HEAD
  cp -R "$study/$project" "$study/$project-rw"
  mkdir "$study/$project-home"
  (cd "$study/$project-rw" && HOME="$study/$project-home" \
    "$study/rw/bin/repowise" init --yes --mode fast --no-prose --no-editor-setup)
done <<'REVISIONS'
rocketmq apache/rocketmq d8cd820487930c00bef1f6601bf112c7e5f35db1
typeorm typeorm/typeorm 908d33f52c3d0f214fad71bb3e0f32da2401a20b
Hangfire HangfireIO/Hangfire 01f457f5d4e69a8f96cd52d1ae69347375428303
serilog serilog/serilog f951c20cbccf2154eb09920437bd95e8b37f75c0
FluentValidation FluentValidation/FluentValidation 5903fa65863ec66dabf10646b9c09b33130a03e8
REVISIONS
python3 -m benchmarks.benchmark_multilang_calls "$study" --dashboard > "$study/calls.json"
python3 -m benchmarks.benchmark_multilang_calls "$study" --serilog --dashboard > "$study/serilog.json"
python3 -m benchmarks.benchmark_multilang_calls "$study" --fluent --dashboard > "$study/fluent.json"
```

With `--native-only` you can omit the Repowise copies and initialization. Compare `differences`, `controls_linked` and `additional_targets` alongside `matched`. Preserve the first measurements when adapting the resolver. The offline tests use only the published reports.

## Expanded CI checks

The Python 3.13 integration jobs install a hash-checked lock. When a language, identity, HTTP, regex or SCIP requirement changes, run the `uv pip compile` command in the header of `requirements/ci.lock` and commit the refreshed lock with the update. CI checks the expanded suite against an 80% line coverage floor. The package job runs targeted mypy checks on manifest, artifact, deployment and Git readers, impact, relation policies, evidence, review services and CI delivery. It also checks JavaScript syntax for the dashboard, site and browser checks. Run `ruff format --check contextvoyage` across the package and `python3 -m benchmarks.benchmark_release` for the review performance checks. Follow the [pinned formatting checks](.github/workflows/test.yml) and run `python3 -m unittest tests.test_review_reliability` plus the [review benchmarks](architecture/READINESS.md#measure-the-review-workflow) when changing those paths. Weekly dependency audits cover that integration lock and both npm lockfiles.

Run `python3 -m benchmarks.benchmark_abstention` to check ambiguous package imports and same-path HTTP routes across 100 generated services. The four-label policy benchmark keeps expired policies in its original unknown category. Query results report expiration separately.

## Maintain the 1.x interface

Run `python3 -m unittest tests.test_v1_contract` for registry and local review changes. Preserve the 1.0.0 input baseline in `tests/mcp-v1.json` through the series. Add separate regression tests for new arguments. When a check detects an incompatible change, restore compatibility or plan a major migration. Review the [upgrade and rollback procedure](architecture/READINESS.md#upgrade-and-rollback) and verify the installed CLI and compact MCP results with `scripts/check_dist.py`.

## Publish to PyPI

The [Python 3.13 jobs](.github/workflows/test.yml) allow 35 minutes on macOS and 20 on Ubuntu for setup, core tests, expanded tests, coverage and benchmarks. A timeout blocks publication even if both test summaries say OK. Check the last completed step and logs before retrying. Keep the coverage and benchmark thresholds in force.

**Every push to main can publish public stable packages.** Use branches for work in progress. Squash before merging if you want one release per feature. A merge commit on main counts once. A fast-forward push containing several commits assigns a release to each new first-parent commit, including documentation-only changes.

1. [The version script](scripts/release.py) counts first-parent commits following the release anchor. The first commit in a new series uses patch zero. CI recalculates the package and Helm app versions in the build checkout so merges and concurrent branches cannot reuse a number. A failed build can leave a gap. Preserve main history. For a new minor series, change the series and reset the anchor to the verified previous main tip in the dedicated release commit. Push each series separately and verify its release before changing the anchor again.
2. [Tests](.github/workflows/test.yml) gates release dispatch on the push tip's Python matrix, package checks and Pages deployment. It creates lightweight version tags and dispatches [the publisher](.github/workflows/publish.yml) on each tag. An existing tag must already point to the expected commit.
3. Each tag must match its position on main. The publisher reruns core tests, the docs and dashboard checks, builds the wheel and source distribution and smoke-tests the installed wheel. Only the isolated upload job receives PyPI identity permissions. Separate releases may finish out of order.
4. Configure the PyPI trusted publisher for `contextvoyage`. Use `linson007/contextvoyage`, workflow `publish.yml`, environment `pypi`. Restrict that environment to version tags. GitHub Actions needs permission to create tags and dispatch workflows. Keep writes to main and version tags restricted to trusted maintainers.

Check the release workflow for each tag and verify the version on [PyPI](https://pypi.org/project/contextvoyage/). A green Tests run confirms dispatch, while publication has its own result. Retry an interrupted upload by rerunning the failed job with its verified artifacts. If a tag exists but dispatch failed, manually run **Publish ContextVoyage to PyPI** on that tag. Never move tags or reuse published versions. Correct a bad release with a new commit.
