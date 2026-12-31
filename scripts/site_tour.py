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


def review(root, request, excluded):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.index(db, root, exclude=excluded, code=True)
        reply = engine.dispatch(db, request, review_tools=True)
        if "error" in reply or reply["result"].get("isError"):
            raise ValueError("The walkthrough MCP request failed")
        report = json.loads(reply["result"]["content"][0]["text"])
        return sorted(
            (item["path"], item["line"])
            for group in report["impact"]["groups"]
            for item in group["evidence"]
            if item["target"] == "topic:order.cancelled"
        )


if __name__ == "__main__":
    print(json.dumps(walkthrough()))
