"""Compare the private join with complete synthetic graphs, without Git, parsing or I/O.

Use python -I with an installed wheel or run from the checkout. Each state
lists the exact sites emitted for one selected file. One remote file is
visible only in the broadest grant. No private source or network is needed.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

if __name__ == "__main__" and not sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from contextvoyage import __version__, live_topics, topic_projection

PRIMARY = "topic:primary/order.cancelled"
MIRROR = "topic:mirror/order.cancelled"
PUBLISH, RECEIVE = "publishes", "consumes"
STATES = (
    (),
    ((1, PUBLISH, PRIMARY),),
    ((1, PUBLISH, MIRROR),),
    ((2, RECEIVE, PRIMARY),),
    ((2, RECEIVE, MIRROR),),
    ((3, PUBLISH, PRIMARY), (3, RECEIVE, PRIMARY)),
    ((4, RECEIVE, MIRROR), (4, RECEIVE, PRIMARY)),
)
LOCAL = ("orders/api.py", "shipping/handler.py")
REMOTE = "warehouse/listener.py"
OUTSIDE = ((1, RECEIVE, PRIMARY), (2, RECEIVE, MIRROR), (3, RECEIVE, "topic:order.cancelled"))
GENERATION = f"hub-v1-{__version__}-" + "e" * 64
NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)


def rows(path, state):
    digest = hashlib.sha256(json.dumps([path, state]).encode()).hexdigest()
    return [(path, n, rel, topic, digest) for n, rel, topic in state]


def snapshot(files, facts):
    data = dict(
        format="contextvoyage-topics-v1",
        version=1,
        environment="",
        generation=GENERATION,
        synced=NOW.isoformat(),
        valid_until="2027-01-02T00:01:00+00:00",
        repositories={path.split("/")[0]: dict(revision="c" * 40, publication="a" * 64) for path in files},
        sites=[
            dict(
                path=p,
                line=n,
                relation=r,
                digest=d,
                tag=hashlib.sha256((GENERATION + "\0" + name).encode()).hexdigest(),
            )
            for p, n, r, name, d in reversed(facts)
        ],
    )
    topic_projection.validate(data, NOW)
    return data


def inspect(side, facts, touched, private):
    # Join on actual full names, independently of generation tags or site ordering.
    expected = []
    for path, line, relation, topic, digest in facts:
        if topic not in touched:
            continue
        row = dict(
            path=path,
            line=line,
            relation=relation,
            topic=topic,
            digest=digest,
            origin="local" if path in private else "published",
        )
        if relation == RECEIVE:
            row["linked"] = any(f[2:4] == (PUBLISH, topic) for f in facts)
        expected.append(row)
    assert set(side) == {"sites", "linked_subscribers"}
    assert side["linked_subscribers"] == sum(r.get("linked", False) for r in expected)

    def canonical(items):
        return sorted(json.dumps(i, sort_keys=True) for i in items)

    assert canonical(expected) == canonical(side["sites"])
    return canonical(expected)


def run():
    assert __version__ in {"1.1.86", "1.1.87", "1.1.88"}
    summary = {}
    for grant in (1, 2, 3):
        local = LOCAL[:grant]
        files = local + ((REMOTE,) if grant == 3 else ())
        extra = rows(REMOTE, OUTSIDE) if grant == 3 else []
        totals = Counter()
        checksum = hashlib.sha256()
        for indexes in product(range(len(STATES)), repeat=len(local) * 2):
            old, new = (
                [r for p, i in zip(local, part) for r in rows(p, STATES[i])]
                for part in (indexes[: len(local)], indexes[len(local) :])
            )
            published, rebuilt = old + extra, new + extra
            touched = {r[3] for r in old + new}
            reason = None
            if not touched:
                reason = "no_topic_sites"
            elif any(
                sum(r[2:4] == (PUBLISH, t) for r in graph) > 1
                for graph in (published, rebuilt)
                for t in touched
            ):
                reason = "ambiguous_publisher"
            try:
                result = live_topics.coordinates(snapshot(files, published), set(local), old, new)
            except live_topics.Unavailable as exc:
                assert reason and str(exc) == reason
                totals[reason] += 1
                record = reason
            else:
                assert reason is None and set(result) == {"previous", "proposed"}
                before = inspect(result["previous"], published, touched, ())
                after = inspect(result["proposed"], rebuilt, touched, local)
                totals["compared"] += 1
                record = [before, after]
            checksum.update(json.dumps([indexes, record]).encode() + b"\n")
        summary[str(grant)] = dict(counts=dict(totals), sha256=checksum.hexdigest())
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to run the comparison.")
    print(json.dumps(run(), indent=2))
