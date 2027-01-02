"""Publish signed fixture data to a temporary store, compare granted and local results.
All publishing is intercepted by the in-process fixture. Never use a production store.
"""

import json
import os
import shutil
import sqlite3
from contextlib import closing

from contextvoyage import engine, graph, hub
from tests.test_enterprise_transfer import Hybrid

for k in ["CONTEXTVOYAGE_STORE", "CONTEXTVOYAGE_STORE_FILE", "CONTEXTVOYAGE_TEST_POSTGRES"]:
    os.environ.pop(k, None)
fixture = Hybrid("test_explicit_publication_and_hub_restore")
try:
    fixture.setUp()
    root = fixture.source.root
    local = fixture.home / "dev"
    local.mkdir()
    for name in ("orders", "shipping"):
        shutil.copytree(root / name, local / name)

    def review(p, scope=None):
        with closing(sqlite3.connect(p)) as db:
            if scope:
                graph.restrict(db, scope)
            ans = graph.run(db, "impact_summary", paths=["orders/api.py"])
            return dict(
                complete=ans["complete"],
                services=sorted(g["service"] for g in ans["groups"]),
                warnings=ans["analysis"]["warnings"],
            )

    # A private edit exists even when the operator publishes committed HEAD.
    for directory in (local, root):
        p = directory / "orders/api.py"
        assert "order.cancelled" in p.read_text()
        p.write_text(p.read_text().replace("order.cancelled", "order.new_name"))
    pub = fixture.send(fixture.names)
    assert pub["published"] == fixture.revisions
    replica = fixture.home / "replica.sqlite"
    with closing(hub.Store(fixture.server)) as store:
        hub.sync(store, replica)
    private = fixture.home / "local.sqlite"
    with closing(sqlite3.connect(private)) as db:
        engine.index(db, local, code=True)
    result = dict(
        published=len(pub["published"]),
        private_after=review(private),
        published_all=review(replica),
        published_scoped=review(replica, ["orders", "shipping"]),
    )
    assert result["private_after"]["services"] == []
    assert result["published_all"]["services"] == ["shipping", "warehouse"]
    assert result["published_scoped"]["services"] == ["shipping"]
    print(json.dumps(result, indent=2))
finally:
    fixture.doCleanups()
