"""In-memory ASGI bridge for the browser check. Only disposable identities and repositories."""

import asyncio
import base64
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_governance import application, READ
from tests.test_org_access import directory


async def exchange(app, data):
    frames = []

    async def receive():
        return {"type": "http.request", "body": data["body"].encode()}

    async def send(frame):
        frames.append(frame)

    headers = [(name.encode(), value.encode()) for name, value in data["headers"].items()]
    await app(
        {"type": "http", "path": data["path"], "method": data["method"], "headers": headers}, receive, send
    )
    return dict(
        status=frames[0]["status"],
        headers={k.decode(): v.decode() for k, v in frames[0]["headers"]},
        body=base64.b64encode(frames[1]["body"]).decode(),
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        app, sign, plan = application(Path(tmp))
        app.review_evidence = True
        app.organization = Path(tmp) / "org.sqlite"
        with closing(sqlite3.connect(app.paths[0])) as db, db:
            db.execute(
                "INSERT INTO files VALUES(?,?,?)", ("partners/invalid.py", "c" * 64, "SyntaxError at line 1")
            )
        directory(app.organization, plan)
        tokens = {name: sign(name) for name in ("orders", "shipping", "lead")}
        tokens["admin"] = sign("lead", READ + " contextvoyage:admin")
        print(json.dumps(tokens), flush=True)
        for line in sys.stdin:
            print(json.dumps(asyncio.run(exchange(app, json.loads(line)))), flush=True)
