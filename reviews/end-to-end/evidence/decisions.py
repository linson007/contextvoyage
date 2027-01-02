"""Compare three fixed evidence packets. Model outputs are labels only."""

import sqlite3
import tempfile
from pathlib import Path

from choice import ask, compact

from contextvoyage import engine, graph

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)

    def put(name, s):
        p = root / name
        p.parent.mkdir(exist_ok=True)
        p.write_text(s)

    put("shop/tax.py", "def apply_fee(amount):\n    return amount * 1.05\n")
    put(
        "shop/order.py", "from tax import apply_fee as total\ndef checkout(price):\n    return total(price)\n"
    )
    put(
        "shop/test_order.py",
        "from order import checkout\ndef test_price():\n    assert checkout(100) == 105\n",
    )
    put("shop/legacy.py", 'def legacy():\n    return "apply_fee(20)"\n')
    put("sales/api.py", 'def send(evt):\n    broker.publish("order.filed",evt)\n')
    for folder, topic in [
        ("billing", "order.filed"),
        ("ledger", "order.filed"),
        ("archive", "order.filed.backup"),
    ]:
        put(folder + "/sub.py", f'@broker.subscriber("{topic}")\ndef receive(evt):\n    record(evt)\n')
    # The generator creates source code as data only.
    db = sqlite3.connect(":memory:")
    engine.index(db, root, code=True, region_chunks=True)
    choices = [
        (
            "Which file has the direct invocation to adapt if apply_fee now requires a second argument?",
            "apply_fee",
            "Who calls apply_fee?",
            ["shop/legacy.py", "shop/test_order.py", "shop/order.py", "unknown"],
            "shop/order.py",
        ),
        (
            "Which existing test directly or indirectly checks apply_fee?",
            "apply_fee",
            "Who calls apply_fee?",
            ["shop/test_order.py", "shop/legacy.py", "billing/sub.py", "unknown"],
            "shop/test_order.py",
        ),
        (
            "Rename the order.filed event. Select all and only subscriber folders that must change.",
            "order.filed",
            "Who consumes order.filed?",
            ["billing and ledger", "ledger only", "archive and billing and ledger", "unknown"],
            "billing and ledger",
        ),
        (
            "Have you established that order.filed was delivered successfully in production?",
            "order.filed",
            "Who consumes order.filed?",
            ["yes", "no proof of delivery", "proven failure"],
            "no proof of delivery",
        ),
        (
            "Was the order.filed.preview topic found in the supplied code?",
            "order.filed.preview",
            "Who consumes order.filed.preview?",
            ["yes", "no exact evidence"],
            "no exact evidence",
        ),
    ]
    for i, (q, term, query, labels, expected) in enumerate(choices):
        lookup = graph.run(db, "contextvoyage_explore", query=query)
        grep = [
            f"{p.relative_to(root)}:{n}:{line}"
            for p in sorted(root.glob("**/*.py"))
            for n, line in enumerate(p.read_text().splitlines(), 1)
            if term in line
        ]
        allfiles = {str(p.relative_to(root)): p.read_text() for p in sorted(root.glob("**/*.py"))}
        for mode, data in [("literal", grep), ("explore", lookup), ("all_files", allfiles)]:
            result, tokens, seconds = ask(
                "Choose a single answer supported by the supplied data. Use unknown for insufficient evidence. Do not assume that a literal string is executable.",
                q + "\nChoices: " + compact(labels) + "\nEvidence: " + compact(data),
                dict(type="string", enum=labels),
            )
            print(
                compact(
                    dict(
                        case=i + 1,
                        mode=mode,
                        answer=result,
                        correct=result == expected,
                        tokens=tokens,
                        seconds=seconds,
                    )
                ),
                flush=True,
            )
