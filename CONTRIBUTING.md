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
npm ci --prefix contextvoyage/compiler --ignore-scripts --no-audit --no-fund
python -m unittest discover -v
python -m benchmarks.benchmark_incidents
```

The [compiler regression appendix](architecture/REGRESSIONS.md) records source cases and refresh coverage.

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

Keep the fixture list in MANIFEST.in current when adding sample files. Review the [release and rollout checks](architecture/READINESS.md) before deploying.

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

## Dashboard and release checks

Run `npm ci --prefix site --ignore-scripts` and `node site/check-dashboard.cjs` with Chrome installed. Set `PYTHON` to an absolute interpreter path to test a specific environment. The check creates and removes its own temporary workspace. It includes `node site/check-setup.cjs` for browser setup, local Git discovery and repository assignments in both deployments.

With the identity extra installed, run `node site/check-portal.cjs` to exercise both authenticated portals against disposable identities and an in-memory ASGI fixture. The public demo reuses the portal UI with read-only sample responses. It has no authenticated backend. With the language extra and TypeScript compiler installed, `node site/check-compiled.cjs` follows the caller, specification and Java handler in a published replica. The dashboard suite includes that check and `node site/check-organization.cjs`, which creates a temporary organization, imports a synthetic Git catalog, indexes three Commerce repositories and checks the Teams selector.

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

**Every push to main can publish public stable packages.** Use branches for work in progress. Squash before merging if you want one release per feature. A merge commit on main counts once. A fast-forward push containing several commits assigns a release to each new first-parent commit, including documentation-only changes.

1. [The version script](scripts/release.py) counts first-parent commits following the release anchor. The first commit in a new series uses patch zero. CI recalculates the package and Helm app versions in the build checkout so merges and concurrent branches cannot reuse a number. A failed build can leave a gap. Preserve main history. For a new minor series, change the series and reset the anchor to the verified previous main tip in the dedicated release commit. Push each series separately and verify its release before changing the anchor again.
2. [Tests](.github/workflows/test.yml) gates release dispatch on the push tip's Python matrix, package checks and Pages deployment. It creates lightweight version tags and dispatches [the publisher](.github/workflows/publish.yml) on each tag. An existing tag must already point to the expected commit.
3. Each tag must match its position on main. The publisher reruns core tests, the docs and dashboard checks, builds the wheel and source distribution and smoke-tests the installed wheel. Only the isolated upload job receives PyPI identity permissions. Separate releases may finish out of order.
4. Configure the PyPI trusted publisher for `contextvoyage`. Use `linson007/contextvoyage`, workflow `publish.yml`, environment `pypi`. Restrict that environment to version tags. GitHub Actions needs permission to create tags and dispatch workflows. Keep writes to main and version tags restricted to trusted maintainers.

Check the release workflow for each tag and verify the version on [PyPI](https://pypi.org/project/contextvoyage/). A green Tests run confirms dispatch, while publication has its own result. Retry an interrupted upload by rerunning the failed job with its verified artifacts. If a tag exists but dispatch failed, manually run **Publish ContextVoyage to PyPI** on that tag. Never move tags or reuse published versions. Correct a bad release with a new commit.
