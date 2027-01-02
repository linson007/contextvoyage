# 09 · Storage, indexing and response time

**Recommendation** — Prioritize single-edit refresh time and measure the cost of search indexes separately from retained source. A large amount of redundant search text is recoverable in a small experiment. The migration decision requires broader latency and permission checks.

## Real source in synthetic folders

[Method](evidence/storage.py) · [Reproduction](evidence/README.md#performance-and-scale)

Each file defines two short Python functions, an indexed argument flow and one call. Every read verifies the expected caller at line 6. The 1k, 10k and 100k rows use 1, 5 and 25 folders. Each run scanned a single filesystem tree without Git history. The three modes mean graph without retained searchable code, graph with searchable code, and searchable code with region chunks. A new Python process and temporary directory are used for every row. Initial cold indexing excludes writing fixture files.

| Files, mode | DB MiB | Cold s | No change s | 1 edit s | 10 edits s | 100 edits s | Peak process MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| [1k graph](evidence/1000-graph.json) | 8.00 | 1.71 | 0.14 | 0.24 | 0.28 | 0.37 | 41.0 |
| [1k code](evidence/1000-source.json) | 9.05 | 1.56 | 0.14 | 0.21 | 0.27 | 0.55 | 41.1 |
| [1k regions](evidence/1000-regions.json) | 9.83 | 1.78 | 0.17 | 0.25 | 0.31 | 0.59 | 41.6 |
| [10k graph](evidence/10000-graph.json) | 80.15 | 13.76 | 1.81 | 2.39 | 2.36 | 2.47 | 50.0 |
| [10k code](evidence/10000-source.json) | 90.31 | 14.53 | 1.66 | 2.13 | 2.50 | 5.05 | 51.4 |
| [10k regions](evidence/10000-regions.json) | 98.41 | 48.31 | 4.97 | 4.76 | 4.11 | 5.21 | 50.2 |
| [100k graph](evidence/100000-graph.json) | 848.86 | 399.39 | 33.76 | 60.34 | 52.09 | 34.22 | 99.0 |
| [100k code](evidence/100000-source.json) | 949.00 | 193.00 | 11.42 | 19.26 | 18.35 | 15.56 | 116.2 |
| [100k regions](evidence/100000-regions.json) | 1,035.23 | 114.29 | 9.81 | 17.39 | 16.46 | 16.69 | 125.0 |

Timing above is a **single observation per row under varying load**. Test suites and local inference overlapped some early runs. Do not infer that retaining code speeds up indexing. Repeating 100k graph after those jobs with `PYTHONHASHSEED=0` gave [86.89 s cold, 8.46 s unchanged and 14.52 / 14.63 / 14.75 s for 1 / 10 / 100 edits](evidence/repeat-graph.json). The subsequent [100k searchable-code repeat](evidence/repeat-source.json) took 101.25 s cold, 8.52 s unchanged and 14.50 / 14.56 / 14.79 s for the same edits. Its warm p95 was 8.66 ms. Both repeats ran serially after the heavier tests finished. All runs verified exactly the requested number of changed files. Repeat these trials with a controlled workload before promising a latency objective.

### Why changing one file is still expensive

In [the 2,000-file stage probe](evidence/stages.json) one edit took 346 ms, of which 223 ms was in filesystem refresh and 117 ms in link resolution. Storing the changed file took 2.4 ms **inside** the refresh time. The warm fast path still took 298 ms. [refresh_files](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/engine.py#L681) walks eligible paths and checks signatures or reads and hashes content. [resolve_changes](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/engine.py#L642) rebuilds applicable joins. The profile is for standalone Python. Managed refresh, Git mode, restricted grants and compiler groups have different invalidation rules.

A candidate optimization is to keep a trusted changed-path set plus reverse dependencies and fall back to a full scan when events are missing, grouping changes, the parser changes, a worktree switches or the watcher restarts. Measure discovery, parsing, joins, publication and post-write reads separately. Verify parity with a brand-new build before shipping.

[Watcher replay](evidence/watch.json) used 500 Python files and a one-second interval. Edit, add, delete, invalid input and repair appeared in 0.68–1.51 seconds. All answers matched rebuilds. Idle CPU was 0.21 seconds in five wall seconds, resident memory about 46.5 MiB. Battery drain and long-term memory growth remain unmeasured.

### Query latency and scale

- On the [quieter 100k graph repeat](evidence/repeat-graph.json), a fresh connection's first query took 10.01 ms. For 100 warm caller queries p50/p95/p99 were 8.01/8.47/8.70 ms. The original loaded run gave 40.72/53.58/60.69 ms. Reopening SQLite does not evict OS caches.
- [200 single-file Git repositories](evidence/capacity.json), 16 clients, 400 verified reads returned p50/p95/p99 of 91/178/184 ms. Cold, unchanged and single-edit refresh took 5.63/0.30/0.36 seconds. Database copy restore took 3.5 ms. [500 single-file repositories with method context](evidence/method.json) returned 713/858/933 ms and 58.19/3.24/3.96 seconds for the three indexing operations. Restore took 59 ms. Scope, query mix and load differ, so compare these as separate workloads.
- [500k](evidence/metadata-500000.json) and [one million](evidence/metadata-1000000.json) generated inventory paths with history were inserted into a 50-service fixture. First summary reads took 5.55 and 11.80 seconds. Warm medians were below 0.2 ms. First filtered read after a concurrent commit took 1.59 and 2.47 seconds. A reader held across the commit retained its previous snapshot. Warm-cache results alone badly understate first-use cost.
- The 500k and million-file **full source** runs were excluded for disk headroom. At the measured 100k density, a million-file region index alone would exceed 10 GiB before source, temporary writes and rollback copies. No simulated result is presented as a million-file parse or as a 500-repository production install.

## Where the bytes go

The 100k graph contains 500k edges. `words` and `lookup` use 384.7 million bytes together, **43.2%** of the graph-only main database. `flows`, `bindings` and `edges` together use another 238.3 million bytes. Adding searchable code took roughly 100 MiB more, and region chunks another 86 MiB. These tiny 146-byte files produce unusually high ratios of 61× to 75× source. Stored identifiers, paths and indexes dominate. Main database bytes exclude temporary journal space, replicas and backups.

[Density probe](evidence/density.jsonl) held 500 routes, 500 events and 1,500 edges constant. Adding 24 comments per file increased source from 54,670 to 1,115,030 bytes. Graph-only size stayed around 3.0 MB. Searchable region indexing increased from 3.72 to 6.99 MB, and enabling semantic vectors increased those figures to 8.72 and 12.95 MB. Raw vectors account for 3.84 and 4.61 MB respectively. Size by files, edges, text and retained features. A single source-size multiplier is misleading.

After 1, 10 and 100 edits and twenty further single edits at 1k files the main database grew from 8.38 to 8.67 MB in graph mode, 9.49 to 10.12 MB with code, and 10.31 to 11.12 MB with regions. This short series cannot determine long-term bloat. Include free pages, WAL high-water marks, interrupted cleanup, retention churn and a multi-day soak in a pilot.

## Disposable storage experiment

[Prototype](evidence/word_cost.py) · [Initial run](evidence/word_cost_first.json) · [Revised query](evidence/word_cost_final.json)

On 3,000 files, dictionary IDs for paths and nodes preserved all 71,600 word rows in both directions. Comparing packed layouts with both dictionary tables and their indexes counted, the word structures shrank from 9,531,392 to 3,559,424 bytes, **62.7%**. That is a possible 25.9% of this 23,080,960-byte packed index if everything else remains unchanged. Production savings remain unmeasured.

| Warm median, ms | Original | Decode before grouping | Group IDs first |
|---|---:|---:|---:|
| Rare terms | 0.027 | 0.034 | 0.028 |
| Common terms | 12.368 | 20.583 | 13.178 |
| Mixed | 6.704 | 9.246 | 6.795 |

Each case checked identical top-six rankings over twelve timed runs per method. Grouping first kept the common query penalty near 6.5%. This is an unscoped search microbenchmark. Scoped reads must filter **before** ranking. No grant tests, ingestion cost, index migration or update/delete behavior were validated for the proposed layout. Try it behind a shadow build and retain the current database until those gates pass.
