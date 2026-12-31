"""Shared directory actions. Paths and provider settings are supplied only by the operator."""

import sqlite3
import time
from contextlib import closing

from contextvoyage import context, engine, gateway, graph, org_providers
from contextvoyage import organization as org

METHODS = org.WRITES | {"directory", "audit", "dependency_map", "impact_summary", "file_at"}


def apply(records, action, params, *, actor="operator", admin=True, managed=(), visible=None):
    """Restrict delegated operators to scheduling indexed repositories they already own."""
    if action not in org.WRITES:
        raise ValueError("Unknown directory action")
    data = params.copy()
    expected = data.pop("version", None)
    if admin:
        if type(expected) is not int:
            raise ValueError("Reload the directory before saving")
        if visible is not None and action == "repositories":
            existing = org.repositories(records)
            for row in org.batch(data, "repositories"):
                if row["name"] not in visible:
                    raise PermissionError
                # Managed sources can only be enrolled on the operator host.
                if row.get("provider") and row["name"] not in existing:
                    raise PermissionError
    else:
        if action not in ("queue", "cancel"):
            raise PermissionError
        owned = {
            name
            for name, entry in org.repositories(records).items()
            if name in visible and entry["primary"] in managed
        }
        if not owned or not set(data.get("names", ())) <= owned:
            raise PermissionError
    return org.mutate(records, action, data, actor=actor, expected=expected)


def local(state, db, integrations, method, params=None):
    params = params or {}
    if not isinstance(params, dict):
        raise ValueError("Expected directory arguments")
    if method == "discover":
        org.fields(params, ["provider", "kind"])
        return {"items": org_providers.discover(integrations, params["provider"], params["kind"])}
    if method == "remove_repository":
        # Only the loopback operator dashboard can retire a registration. Keep
        # this action outside the shared gateway's method list.
        org.fields(params, ["name", "confirmation", "version"])
        if params["confirmation"] != params["name"] or type(params["version"]) is not int:
            raise ValueError("Reload and confirm the exact repository name")
        with org.store(state, write=True) as records:
            return org.mutate(records, method, {"name": params["name"]}, expected=params["version"])
    with org.store(state, write=method in org.WRITES) as records:
        if method == "directory":
            if isinstance(integrations, org_providers.CheckoutRoot):
                providers = ["local"]
            else:
                providers = (
                    sorted(org_providers.configuration(integrations)["providers"]) if integrations else []
                )
            return org.inventory(records, db, providers=providers)
        if method == "audit":
            return {"items": org.audit(records, **params)}
        return apply(records, method, params)


def shared(app, actor, allowed, scopes, tools, method, params, log):
    if method not in METHODS or "dependency_map" not in tools:
        raise PermissionError
    with org.store(app.organization, write=method in org.WRITES) as records:
        allowed = org.ceiling(records, actor, allowed)
        visible = {p for p in allowed if "/" not in p}
        if not visible:
            raise PermissionError
        config = org.settings(records)[1]
        admin = (
            "contextvoyage:admin" in scopes
            and actor in config["administrators"]
            and org.repositories(records).keys() <= visible
        )
        managed = org.affiliations(records, actor)[0] if "contextvoyage:manage" in scopes else set()
        if method in org.WRITES:
            result = apply(
                records, method, params, actor=actor, admin=admin, managed=managed, visible=visible
            )
        elif method == "audit":
            if not admin:
                raise PermissionError
            result = {"items": org.audit(records, **params)}
        else:
            path = app.paths[0]
            gateway.check_file(path.stat(), private=True)
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
                started = time.monotonic()
                db.set_progress_handler(lambda: time.monotonic() - started > 20, 10000)
                graph.restrict(db, sorted(visible))
                org.bind(db, records)
                db.execute("BEGIN")
                engine.require_current_index(db)
                if method == "directory":
                    result = org.inventory(records, db, visible=visible, admin=admin, managed=managed)
                    result.update(
                        source="file_at" in tools and context.active(db), impact="impact_summary" in tools
                    )
                elif method in tools:
                    # Permissions and ownership are now bound to the graph connection.
                    # Let the worker finish jobs while this snapshot is traversed.
                    records.commit()
                    result = graph.run(db, method, **params)
                else:
                    raise PermissionError
        # A failed durable audit must roll back the associated write.
        log("ok")
        return result
