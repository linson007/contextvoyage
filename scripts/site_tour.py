"""Check the public walkthrough against the local MCP dispatcher and Commerce fixture."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine, web


def request(name, **arguments):
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }


def walkthrough():
    calls = {
        "status": request("index_status"),
        "route": request("locate_code", query="POST /v1/orders/cancel", kind="implementations"),
        "subscribers": request("references", node="topic:order.cancelled", kind="consumers"),
        "review": request("review_change", paths=["orders/api.py"]),
        "explore": request("contextvoyage_explore", query="Who calls cancel_order?"),
        "incident": request("diagnose_incident", trace="a" * 32, environment="staging"),
        "column": request("database_schema", table="table:~orders/sales.orders", column="total_amount"),
        "batch": request("list_batches", section="files", query="stock.csv"),
        "rename": request(
            "simulate_proposal",
            operation="rename_event",
            node="topic:order.cancelled",
            replacement="topic:order.revoked",
        ),
    }
    with TemporaryDirectory() as directory:
        root = Path(directory)
        web.sample(root)
        caller = check_examples(root, calls)
        citations = subscribers(root, calls, ("partners",))
        limited = subscribers(root, calls, ("partners", "warehouse"))
        if limited != [("shipping/listener.py", 1)]:
            raise ValueError("Update the tour to match the two-repository review")
        if citations != [("shipping/listener.py", 1), ("warehouse/release.py", 1)]:
            raise ValueError("Update the tour to match Commerce subscriber evidence")
        publisher = (root / "orders/api.py").read_text()
        if 'topic="order.cancelled"' not in publisher.splitlines()[2]:
            raise ValueError("Update the tour to match the Commerce publisher")
        # The extended dashboard fixture includes SQL and MyBatis source.
        web.sample(root, dashboard=True)
        with closing(sqlite3.connect(":memory:")) as db:
            engine.index(db, root, code=True)
            column_uses = column_evidence(dispatch(db, calls["column"]))
            batch = dispatch(db, calls["batch"])
            if sorted(
                (edge["relation"], edge["path"], edge["line"])
                for item in batch["items"]
                if item["name"] == "s3://commerce-reports/stock.csv"
                for edge in item["evidence"]
            ) != [
                ("declared_import", "partners/stock.contextvoyage.jsonl", 1),
                ("writes_artifact", "warehouse/stock.xml", 18),
            ]:
                raise ValueError("Update the playground to match the stock export")
            rename = dispatch(db, calls["rename"])
            if sorted(
                (item["path"], item["line"], item["status"])
                for item in rename["details"]["subscriptions"]
            ) != [(path, line, "replacement_not_seen") for path, line in citations]:
                raise ValueError("Update the playground to match the proposed topic rename")
        return {
            **calls,
            **column_uses,
            "caller": caller,
            "publisher": publisher,
            "citations": citations,
            "limited": limited,
        }


def column_evidence(result):
    """Check named queries, wildcard uses and declared application mappings."""
    queries = [
        (item["relation"], item["path"], item["line"], item["possible"])
        for item in result["items"]
        if item["relation"] in ("reads_column", "writes_column", "reads_all_columns")
    ]
    if sorted(queries) != [
        ("reads_all_columns", "orders/OrderMapper.xml", 15, True),
        ("reads_column", "orders/OrderMapper.xml", 7, False),
        ("writes_column", "orders/OrderMapper.xml", 12, False),
    ] or result["next_offset"] is not None:
        raise ValueError("Update the playground to match the Commerce column uses")
    mappings = sorted(
        (item["path"], item["line"], item["detail"], item["possible"])
        for item in result["items"]
        if item["relation"] == "maps_column"
    )
    if mappings != [
        ("orders/OrderMapper.xml", 4, "OrderSummary.totalAmount", False),
        ("orders/model.py", 4, "Order.total", False),
    ]:
        raise ValueError("Update the playground to match the Commerce column mappings")
    return {
        "queries": sorted((path, line) for _, path, line, _ in queries),
        "mappings": [(path, line) for path, line, _, _ in mappings],
    }


def check_examples(root, calls):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=("partners",), code=True)
        status = dispatch(db, calls["status"])
        if not status["source_search"] or status["parse_errors"] or status["files"] != 7:
            raise ValueError("Update the playground to match the three-folder index")
        lookup = dispatch(db, calls["route"])
        if not any(
            hit["path"] == "orders/api.py"
            and hit["line"] == 1
            and any(edge["source"].endswith(".cancel_order") for edge in hit["evidence"])
            for hit in lookup["matches"]
        ):
            raise ValueError("Update the tour to match the cancellation handler")
        caller = caller_example(dispatch(db, calls["explore"], explore=True, root=root))

        # The staging example also needs the synthetic telemetry in Partners.
        engine.index(db, root, code=True)
        incident = dispatch(db, calls["incident"])
        finding = incident["analysis"]["findings"][0]
        if not (
            finding["service"] == "warehouse"
            and finding["cause"] == "timeout"
            and "504" in finding["explanation"]
            and "orders" in finding["explanation"]
            and any(
                site["path"] == "warehouse/release.py"
                and site["line"] == 3
                and site["deployment"] == "unknown"
                for site in finding["sources"]
            )
        ):
            raise ValueError("Update the tour to match the staging timeout")
        return caller


def caller_example(answer):
    """Publish only the verified Commerce caller, never the full MCP response."""
    path = "orders/tests/test_cancel.py"
    calls = [
        edge
        for edge in answer["evidence"]
        if edge["relation"] == "py_calls"
        and edge["source"] == "python:orders/tests/test_cancel.py.test_cancel"
        and edge["target"] == "python:orders/api.py.cancel_order"
        and edge["definition"]["path"] == "orders/api.py"
        and edge["definition"]["line"] == 2
        and edge["path"] == path
        and edge["line"] == 4
    ]
    if (
        len(calls) != 1
        or answer["truncated"]
        or answer["gaps"] != ["uncited_files_unchecked"]
        or answer["snapshot_info"]["coverage"]["working_tree_scanned"]
        or answer["analysis"]["working_tree"] != "cited_files_checked"
    ):
        raise ValueError("Update the tour to match the verified caller of cancel_order")
    line, digest = calls[0]["line"], calls[0]["digest"]
    if not any(
        test["path"] == path and test["line"] == line and test["digest"] == digest
        for test in answer["suggested_tests"]
    ):
        raise ValueError("The cancellation test is no longer suggested")
    for snippet in answer["snippets"]:
        if snippet["path"] == path and snippet["digest"] == digest:
            offset = line - snippet["line"]
            lines = snippet["untrusted_lines"]
            if 0 <= offset < len(lines) and lines[offset].strip() == 'await cancel_order("123")':
                return {"path": path, "line": line, "code": lines[offset].strip()}
    raise ValueError("The indexed excerpt no longer contains the cited call")


def dispatch(db, request, **options):
    reply = engine.dispatch(db, request, **options)
    if "error" in reply or reply["result"].get("isError"):
        raise ValueError("The walkthrough MCP request failed")
    return json.loads(reply["result"]["content"][0]["text"])


def subscribers(root, calls, excluded):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=excluded, code=True)
        report = dispatch(db, calls["review"], review_tools=True)
        citations = sorted(
            (item["path"], item["line"])
            for group in report["impact"]["groups"]
            for item in group["evidence"]
            if item["target"] == "topic:order.cancelled"
        )
        query = request("contextvoyage_explore", query="Who consumes order.cancelled?", source="none")
        answer = dispatch(db, query, explore=True, root=root)
        consumers = sorted(
            (edge["path"], edge["line"])
            for edge in answer["evidence"]
            if edge["relation"] == "consumes" and edge["target"] == "topic:order.cancelled"
        )
        refs = dispatch(db, calls["subscribers"])
        referenced = sorted((edge["path"], edge["line"]) for edge in refs["evidence"])
        if consumers != citations or referenced != citations or answer["snippets"]:
            raise ValueError("Explore, Review and references must agree on the Commerce subscribers")
        return consumers


if __name__ == "__main__":
    print(json.dumps(walkthrough()))
