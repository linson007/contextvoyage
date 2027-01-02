"""Measure exactly revalidated, opt-in repeated responses over live stdio."""

import json
import tempfile
from copy import deepcopy
from pathlib import Path

from benchmarks.agent_tasks import TASKS
from benchmarks.benchmark_coding_tasks import LAUNCH, Trial, pack
from benchmarks.benchmark_explore import session
from contextvoyage.explore_session import ExploreSession, ReadContext, brief


def restore(view):
    """Check that every file reference can be recovered without an additional read."""
    data = deepcopy(view)
    digests = data.pop("file_digests")

    def inflate(value):
        if isinstance(value, list):
            return [inflate(item) for item in value]
        if not isinstance(value, dict):
            return value
        row = {k: inflate(v) for k, v in value.items()}
        if "at" in row:
            path, line = row.pop("at").rsplit(":", 1)
            row.update(path=path, line=int(line))
            if "digest" not in row:
                row["digest"] = digests[path]
        return row

    for key in ("matches", "evidence", "suggested_tests", "snippets", "ownership"):
        if key in data:
            data[key] = inflate(data[key])
    return data


def run():
    import tiktoken

    encoder = tiktoken.get_encoding("o200k_base")

    def size(value):
        return len(encoder.encode_ordinary(pack(value)))

    result = {}
    for source in ("auto", "none"):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Trial(Path(tmp).resolve(), "saved")
            queries = list(dict.fromkeys(t.query for t in TASKS if t.state == "saved"))
            with session(
                [*LAUNCH, "serve", "--explore", *trial.flags], trial.root, trial.env, trial.root
            ) as (client, _):
                reads = 0

                def request(**args):
                    nonlocal reads
                    reads += 1
                    reply = client.send(
                        1 + reads, "tools/call", dict(name="contextvoyage_explore", arguments=args)
                    )
                    # The root and permissions are fixed for the lifetime of this synthetic fixture.
                    return json.loads(reply["content"][0]["text"]), ReadContext(
                        "museum", "full", source, "unchanged"
                    )

                reducer = ExploreSession(request)
                cache = {}
                rounds = []
                for _ in range(2):
                    before = after = refs = compact = 0
                    for query in queries:
                        turn = reducer.ask(query=query, source=source)
                        msg = turn.message
                        before += size(turn.answer)
                        small = brief(turn.answer)
                        assert restore(small) == turn.answer
                        compact += size(small)
                        after += size(msg)
                        if "same_as" in msg:
                            refs += 1
                            rebuilt = deepcopy(cache[msg["same_as"]])
                            rebuilt["snapshot_info"]["analyzed_at"] = msg["snapshot_info"]["analyzed_at"]
                            assert rebuilt == turn.answer
                        else:
                            cache[msg["id"]] = msg["answer"]
                    rounds.append(
                        dict(
                            full=before,
                            brief=compact,
                            brief_saving_percent=round(100 * (1 - compact / before), 2),
                            prompt=after,
                            references=refs,
                            saving_percent=round(100 * (1 - after / before), 2),
                        )
                    )
                assert reads == 2 * len(queries)
                result[source] = dict(
                    requests=reads,
                    unique=len(queries),
                    all_answers_equal=True,
                    rounds=rounds,
                    combined_saving_percent=round(
                        100 * (1 - sum(r["prompt"] for r in rounds) / sum(r["full"] for r in rounds)), 2
                    ),
                )
    return {"tokenizer": "o200k_base", "results": result}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
