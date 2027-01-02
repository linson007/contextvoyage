"""Post hoc read-only follow-up for an unverified caller on the frozen language grid.

The local Full profile exposes Explore, search_code and file_at together. Stay
on that single connection with the same index. Resolve no call edges from text.
Never run fixture code. Grades only measure whether a reader saw the right line.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import count
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmarks import benchmark_language_search as search

EXPLORE = "contextvoyage_explore"


def inspect(call, symbol):
    """Choose reads by gap and result order only. Use exact indexed file digests."""
    answer = call(EXPLORE, query=f"Who calls {symbol}?")
    detail = json.loads(answer)
    initial, _ = search.normalize("contextvoyage", answer)
    more = {}
    truncated = False
    matches = []
    retry = "call_path_unverified" in detail["gaps"]
    if retry:
        generation = detail["snapshot_info"]["generation"]
        found = json.loads(call("search_code", query=symbol, strategy="literal", limit=4))
        assert generation and found["snapshot_info"]["generation"] == generation
        matches = found["matches"]
        truncated = found["truncated"]
        assert not truncated, "Review the lookup limit before repeating the grid"
        for match in matches:
            path, line, digest = (match[k] for k in ("path", "line", "digest"))
            if f"{path}:{line}" in more:
                continue
            page = json.loads(call("file_at", path=path, revision_id=digest, line=max(1, line - 2), count=8))
            assert page["snapshot_info"]["generation"] == generation
            assert page["path"] == path and page["digest"] == digest and not page["clipped"]
            for n, value in enumerate(page["untrusted_lines"], page["line"]):
                more[f"{path}:{n}"] = value.strip()
    return (
        initial,
        more,
        dict(
            retry=retry,
            hits=len(matches),
            truncated=truncated,
            comments=any(symbol in value and value.startswith(("#", "//")) for value in more.values()),
        ),
    )


def summarize(rows):
    gold = search.catalog()
    assert Counter((r["language"], r["holdout"], r["symbol"]) for r in rows) == Counter(gold.keys())
    for r in rows:
        expected = gold[r["language"], r["holdout"], r["symbol"]]
        assert len(expected) == r["required"]
        assert 0 <= r["first"] <= r["shown"] <= r["required"]
        assert len(r["tokens"]) == len(r["ms"]) and all(n > 0 for n in r["tokens"])
        assert 0 <= r["hits"] <= 4
        if r["retry"]:
            assert 2 + bool(r["hits"]) <= len(r["tokens"]) <= 2 + r["hits"]
        else:
            assert r["first"] == r["shown"] and len(r["tokens"]) == 1
            assert not (r["hits"] or r["truncated"] or r["comments"])
    positive = [r for r in rows if r["required"]]
    negative = [r for r in rows if not r["required"]]
    retries = [r for r in rows if r["retry"]]
    return dict(
        trials=len(rows),
        positive=len(positive),
        first=sum(r["first"] for r in positive),
        shown=sum(r["shown"] for r in positive),
        ungraded=len(negative),
        ungraded_with_hits=sum(bool(r["hits"]) for r in negative),
        ungraded_with_comments=sum(r["comments"] for r in negative),
        retried=len(retries),
        truncated=sum(r["truncated"] for r in rows),
        tool_calls=sum(len(r["tokens"]) for r in rows),
        extra_calls=sum(len(r["tokens"]) - 1 for r in rows),
        median_extra_calls=median(len(r["tokens"]) - 1 for r in retries) if retries else None,
        first_tokens=median(r["tokens"][0] for r in rows),
        median_total_tokens=median(sum(r["tokens"]) for r in rows),
        median_extra_tokens=median(sum(r["tokens"][1:]) for r in retries) if retries else None,
        median_ms=round(median(sum(r["ms"]) for r in rows), 3),
        total_tokens=sum(sum(r["tokens"]) for r in rows),
        missing=[r["language"] + "." + r["symbol"] for r in positive if r["shown"] != r["required"]],
    )


def run(cli):
    import tiktoken

    encoder = tiktoken.get_encoding("o200k_base")
    gold = search.catalog()
    trials = []
    setup = []
    for lang, aux, files, labels in search.fixtures():
        with TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            root, env = search.blind.guided.checkout(base / "local", files)
            command = [cli, "--db", base / "local.sqlite"]
            start = perf_counter()
            indexing = subprocess.check_output(
                [*command, "index", root, "--code", "--region-chunks"],
                cwd=root,
                env=env,
                timeout=90,
                text=True,
            )
            built = perf_counter()
            assert not json.loads(indexing)["errors"]
            with search.mcp.session([*command, "serve"], root, env, root) as (api, version):
                tools = api.send(2, "tools/list", {})["tools"]
                ready = perf_counter()
                assert {EXPLORE, "search_code", "file_at"} <= {t["name"] for t in tools}
                setup.append(
                    dict(
                        language=lang,
                        holdout=aux,
                        version=version,
                        build_ms=round((built - start) * 1000, 2),
                        session_ms=round((ready - built) * 1000, 2),
                        schema_tokens=len(encoder.encode_ordinary(search.blind.pack(tools))),
                        tools=len(tools),
                    )
                )
                ids = count(3)

                def call(name, **args):
                    begin = perf_counter()
                    reply = api.send(next(ids), "tools/call", dict(name=name, arguments=args))
                    latency.append(round((perf_counter() - begin) * 1000, 3))
                    text = reply["content"][0]["text"]
                    cost.append(len(encoder.encode_ordinary(text)))
                    if name == "file_at":
                        assert sha256(files[args["path"]].encode()).hexdigest() == args["revision_id"]
                    return text

                for name in labels:
                    cost, latency = [], []
                    before, extra, info = inspect(call, name)
                    expected = gold[lang, aux, name]
                    first = search.blind.grade(before, set(), expected)
                    after = search.blind.grade({**before, **extra}, set(), expected)
                    trials.append(
                        dict(
                            language=lang,
                            holdout=aux,
                            symbol=name,
                            required=after["required"],
                            **info,
                            first=first["shown"],
                            shown=after["shown"],
                            tokens=cost,
                            ms=latency,
                        )
                    )
    return dict(
        manifest=search.PIN, tokenizer="o200k_base", setup=setup, summary=summarize(trials), trials=trials
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.cli.resolve(strict=True)), separators=(",", ":")))
