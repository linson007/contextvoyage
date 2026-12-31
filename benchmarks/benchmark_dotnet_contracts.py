"""Replay selected event registrations, sends and table mappings from dotnet/eShop."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_aspire, benchmark_enterprise as enterprise
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import web

PREFIX = "eShop/src/"
SEND = "OrderProcessor/Services/GracePeriodManagerService.cs"
ORDERS = "Ordering.API/Extensions/Extensions.cs"
PAYMENT = "PaymentProcessor/IntegrationEvents/EventHandling/OrderStatusChangedToStockConfirmedIntegrationEventHandler.cs"


def cases():
    result = {SEND: [[60, "publishes", "topic:dotnet:eShop:GracePeriodConfirmedIntegrationEvent"]]}
    for path, first, events in [
        (
            ORDERS,
            57,
            [
                "GracePeriodConfirmed",
                "OrderStockConfirmed",
                "OrderStockRejected",
                "OrderPaymentFailed",
                "OrderPaymentSucceeded",
            ],
        ),
        ("PaymentProcessor/Program.cs", 6, ["OrderStatusChangedToStockConfirmed"]),
        (
            "Catalog.API/Extensions/Extensions.cs",
            32,
            ["OrderStatusChangedToAwaitingValidation", "OrderStatusChangedToPaid"],
        ),
        (
            "Webhooks.API/Extensions/Extensions.cs",
            21,
            ["ProductPriceChanged", "OrderStatusChangedToShipped", "OrderStatusChangedToPaid"],
        ),
        (
            "WebApp/Extensions/Extensions.cs",
            45,
            [
                "OrderStatusChangedTo" + s
                for s in ("AwaitingValidation", "Paid", "StockConfirmed", "Shipped", "Cancelled", "Submitted")
            ],
        ),
    ]:
        result[path] = [
            [first + i, "consumes", "topic:dotnet:eShop:" + event + "IntegrationEvent"]
            for i, event in enumerate(events)
        ]
    for entity, table in [
        ("Buyer", "buyers"),
        ("ClientRequest", "requests"),
        ("Order", "orders"),
        ("OrderItem", "orderitems"),
        ("PaymentMethod", "paymentmethods"),
        ("CatalogBrand", "catalogbrand"),
        ("CatalogItem", "catalog"),
        ("CatalogType", "catalogtype"),
    ]:
        folder = "Catalog.API/Infrastructure" if entity.startswith("Catalog") else "Ordering.Infrastructure"
        path = folder + "/EntityConfigurations/" + entity + "EntityTypeConfiguration.cs"
        result[path] = [[7 if entity == "Order" else 8, "defines_table", "table:~eShop/" + table]]
    # These sends depend on a runtime argument, a branch, or a stored outbox event.
    result[PAYMENT] = [[32, "publishes", None]]
    result["Catalog.API/IntegrationEvents/CatalogIntegrationEventService.cs"] = [[18, "publishes", None]]
    result["Ordering.API/Application/IntegrationEvents/OrderingIntegrationEventService.cs"] = [
        [24, "publishes", None]
    ]
    return result


def measure(repo, dashboard=False):
    sites = cases()
    spec = dict(benchmark_aspire.SPEC, files={"src/" + p: v for p, v in sites.items()})
    enterprise.verify(repo, spec)
    with TemporaryDirectory() as temp:
        home = Path(temp).resolve()
        root = home / "src"
        for path in sites:
            dest = root / (PREFIX + path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((repo / "src" / path).read_bytes())
        workspace = web.Workspace(home / "state", demo=False)
        key = workspace.add(root, {})["key"]
        result = workspace.index(key, root)
        if result["removed"] or result["reindexed"] or result["errors"]:
            raise ValueError("Unstable source index")
        with closing(sqlite3.connect(home / "state" / (key + ".sqlite"))) as db:
            files = {PREFIX + k: v for k, v in sites.items()}
            expected = {(path, n, role): target for path, rows in files.items() for n, role, target in rows}
            observed = db.execute("""SELECT path,line,rel,dst FROM edges
                WHERE rel IN ('publishes','consumes','defines_table') ORDER BY path,line,dst""").fetchall()
            clean = [list(row) for row in observed if not row[3].startswith("unresolved:")]
            matches = sum(expected.get((path, line, role)) == target for path, line, role, target in clean)
            report = dict(
                revision=spec["revision"],
                analyzer_sha256=fingerprint(),
                files=len(files),
                sites=len(expected),
                citations=enterprise.score(db, root, files)["citations"],
                expected=sum(v is not None for v in expected.values()),
                matched=matches,
                unexpected=len(clean) - matches,
                contracts=clean,
                dynamic=[
                    dict(
                        path=path,
                        line=n,
                        flagged=any(
                            p == path and line == n and target.startswith("unresolved:")
                            for p, line, _, target in observed
                        ),
                    )
                    for (path, n, _), v in expected.items()
                    if v is None
                ],
            )
        report["dashboard_widths"] = (
            enterprise.dashboard(root, home / "state", key, {"files": files}) if dashboard else []
        )
    enterprise.verify(repo, spec)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("--dashboard", action="store_true")
    args = cli.parse_args()
    report = measure(args.checkout.resolve(), args.dashboard)
    print(json.dumps(report, indent=2))
    if (
        report["matched"] != report["expected"]
        or report["unexpected"]
        or report["citations"] != report["sites"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
