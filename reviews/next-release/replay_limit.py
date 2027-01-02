"""Compare an installed, one-checkout client with independent full builds at the projection boundary.

Run with the identity, languages and CI dependencies, Git, and the path
to a trusted installed contextvoyage executable matching this checkout. All inputs are synthetic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from benchmarks import benchmark_live_topics as live
from benchmarks.topic_gateway import ACCESS, Node
from contextvoyage import __version__, governance, org_worker, organization, topic_projection, worktrees
from scripts.compose_setup import put
from tests.test_enterprise_transfer import Hybrid
from tests.test_hub import commit

SUFFIXES = ("py", "java", "kt", "ts", "js", "go")
LINES = dict(py=1, java=2, kt=2, ts=2, js=2, go=4)


def listener(language, index):
    return {
        "py": f'@broker.subscriber("order.cancelled")\ndef accept_{index}(event): pass\n',
        "java": f'class On{index} {{\n@KafkaListener(topics="order.cancelled")\nvoid take(Object evt) {{}}\n}}\n',
        "kt": f'class Handler{index} {{\n@KafkaListener(topics="order.cancelled")\nfun take(event: Any) {{}}\n}}\n',
        "ts": f'class Accept{index} {{\n@EventPattern("order.cancelled")\ntake(event: Data) {{}}\n}}\n',
        "js": f'async function received{index}() {{\nawait consumer.subscribe({{topic:"order.cancelled"}});\n}}\n',
        "go": f'package receivers\nimport "github.com/segmentio/kafka-go"\nfunc listen{index}() {{\n_ = kafka.NewReader(kafka.ReaderConfig{{Topic: "order.cancelled"}})\n}}\n',
    }[language]


def publish(case, plan, changes):
    with organization.store(case.state, write=True) as db:
        organization.mutate(db, "queue", {"names": changes})
    org_worker.cycle(case.state, case.source)
    assert case.send(changes)["published"] == {k: plan["repositories"][k]["revision"] for k in changes}


def check_cli(case, node, executable, principal, version, facts, *, overflow=False):
    names = ACCESS[principal]
    base = case.home / f"client-{principal}-{version}"
    private, full, saved = (base / k for k in ("private", "complete", "settings"))
    shutil.copytree(case.source.root / "orders", private / "orders")
    for name in names:
        shutil.copytree(case.source.root / name, full / name)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT")}
    env.update(HOME=str(base), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def cli(*args):
        return subprocess.check_output([executable, *args, "--home", saved], text=True, env=env, timeout=60)

    cli("init", private, "--client", "none", "--yes")
    original = {p: live.digest(p) for p in saved.rglob("*.sqlite")}
    assert original
    settings = dict(
        origin=node.origin,
        ca_file=str(node.ca),
        token_file=str(base / "token"),
        environment="",
        version=version,
        repositories=names,
        checkouts={"orders": worktrees.describe(private / "orders")[1]["branch"]},
    )
    put(base / "token", node.tokens[principal].encode())
    config = base / "access.json"
    put(config, settings)
    before = live.oracle(full)
    expected = [r for r in facts if r[0].split("/")[0] in names]
    subscribers = before[1]
    assert sorted(expected) == sorted(r for r in subscribers if "/batch/" in r[0])
    assert len(subscribers) == len(expected) + len(names) - 1
    # The private name is never sent to the server. The local checkout has no subscriber.
    for tree in (private, full):
        path = tree / live.PATH
        path.write_text(path.read_text().replace("order.cancelled", live.SECRET))
    after = live.oracle(full)
    assert not after[1]
    start = perf_counter()
    result = json.loads(cli("review", "--workspace", private, "--live-topics", config, "--json"))
    elapsed = round((perf_counter() - start) * 1000, 2)
    assert {p: live.digest(p) for p in original} == original
    current = result["live_topics"]
    node.expect(principal, 400 if overflow else 200, count=1 if overflow else 2)
    if overflow:
        assert current == dict(status="local_only", reason="access_or_snapshot_unavailable"), current.keys()
        assert "live_topics_unavailable" in result["summary"]["gaps"]
    else:
        assert current["status"] == "compared" and current["version"] == version
        assert set(current["repositories"]) == set(names)
        assert not any(k in json.dumps(current) for k in set(case.names) - set(names))
        live.verify_side(current["previous"], before, {})
        live.verify_side(current["proposed"], after, {live.PATH})
    return dict(
        version=version,
        grant=len(names),
        checked_out=1,
        previous_expected=len(subscribers),
        outcome=current["status"],
        links_after=None if overflow else len(after[1]),
        saved_unchanged=True,
        review_ms=elapsed,
    )


def exercise(case, executable, events=2000):
    count = events - 3
    entries = []
    plan = deepcopy(case.plan)
    for i in range(count):
        folder = case.names[1 + i % 2]
        suffix = SUFFIXES[(i // 2) % len(SUFFIXES)]
        path = f"{folder}/batch/Receipt{i}.{suffix}"
        file = case.source.root / path
        file.parent.mkdir(exist_ok=True)
        body = listener(suffix, i)
        file.write_text(body)
        entries.append(
            (path, LINES[suffix], "topic:order.cancelled", hashlib.sha256(body.encode()).hexdigest())
        )
    for folder in case.names[1:]:
        plan["repositories"][folder]["revision"] = commit(case.source.root / folder, 1700000400)
    publish(case, plan, case.names)
    node = Node(case.home / "limit")
    live.update(node, case.server, case.names)
    governance.register(node.state, plan)
    rows = []
    with node.serve():
        view, ms = node.call("broad", 200)
        assert len(view["sites"]) == events
        assert len(json.dumps(view)) <= topic_projection.MAX_BYTES
        for who in ("broad", "pair", "single"):
            rows.append(check_cli(case, node, executable, who, 1, entries))
        if events == topic_projection.MAX_SITES:
            # The wider publication now has one too many sites. Its rejection
            # must not affect the subset whose authorized count is below the limit.
            file = case.source.root / "warehouse/batch/More.py"
            file.write_text(listener("py", count))
            entries.append(("warehouse/batch/More.py", 1, "topic:order.cancelled", live.digest(file)))
            plan["repositories"]["warehouse"]["revision"] = commit(case.source.root / "warehouse", 1700000500)
            plan["version"] = 2
            publish(case, plan, ["warehouse"])
            live.update(node, case.server, ["warehouse"])
            governance.register(node.state, plan)
            node.call("broad", 400)
            rows.append(check_cli(case, node, executable, "broad", 2, entries, overflow=True))
            rows.append(check_cli(case, node, executable, "pair", 2, entries))
    return dict(
        sites=events,
        first_ms=round(ms, 2),
        serialized_bytes=len(json.dumps(view)),
        generated=Counter(p.rpartition(".")[-1] for p, *_ in entries[:count]),
        checks=rows,
        audit=node.check_audit(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--smoke", action="store_true", help="Try twelve added subscribers and omit overflow")
    options = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    executable = options.cli.resolve(strict=True)
    expected = f"contextvoyage {__version__}"
    assert subprocess.check_output([executable, "--version"], text=True).strip() == expected
    case = Hybrid()
    try:
        case.setUp()
        result = exercise(case, executable, 15 if options.smoke else 2000)
        print(json.dumps(result, indent=2))
    finally:
        case.doCleanups()


if __name__ == "__main__":
    main()
