"""Verify an event removal, column rename and file move without connecting to a service."""

import argparse
import json
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_explore as paired
from contextvoyage import engine, graph, pr_report, web


def job(action, location):
    return f"""<beans xmlns="http://www.springframework.org/schema/beans"
 xmlns:b="http://www.springframework.org/schema/batch">
 <b:job id="orders{action}">
   <b:step id="transfer">
     <b:tasklet><b:chunk {action.lower()}="csv" commit-interval="50"/></b:tasklet>
   </b:step>
 </b:job>
 <bean id="csv" class="org.springframework.batch.item.file.FlatFileItem{action}">
   <property name="resource" value="{location}"/>
 </bean>
</beans>"""


def sample(root):
    web.sample(root)
    for path, text in {
        "contextvoyage.services.json": json.dumps({"services": [], "defaults": {"database": "shop"}}),
        "orders/schema.sql": "CREATE TABLE orders (id INT, amount DECIMAL(12,2));\n",
        "orders/export.xml": job("Writer", "s3://reports/orders.csv"),
        "billing/CODEOWNERS": "* @shop/billing\n",
        "billing/total.sql": "SELECT amount FROM orders WHERE id = 1;\n",
        "finance/CODEOWNERS": "* @shop/finance\n",
        "finance/import.xml": job("Reader", "s3://reports/orders.csv"),
        "archive/other.sql": "SELECT amount FROM payments;\n",
        "archive/other.xml": job("Reader", "s3://archive/orders.csv"),
        "archive/other.py": '@broker.subscriber("order.cancelled.preview")\ndef preview(event): pass\n',
    }.items():
        file = root / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(text)


def edit(root):
    file = root / "orders/api.py"
    file.write_text(file.read_text().split("await")[0] + "return None\n")
    file = root / "orders/schema.sql"
    file.write_text(file.read_text().replace("amount", "gross"))
    (root / "orders/export.xml").write_text(job("Writer", "s3://reports/daily.csv"))


EXPECTED = {
    "topic:order.cancelled": {"shipping/listener.py:1", "warehouse/release.py:1"},
    "column:shop/orders.amount": {"billing/total.sql:1"},
    "artifact:s3://reports/orders.csv": {"finance/import.xml:9"},
}
QUESTIONS = {
    "topic:order.cancelled": ("Who consumes order.cancelled?", "archive/other.py:1"),
    "column:shop/orders.amount": ("Who reads orders.amount?", "archive/other.sql:1"),
    "artifact:s3://reports/orders.csv": ("Who reads s3://reports/orders.csv?", "archive/other.xml:9"),
}


def compare(root, db, executable, env, *, before):
    """Compare source discovery on the same revision. The review itself uses two snapshots."""
    command = [str(executable.resolve(strict=True))]
    subprocess.run(
        [*command, "init", "--local-only"] if before else [*command, "sync"],
        cwd=root,
        env=env,
        stdout=subprocess.DEVNULL,
        check=True,
        timeout=180,
    )
    result = {}
    for key, (question, control) in QUESTIONS.items():
        expected = paired.labels(root, sorted(EXPECTED[key]))
        decoy = paired.labels(root, [control])
        args = dict(query=question)
        mine = json.dumps(graph.run(db, "contextvoyage_explore", **args))
        with paired.session(
            [*command, "serve", "--mcp", "--no-watch", "--no-telemetry", "--path", str(root)], root, env, root
        ) as (client, version):
            if version != paired.CODEGRAPH:
                raise ValueError("Unexpected CodeGraph version")
            reply = client.send(2, "tools/call", dict(name="codegraph_explore", arguments=args))
            other = "\n".join(block["text"] for block in reply["content"])
        result[key] = {}
        for arm, text in (("explore", mine), ("codegraph", other)):
            result[key][arm] = dict(
                shown=paired.score(text, expected, codegraph=arm == "codegraph")["shown"],
                decoy_line_shown=paired.score(text, decoy, codegraph=arm == "codegraph")["complete"],
            )
    return result


def inspect(base, head):
    report = pr_report.build(base, head, base)
    consumers = report["consumer_comparison"]
    changes = {}
    for row in consumers["rows"]:
        contract = row["contract"]
        if contract not in EXPECTED:
            continue
        details = changes.setdefault(contract, dict(previous=[], current=[], owners=[]))
        for side in ("previous", "current"):
            info = row.get(side) or {}
            for fact in info.get("evidence", ()):
                details[side].append(f"{fact['path']}:{fact['line']}")
            details["owners"].extend(info.get("owners", ()))
    for contract, expected in EXPECTED.items():
        if set(changes[contract]["previous"]) != expected or changes[contract]["current"]:
            raise AssertionError(f"Unexpected consumer evidence for {contract}")
    return dict(
        contracts=changes,
        affected_teams=consumers["contacts"],
        suggested_tests=[t["path"] for t in consumers["tests"]],
        all_changed_paths=dict(previous=consumers["previous_count"], current=consumers["current_count"]),
        incomplete=report["incomplete"],
    )


def replay(codegraph=None):
    with (
        tempfile.TemporaryDirectory() as directory,
        closing(sqlite3.connect(":memory:")) as base,
        closing(sqlite3.connect(":memory:")) as head,
    ):
        work = Path(directory).resolve()
        root = work / "commerce"
        root.mkdir()
        sample(root)
        engine.index(base, root, code=True)
        if codegraph:
            # A separate copy keeps any index files or settings created by
            # init out of both sides of the two-snapshot review.
            other = work / "other" / "commerce"
            shutil.copytree(root, other)
            env = paired.private_environment(work / "isolated")
            baseline = compare(other, base, codegraph, env, before=True)
            edit(other)
        edit(root)
        engine.index(head, root, code=True)
        results = inspect(base, head)
        # Consumers still have the old dependency in their source. They no
        # longer match a publication, declaration or export in the changed files.
        results["remaining_references"] = {}
        for key, (question, _) in QUESTIONS.items():
            answer = graph.run(head, "contextvoyage_explore", query=question, source="none")
            sites = {f"{e['path']}:{e['line']}" for e in answer["evidence"] if e["target"] == key}
            if sites != EXPECTED[key] or any(e["path"].startswith("archive/") for e in answer["evidence"]):
                raise AssertionError("Missing or unrelated reference for " + key)
            results["remaining_references"][key] = sorted(sites)
        if codegraph:
            results["first_answers"] = dict(
                before=baseline, after=compare(other, head, codegraph, env, before=False)
            )
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--codegraph", type=Path, help="Optionally compare before and after with the pinned CLI"
    )
    print(json.dumps(replay(parser.parse_args().codegraph), indent=2))
