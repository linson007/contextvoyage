"""Pinned eShop source regression for transaction saves, branch choices and literal SQL."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_aspire, benchmark_enterprise as enterprise
from benchmarks.benchmark_dotnet_contracts import PREFIX, PAYMENT
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import graph, web

ROOT = "Ordering.API/Application/"
SINK = ROOT + "IntegrationEvents/OrderingIntegrationEventService.cs"
QUEUE = {
    ROOT + "DomainEventHandlers/OrderShippedDomainEventHandler.cs": (31, "OrderStatusChangedToShipped"),
    ROOT + "DomainEventHandlers/OrderCancelledDomainEventHandler.cs": (31, "OrderStatusChangedToCancelled"),
    ROOT + "DomainEventHandlers/OrderStatusChangedToPaidDomainEventHandler.cs": (
        39,
        "OrderStatusChangedToPaid",
    ),
    ROOT + "DomainEventHandlers/OrderStatusChangedToStockConfirmedDomainEventHandler.cs": (
        31,
        "OrderStatusChangedToStockConfirmed",
    ),
    ROOT + "DomainEventHandlers/OrderStatusChangedToAwaitingValidationDomainEventHandler.cs": (
        34,
        "OrderStatusChangedToAwaitingValidation",
    ),
    ROOT + "DomainEventHandlers/ValidateOrAddBuyerAggregateWhenOrderStartedDomainEventHandler.cs": (
        46,
        "OrderStatusChangedToSubmitted",
    ),
    ROOT + "Commands/CreateOrderCommandHandler.cs": (33, "OrderStarted"),
}
SQL = "OrderProcessor/Services/GracePeriodOrdersRepository.cs"


def measure(repo, dashboard):
    expected = {
        (PREFIX + path, line, "queues_event", "topic:dotnet:eShop:" + event + "IntegrationEvent")
        for path, (line, event) in QUEUE.items()
    }
    expected.add((PREFIX + SQL, 26, "reads_table", "table:~eShop/ordering.orders"))
    for state in ("Succeeded", "Failed"):
        expected.add(
            (
                PREFIX + PAYMENT,
                32,
                "may_publish",
                "topic:dotnet:eShop:OrderPayment" + state + "IntegrationEvent",
            )
        )
    files = {"src/" + path: [[line, None, None]] for path, (line, _) in QUEUE.items()}
    for file, line in [
        (SINK, 40),
        (SQL, 26),
        (PAYMENT, 32),
        ("Ordering.API/GlobalUsings.cs", 1),
        (ROOT + "IntegrationEvents/IOrderingIntegrationEventService.cs", 1),
    ]:
        files["src/" + file] = [[line, None, None]]
    spec = dict(benchmark_aspire.SPEC, files=files)
    enterprise.verify(repo, spec)
    before = fingerprint()
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve() / "source"
        home = root.parent / "state"
        for path in files:
            out = root / "eShop" / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes((repo / path).read_bytes())
        workspace = web.Workspace(home, demo=False)
        key = workspace.add(root, {})["key"]
        with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
            if graph.index_status(db)["parse_errors"]:
                raise ValueError("Unexpected parser error")
            results = []
            for (
                row
            ) in db.execute("""SELECT src, rel, dst, path, line, digest FROM edges JOIN files USING(path)
                WHERE rel IN ('queues_event','may_publish','reads_table','writes_table','publishes') ORDER BY path,line,dst"""):
                src, rel, dst, path, line, digest = row
                if (
                    rel == "publishes"
                    and path == PREFIX + PAYMENT
                    and line == 32
                    and dst.startswith("unresolved:")
                ):
                    continue
                expected.remove((path, line, rel, dst))
                info = graph.fact(db, row, {})
                item = dict(source=src, path=path, line=line, digest=digest, relation=rel, target=dst)
                if rel == "queues_event":
                    save = info["outbox_save"]
                    if save["path"] != PREFIX + SINK or save["line"] != 40:
                        raise ValueError("Wrong transaction citation")
                    item["outbox_save"] = save
                results.append(item)
            if expected:
                raise ValueError("Missing expected sites: " + str(expected))
        widths = []
        if dashboard:
            focus = next(item for item in results if item["relation"] == "queues_event")
            widths = enterprise.dashboard(
                root, home, key, {"files": {focus["path"]: [[focus["line"]]]}}, dict(outbox=focus)
            )
    enterprise.verify(repo, spec)
    if before != fingerprint():
        raise ValueError("Analyzer changed during replay")
    return dict(revision=spec["revision"], analyzer_sha256=before, results=results, dashboard_widths=widths)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("--dashboard", action="store_true")
    args = cli.parse_args()
    print(json.dumps(measure(args.checkout.resolve(), args.dashboard), indent=2))


if __name__ == "__main__":
    main()
