# Evidence and reproduction

Run from the root of a clean full checkout at `6e363ea9faefbf9de9ca36b3206d633dd726783b` with this review directory available. The review files were created after that commit. Keep fresh outputs outside the checkout. All probes use generated data or the project's Commerce fixtures. Raw client settings, logs and databases are intentionally excluded.

## Environment and setup

The primary run used macOS arm64, Python 3.13.7, SQLite with FTS5 and dbstat, Node 26.4.0, npm 11.17.0, TypeScript 5.9.3, Temurin 21.0.7, Go 1.27.5 and a local Chrome. See [the contributor instructions](../../../CONTRIBUTING.md) for browser prerequisites and the independent CI versions. Use a disposable directory with several GB of headroom. Commands below assume a POSIX shell, working Git and explicit approvals for downloads.

```sh
work=$(mktemp -d)
work=$(cd "$work" && pwd -P)
e=reviews/end-to-end/evidence
python3.13 -m venv "$work/env"
. "$work/env/bin/activate"
python -m pip install -r requirements/ci.lock build 'setuptools>=77' 'tiktoken==0.14.0' duckdb
npm ci --prefix contextvoyage/compiler --ignore-scripts --no-audit --no-fund
export CONTEXTVOYAGE_CACHE="$work/cache" TIKTOKEN_CACHE_DIR="$work/tokens"
python -m pip install -r requirements/semantic.txt
python -m contextvoyage.semantic fetch
unset CONTEXTVOYAGE_TEST_POSTGRES
python -m unittest discover -v
python3 -m scripts.check_docs
python3 -m unittest scripts.test_automation
node --test editors/vscode/extension.test.js
```

The optional PostgreSQL run used a new isolated PostgreSQL 16 container on loopback with temporary storage. Install `requirements/postgres.txt` and follow [the dedicated database warning](../../../CONTRIBUTING.md#run-locally) before running `python -m unittest tests.test_hub -v`. Never point tests at an existing database. The run clears the fixture store.

## Installed package and independent probes

```sh
mkdir "$work/src"
git archive 6e363ea9faefbf9de9ca36b3206d633dd726783b | tar -x -C "$work/src"
(cd "$work/src" && python -m build --no-isolation && python scripts/check_dist.py)
python -m venv "$work/core"
"$work/core/bin/python" -m pip install --no-index "$work"/src/dist/*.whl
python "$e/journey.py" "$work/core/bin/contextvoyage" > "$work/journey.json"
python "$e/check_baseline.py" "$work/journey.json"
PYTHONPATH=. python "$e/inventory.py" > "$work/inventory.json"
PYTHONPATH=. python "$e/languages.py" > "$work/languages.jsonl"
PYTHONPATH=. python "$e/shared.py" > "$work/shared.json"
```

[Journey](journey.json) includes expanded controls added after [the first run](journey-first.json). Check the current defect with `check_baseline.py` and use `--expect-fixed` only against a remediated build. [Shared](shared.json) uses a temporary hub and the in-process transfer fixture. It makes no network publication. [Language results](languages.jsonl) compare the edge table and selected fields after a replacement. Other internal tables were outside this assertion. Timing and insertion order can vary. The [crosswalk](commands.md) contains human classifications over the [inventory](inventory.json).

## Performance and scale

```sh
python -m benchmarks.benchmark_release
python -m benchmarks.benchmark_review --rounds 10
python -m benchmarks.benchmark_review --files 500000 --rounds 5
python -m benchmarks.benchmark_review --files 1000000 --rounds 5
python -m benchmarks.benchmark_capacity --repos 200 --clients 16 --requests 400
python -m benchmarks.benchmark_capacity --repos 500 --clients 16 --requests 400 --method-context
python -m benchmarks.benchmark_agent_watch --files 500 --interval 1
for mode in graph source regions; do
  PYTHONPATH=. python "$e/storage.py" 1000 1 "$mode"
  PYTHONPATH=. python "$e/storage.py" 10000 5 "$mode"
  PYTHONPATH=. python "$e/storage.py" 100000 25 "$mode"
done
for mode in graph code semantic; do
  PYTHONPATH=. python "$e/density.py" "$mode" 0
  PYTHONPATH=. python "$e/density.py" "$mode" 24
done
PYTHONPATH=. python "$e/stages.py"
PYTHONPATH=. python "$e/word_cost.py"
for kind in mixed explore; do
  python -m benchmarks.benchmark_team --"$kind" --synchronize --rotate-grants --duration 20 --interval 2
done
```

Use a separate process for every size. The initial sequence used each size in ascending order with all three modes at each size. The 100k graph and source repeats used PYTHONHASHSEED=0 after the other large workloads completed. [Release](release.json), [watch](watch.json), metadata-only inventories, source files and real synthetic Git checkouts are separate experiments. [Stage timings](stages.json) are nested. [Initial word probe](word_cost_first.json) omitted the group-first query added in [the repeat](word_cost_final.json). Gateway first runs used duration 3 and interval 1. Time-limited tests can finish different numbers of complete rounds. Do not combine per-round percentiles.

## Agent and competitor replays

```sh
python -m benchmarks.benchmark_explore --summary --repeat --tokens
python -m benchmarks.benchmark_agent_review
python -m benchmarks.benchmark_incidents
python -m benchmarks.benchmark_abstention
python -m benchmarks.benchmark_tool_choice
mkdir "$work/base" "$work/cg"
git archive c0c6efc0fa08f84e62b74ef152a2ff8fcdef8d17 depvoyage | tar -x -C "$work/base"
(cd "$work/base/depvoyage/compiler" && npm ci --ignore-scripts --no-audit --no-fund)
(cd "$work/cg" && npm install --ignore-scripts --no-audit --no-fund @colbymchenry/codegraph@1.6.7)
cg="$work/cg/node_modules/.bin/codegraph"
export CODEGRAPH_TELEMETRY=0 DO_NOT_TRACK=1 CODEGRAPH_NO_DAEMON=1
python -m benchmarks.benchmark_explore --codegraph "$cg" --baseline "$work/base" --syntax --tokens --summary
python -m benchmarks.benchmark_agent_review --codegraph "$cg"
```

Use isolated environments without credentials, retaining the required toolchain paths including JAVA_HOME. The second historical tree at `d97c779353255fad83e0bcffd2179dedecc3104d` also contains `depvoyage/compiler/package-lock.json`. Its public-source replay was not repeated. [Paired first answers](paired.json) and [contract comparison](paired-review.json) are fresh synthetic observations.

For [tool choices](model.jsonl) and [follow-up decisions](decisions.jsonl), use an authorized local model file and llama.cpp. The reference run used Qwen3.5-9B-Q4_K_M from unsloth/Qwen3.5-9B-GGUF, snapshot `3885219b6810b007914f3a7950a8d1b469d598a5`. In a separate terminal run the temporary server below and stop it after both probes.

```sh
llama-server -m "$MODEL" --host 127.0.0.1 --port 18769 -c 24576 -np 1 --reasoning off --no-webui --offline
```

```sh
PYTHONPATH=. python "$e/choice.py" > "$work/model.jsonl"
PYTHONPATH=. python "$e/decisions.py" > "$work/decisions.jsonl"
```

The model makes constrained label predictions. Both use temperature zero, seed 42, local HTTP only and fixed data. JSON responses never execute as code. Results and latency can differ by model build, machine load and cache. See [limitations](../08-coding-agent-effectiveness.md).

## Browser and distribution checks

Follow the repository's [site and browser guide](../../../CONTRIBUTING.md#publish-documentation). Run the site check against the loopback port selected for the local server. [Layout observations](layout.jsonl) are counts in the outer document after fonts load. Horizontal excess equals document scroll width minus window width. Empty links lack text, an aria-label and a child image with alt. The measurements are supplementary to the full browser assertions.

```sh
npm ci --prefix site --ignore-scripts
npm run build --prefix site
PYTHON="$(command -v python)" node site/check-dashboard.cjs
PYTHON="$(command -v python)" node site/check-portal.cjs
python -m http.server 18762 --directory site/dist --bind 127.0.0.1
```

In another terminal run `npm run check --prefix site -- http://127.0.0.1:18762/`. Stop the temporary server afterward. For an optional public comparison, run `python "$e/published.py" "$work"/src/dist/*.whl` in the original shell. [Results](published.json) describe a single date. A later site rollout can legitimately differ.
