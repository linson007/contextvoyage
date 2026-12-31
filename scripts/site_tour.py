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
    review = request("review_change", paths=["orders/api.py"])
    explore = request("contextvoyage_explore", query="Who calls cancel_order?")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        web.sample(root)
        caller = check_examples(root, explore)
        citations = subscribers(root, review, ("partners",))
        limited = subscribers(root, review, ("partners", "warehouse"))
        if limited != [("shipping/listener.py", 1)]:
            raise ValueError("Update the tour to match the two-repository review")
        if citations != [("shipping/listener.py", 1), ("warehouse/release.py", 1)]:
            raise ValueError("Update the tour to match Commerce subscriber evidence")
        publisher = (root / "orders/api.py").read_text()
        if 'topic="order.cancelled"' not in publisher.splitlines()[2]:
            raise ValueError("Update the tour to match the Commerce publisher")
        return {
            "review": review,
            "explore": explore,
            "caller": caller,
            "publisher": publisher,
            "citations": citations,
            "limited": limited,
        }


def check_examples(root, explore):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=("partners",), code=True)
        lookup = dispatch(db, request("locate_code", query="POST /v1/orders/cancel", kind="implementations"))
        if not any(
            hit["path"] == "orders/api.py"
            and hit["line"] == 1
            and any(edge["source"].endswith(".cancel_order") for edge in hit["evidence"])
            for hit in lookup["matches"]
        ):
            raise ValueError("Update the tour to match the cancellation handler")
        caller = caller_example(dispatch(db, explore, explore=True, root=root))

        # The staging example also needs the synthetic telemetry in Partners.
        engine.index(db, root, code=True)
        incident = dispatch(db, request("diagnose_incident", trace="a" * 32, environment="staging"))
        finding = incident["analysis"]["findings"][0]
        if not (
            finding["service"] == "warehouse"
            and finding["cause"] == "timeout"
            and "504" in finding["explanation"]
            and any(
                site["path"] == "warehouse/release.py" and site["line"] == 3 for site in finding["sources"]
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
        and edge["target"] == "python:orders/api.py.cancel_order"
        and edge["path"] == path
        and edge["line"] == 4
    ]
    if (
        len(calls) != 1
        or answer["truncated"]
        or answer["gaps"]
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


def subscribers(root, review, excluded):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=excluded, code=True)
        report = dispatch(db, review, review_tools=True)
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
        if consumers != citations or answer["snippets"]:
            raise ValueError("Explore and Review must agree on the selected Commerce subscribers")
        return consumers


if __name__ == "__main__":
    print(json.dumps(walkthrough()))
