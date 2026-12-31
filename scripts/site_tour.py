"""Check the public walkthrough against the local MCP dispatcher and Commerce fixture."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from depvoyage import engine, web


def walkthrough():
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "review_change", "arguments": {"paths": ["orders/api.py"]}},
    }
    with TemporaryDirectory() as directory:
        root = Path(directory)
        web.sample(root)
        check_examples(root)
        citations = review(root, request, ("partners",))
        limited = review(root, request, ("partners", "warehouse"))
        if limited != [("shipping/listener.py", 1)]:
            raise ValueError("Update the tour to match the two-repository review")
        if citations != [("shipping/listener.py", 1), ("warehouse/release.py", 1)]:
            raise ValueError("Update the tour to match Commerce subscriber evidence")
        publisher = (root / "orders/api.py").read_text()
        if 'topic="order.cancelled"' not in publisher.splitlines()[2]:
            raise ValueError("Update the tour to match the Commerce publisher")
        return {"request": request, "publisher": publisher, "citations": citations, "limited": limited}


def check_examples(root):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=("partners",), code=True)
        lookup = call(db, "locate_code", query="POST /v1/orders/cancel", kind="implementations")
        if not any(
            hit["path"] == "orders/api.py" and hit["line"] == 1
            and any(edge["source"].endswith(".cancel_order") for edge in hit["evidence"])
            for hit in lookup["matches"]
        ):
            raise ValueError("Update the tour to match the cancellation handler")

        # The staging example also needs the synthetic telemetry in Partners.
        engine.index(db, root, code=True)
        incident = call(db, "diagnose_incident", trace="a" * 32, environment="staging")
        finding = incident["analysis"]["findings"][0]
        if not (
            finding["service"] == "warehouse" and finding["cause"] == "timeout"
            and "504" in finding["explanation"]
            and any(site["path"] == "warehouse/release.py" and site["line"] == 3 for site in finding["sources"])
        ):
            raise ValueError("Update the tour to match the staging timeout")


def call(db, name, **arguments):
    request = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    return dispatch(db, request)


def dispatch(db, request, *, review_tools=False):
    reply = engine.dispatch(db, request, review_tools=review_tools)
    if "error" in reply or reply["result"].get("isError"):
        raise ValueError("The walkthrough MCP request failed")
    return json.loads(reply["result"]["content"][0]["text"])


def review(root, request, excluded):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=excluded, code=True)
        report = dispatch(db, request, review_tools=True)
        return sorted(
            (item["path"], item["line"])
            for group in report["impact"]["groups"]
            for item in group["evidence"]
            if item["target"] == "topic:order.cancelled"
        )


if __name__ == "__main__":
    print(json.dumps(walkthrough()))
