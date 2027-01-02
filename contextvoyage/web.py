"""Private, single-user dashboard. Shares managed indexes with project commands."""

import argparse
import fcntl
import hashlib
import json
import logging
import os
import secrets
import shlex
import sqlite3
import subprocess
import threading
import webbrowser
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import (
    __version__,
    dashboard_browse,
    dashboard_catalog,
    batch_catalog,
    dashboard_search,
    dashboard_views,
    database,
    engine,
    evidence,
    folders,
    graph,
    impact,
    insights,
    jobs,
    onboarding,
    org_api,
    org_providers,
    org_worker,
    organization,
    workspace_admin,
    worktrees,
)
from contextvoyage.services import Catalog

HERE = Path(__file__).parent
DASHBOARD_WORKER_SECONDS = 5
CHECKOUT_SOURCE_FILE = "dashboard-checkout-root"


def sample(root, *, dashboard=False):
    files = {
        "orders/CODEOWNERS": "* @shop/orders\n",
        "shipping/CODEOWNERS": "* @shop/shipping\n",
        "warehouse/CODEOWNERS": "* @shop/warehouse\n",
        "orders/api.py": """@app.post("/v1/orders/cancel")
async def cancel_order(order_id):
    await broker.publish({"order_id": order_id}, topic="order.cancelled")
""",
        "orders/tests/test_cancel.py": """from orders.api import cancel_order

async def test_cancel():
    await cancel_order("123")
""",
        "warehouse/release.py": """@broker.subscriber("order.cancelled")
def release(event):
    requests.post("https://wms.example/release", json=event)
""",
        "shipping/listener.py": """@broker.subscriber("order.cancelled")
def cancel_shipment(event):
    requests.post("https://carrier.example/cancel", json=event)
""",
        "partners/rules.contextvoyage.jsonl": (HERE / "sample.jsonl").read_text(),
        "partners/timeout.incident.jsonl": (HERE / "sample.incident.jsonl").read_text(),
    }
    if dashboard:
        files["orders/schema.sql"] = """CREATE TABLE sales.customers (
    id BIGINT PRIMARY KEY,
    email VARCHAR(120) UNIQUE
);

CREATE TABLE sales.orders (
    id BIGINT PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES sales.customers(id),
    total_amount DECIMAL(12, 2) NOT NULL,
    status VARCHAR(24) NOT NULL
);
CREATE INDEX orders_by_customer ON sales.orders (customer_id);
"""
        files["orders/OrderMapper.xml"] = """<mapper namespace="shop.OrderMapper">
  <resultMap id="summary" type="OrderSummary">
    <id column="order_id" property="orderId"/>
    <result column="amount" property="totalAmount"/>
    <result column="status" property="status"/>
  </resultMap>
  <sql id="fields">id AS order_id, total_amount AS amount, status</sql>
  <select id="find" resultMap="summary">
    SELECT <include refid="fields"/> FROM sales.orders WHERE id = #{id}
  </select>
  <update id="adjust">
    UPDATE sales.orders SET total_amount = #{totalAmount} WHERE id = #{id}
  </update>
  <select id="export">
    SELECT * FROM sales.orders WHERE status = #{status}
  </select>
</mapper>
"""
        files["orders/model.py"] = """class Order(Base):
    __tablename__ = "orders"
    __table_args__ = {"schema": "sales"}
    total = mapped_column("total_amount", Numeric(12, 2))
"""
        files["warehouse/stock.xml"] = """<beans xmlns="http://www.springframework.org/schema/beans"
       xmlns:batch="http://www.springframework.org/schema/batch"
       xmlns:task="http://www.springframework.org/schema/task">
  <batch:job id="nightlyStock">
    <batch:step id="exportStock" next="archive">
      <batch:tasklet>
        <batch:chunk reader="inventory" writer="stockFile" commit-interval="100"/>
      </batch:tasklet>
    </batch:step>
    <batch:step id="archive">
      <batch:tasklet ref="archiveStock"/>
    </batch:step>
  </batch:job>
  <bean id="inventory" class="org.springframework.batch.item.database.JdbcCursorItemReader">
    <property name="sql" value="select sku, quantity from inventory"/>
  </bean>
  <bean id="stockFile" class="org.springframework.batch.item.file.FlatFileItemWriter">
    <property name="resource" value="s3://commerce-reports/stock.csv"/>
  </bean>
  <bean id="archiveStock" class="commerce.ArchiveTasklet"/>
  <bean id="stockCleanup" class="commerce.StockCleanup"/>
  <task:scheduled-tasks>
    <task:scheduled ref="stockCleanup" method="purge" cron="0 0 3 * * *"/>
  </task:scheduled-tasks>
</beans>
"""
        files[
            "partners/stock.contextvoyage.jsonl"
        ] = """{"source":"service:partners","relation":"declared_import","target":"artifact:s3://commerce-reports/stock.csv"}
"""
        files["warehouse/application.properties"] = "spring.batch.job.name=nightlyStock\n"
        files[
            "warehouse/stock.contextvoyage.jsonl"
        ] = """{"source":"service:warehouse","relation":"observed_run","target":"run:warehouse/nightlyStock","observed_at":"2026-09-21T02:05:00Z","environment":"staging","status":"COMPLETED","duration_ms":28000}
"""
        files["shipping/listener.py"] += """
def request_cancellation(order_id):
    requests.post("http://orders/v1/orders/cancel", json={"order_id": order_id})
"""
    for path, body in files.items():
        dest = root / path
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(body)


def rows(db, sql, params=()):
    cursor = db.execute(sql, params)
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


# Constrain both columns of binding_symbol before checking the package boundary.
# Joining all uses of a common symbol to each other makes this quadratic.
LINKS = """SELECT path,src,rel,dst,line FROM edges
    UNION ALL
    SELECT r.path,r.node,r.role,d.node,r.line FROM bindings r
    JOIN bindings d ON d.symbol=r.symbol
    WHERE d.role IN ('definition','alias_definition','package_definition')
      AND (d.role!='package_definition'
           OR substr(d.path,1,instr(d.path,'/')) != substr(r.path,1,instr(r.path,'/')))
      AND r.role IN ('py_calls','py_receiver')"""


def summary(db, path, *, overview=True, trace_details=False, dashboard=False):
    status = graph.provider_status(db)
    counts = dict(db.execute(f"SELECT rel,count(*) FROM ({LINKS}) GROUP BY rel")) if overview else {}
    services = rows(
        db,
        """SELECT CASE WHEN instr(path,'/') THEN substr(path,1,instr(path,'/')-1)
        ELSE '.' END AS folder, count(*) files,count(error) errors FROM files GROUP BY folder
        ORDER BY files DESC,folder""",
    )
    detail = (
        """,count(*) OVER() AS total,group_concat(DISTINCT service) AS services,
        sum(coalesce(json_extract(body,'$.error'),0)) AS errors,
        group_concat(DISTINCT json_extract(body,'$.http_status')) AS http"""
        if trace_details
        else ""
    )
    traces = (
        []
        if dashboard and not trace_details
        else rows(
            db,
            f"""SELECT trace,environment,max(at) AS latest,count(*) records{detail}
        FROM incidents WHERE trace IS NOT NULL GROUP BY trace,environment ORDER BY latest DESC LIMIT 101""",
        )
    )
    return dict(
        status=status,
        readiness=(
            dashboard_browse.coverage(db)
            if overview or status["native"]["files"] <= 5000
            else dict(deferred=True, languages={}, conflicts={}, missing={})
        ),
        counts=counts,
        folders=services,
        traces=traces,
        coverage=graph.COVERAGE,
        mcp=None if dashboard else onboarding.server(path),
        suggestions=onboarding.suggestions(db) if overview else [],
    )


class Workspace:
    def __init__(
        self,
        home,
        demo=True,
        *,
        progress=None,
        shared=None,
        review_state=None,
        directory=None,
        integrations=None,
        overlay=None,
        overlay_key=None,
    ):
        self.reader = None
        self.directory = directory
        # Read-only onboarding directory that assigns teams to a local Teams workspace.
        self.overlay = overlay
        self.overlay_key = overlay_key
        self.integrations = integrations
        self.worker = None
        self.shared = shared
        self.review_state = review_state
        self.progress = progress
        # Set only by the local CLI. Request bodies cannot opt into external helpers.
        self.compiler_options = {}
        self.home = home.resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.home.stat().st_mode & 0o077 or self.home.stat().st_uid != os.geteuid():
            raise ValueError("Use a private dashboard directory (mode 700)")
        self.catalog = self.home / "repos.json"
        self.repos = json.loads(self.catalog.read_text()) if self.catalog.exists() else {}
        if not demo:
            return
        with TemporaryDirectory() as tmp:
            sample(Path(tmp), dashboard=True)
            self.index("demo", Path(tmp))

    def workspace_details(self, key):
        path = self.home / (key + ".sqlite")
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                metadata = dict(
                    db.execute(
                        "SELECT key,value FROM metadata WHERE key IN ('refreshed_at','checkout_stats','checkout_times','full_refresh','worktrees')"
                    )
                )
                return {
                    "index": str(path),
                    "bytes": path.stat().st_size,
                    "worktrees": json.loads(metadata.get("worktrees", "{}")),
                    "indexed": metadata.get("full_refresh", metadata.get("refreshed_at")),
                    "times": json.loads(metadata.get("checkout_times", "{}")),
                    "repositories": json.loads(metadata.get("checkout_stats", "null")),
                }
        except (sqlite3.Error, ValueError):
            return {"unavailable": True}

    def selection(self, key):
        path = self.home / (key + ".sqlite")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            return folders.saved(db)

    def index(self, key, root, selection=None, job=None):
        if not root.is_dir() or root == root.parent:
            raise ValueError("Choose an existing project directory.")
        path = self.home / (key + ".sqlite")
        if selection is None:
            selection = (self.selection(key) or {}) if path.exists() else {}
        # A saved choice applies to later refreshes until a command line option changes it.
        selection = dict(selection)
        selection.update(self.compiler_options)
        if job is not None and job.java_modules is not None:
            selection["java_modules"] = job.java_modules
            if not job.java_modules:
                selection.pop("java_groups", None)
        if job is not None and job.java_groups:
            selection["java_modules"] = True
            selection["java_groups"] = job.java_groups
        # Local operator opt-in only. Browser requests cannot supply JAR paths.
        directory = self.home / (key + ".classpath")
        manifest = (
            directory / "manifest.json" if selection.get("java_modules") and directory.exists() else None
        )
        with jobs.writer(path) as db:
            if job:
                db.set_progress_handler(job.interrupted, 10000)
            return engine.index(
                db,
                root,
                code=True,
                progress=self.progress,
                folder_selection=selection,
                job=job,
                typescript=selection.get("typescript", False),
                go=selection.get("go", False),
                kotlin=selection.get("kotlin", False),
                java_modules=bool(selection.get("java_modules")),
                java_groups=selection.get("java_groups", ()),
                java_classpath=manifest,
            )

    def run(self, action, key="demo", value="", args=None):
        if args is not None and not isinstance(args, dict):
            raise ValueError("Invalid request arguments.")
        try:
            return self._run(action, key, value, args or {})
        except sqlite3.OperationalError as exc:
            if jobs.busy(exc):
                raise jobs.Busy("Workspace index is busy. Retry after the current update.") from exc
            raise

    def add(
        self,
        root,
        selection,
        parallel=None,
        *,
        choices=None,
        reset=False,
        java_modules=None,
        java_groups=None,
    ):
        return self.change(
            "add",
            None,
            str(root),
            {
                "parallel": parallel,
                "choices": choices or [],
                "reset": reset,
                "java_modules": java_modules,
                "java_groups": java_groups,
            },
            selection,
        )

    def catalog_entries(self):
        return json.loads(self.catalog.read_text()) if self.catalog.exists() else {}

    def checkout_choices(self, root, saved):
        """Changing a repository list must not silently replace another saved scope."""
        if (root / ".git").exists():
            raise ValueError(
                "Choose the parent of the repositories. Use init --only for folders inside one checkout."
            )
        available = folders.children(root)
        scope = (self.selection(saved) or {}) if saved else {}
        excluded = set(scope.get("exclude", []))
        names = {name for name, checkout in available.items() if checkout} - excluded
        details = self.workspace_details(saved) if saved else {}
        groups = details.get("worktrees", {})
        indexed = set(details.get("repositories") or {})
        indexed.update(path for group in groups.values() for path in group["members"])
        indexed = {path for path in indexed if "/" not in path and path != "."}
        # Newly cloned siblings are candidates, not part of the last successful scan.
        if not saved or scope.get("repos_only"):
            included = indexed
        elif "only" in scope:
            included = set(scope["only"])
        else:
            included = (indexed | (available.keys() - names) | {"."}) - excluded
        missing = included & (indexed - names)
        current = json.dumps([str(root), saved, scope, available, sorted(indexed)], sort_keys=True).encode()
        return {
            "names": sorted(names),
            "checked": sorted(included & names),
            "preserved": sorted(included - names - missing),
            "missing": sorted(missing),
            "hosts": scope.get("team_hosts", {}),
            "expected": scope.get("team_expected", scope.get("only")) if "team_hosts" in scope else None,
            "excluded": sorted(excluded),
            "excluded_checkouts": sorted(name for name in excluded if available.get(name)),
            "linked": [sorted(g["members"]) for g in groups.values() if len(g["members"]) > 1],
            "existing": bool(saved),
            "selection_id": hashlib.sha256(current).hexdigest(),
        }

    def team_selection(self, root, args, saved):
        choices = self.checkout_choices(root, saved)
        if args.get("selection_id") != choices["selection_id"]:
            raise ValueError("The workspace or checkout list changed. Choose repositories again.")
        chosen = args["only"]
        available = set(choices["names"])
        if isinstance(chosen, list) and all(isinstance(n, str) for n in chosen):
            folders.check_exclusions(chosen, choices["excluded"])
        if (
            not isinstance(chosen, list)
            or (not chosen and not saved)
            or args.get("repos_only")
            or any(not isinstance(n, str) or n not in available for n in chosen)
            or len(chosen) != len(set(chosen))
        ):
            raise ValueError("Choose distinct immediate Git checkouts under the workspace.")
        scope = (self.selection(saved) or {}) if saved else {}
        hosts = scope.get("team_hosts", {})
        omitted = [host for host, target in hosts.items() if target not in chosen]
        if omitted:
            if args.get("drop_hosts") != sorted(omitted):
                raise ValueError(
                    "A team host maps to an omitted checkout. Update the team configuration first."
                )
            scope["team_hosts"] = {h: t for h, t in hosts.items() if h not in omitted}
        # Exclusions can also suppress nested directories in every selected repository.
        scope.pop("repos_only", None)
        return folders.select_folders(scope, chosen + choices["preserved"])

    def publish(self, key, root):
        # Never wait for a workspace lock or parse files while holding this lock.
        with (self.home / "catalog.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            repos = self.catalog_entries()
            if root is None:
                del repos[key]
            else:
                repos[key] = str(root)
            temp = self.catalog.with_suffix(".tmp")
            temp.write_text(json.dumps(repos))
            temp.replace(self.catalog)
            self.repos = repos

    def change(self, action, key, value, args, selection=None):
        adding = action in ("add", "start_add")
        if adding:
            root = Path(value).expanduser()
            if not root.is_absolute():
                raise ValueError("Enter the full path, for example ~/projects/shop.")
            root = onboarding.root_for(root)
            if args.get("repos"):
                raise ValueError("Select repositories only when refreshing an existing workspace.")
        else:
            repos = self.catalog_entries()
            if key not in repos:
                raise ValueError("Select a local workspace.")
            root = Path(repos[key])
        lock = jobs.acquire(self.home, root)
        try:
            repos = self.catalog_entries()
            if adding:
                key = next((k for k, v in repos.items() if v == str(root)), secrets.token_hex(12))
                if "only" in args:
                    selection = self.team_selection(root, args, key if key in repos else None)
                if args.get("repos_only") is True:
                    if key in repos and not (self.selection(key) or {}).get("repos_only"):
                        raise ValueError(
                            "Workspace already saved. Use init --repos-only to change its scope."
                        )
                    selection = {**((self.selection(key) or {}) if key in repos else {}), "repos_only": True}
                if "team_name" in args:
                    if selection is None:
                        selection = (self.selection(key) or {}) if key in repos else {}
                    selection = dict(selection, team_name=organization.label(args["team_name"]))
            elif repos.get(key) != str(root):
                raise ValueError("Workspace removed. Reload the dashboard.")
            if action in ("remove", "delete_workspace"):
                with lock:
                    if action == "delete_workspace":
                        return workspace_admin.delete_workspace(self, key, args.get("confirmation"))
                    self.publish(key, None)
                    return {"key": key}
            job = jobs.Job(self.home, root, key, args)
            background = action in ("start", "start_add")

            def execute():
                with lock:
                    try:
                        self.index(key, root, selection, job)
                        if adding:
                            self.publish(key, root)
                    except (Exception, KeyboardInterrupt) as exc:
                        if isinstance(exc, (jobs.Cancelled, KeyboardInterrupt)) or job.stopped:
                            error = jobs.Cancelled("Refresh cancelled. The previous index is unchanged.")
                        elif isinstance(exc, sqlite3.Error) and jobs.busy(exc):
                            error = jobs.Busy("Workspace index is busy. Retry after the current update.")
                        else:
                            error = exc
                        job.update(str(error), "cancelled" if isinstance(error, jobs.Cancelled) else "failed")
                        if not background:
                            if isinstance(exc, KeyboardInterrupt):
                                raise
                            raise error
                        if not isinstance(error, jobs.Cancelled):
                            logging.exception("Workspace refresh failed")
                    else:
                        job.update("Index updated", "completed")

            if background:
                threading.Thread(target=execute, name="refresh-" + key, daemon=False).start()
            else:
                execute()
            return {"key": key, "id": job.data["id"]}
        except BaseException:
            lock.close()
            raise

    def preview_scope(self, value, args) -> dict:
        root = Path(value).expanduser()
        if not root.is_absolute():
            raise ValueError("Enter the full folder path.")
        root = onboarding.root_for(root)
        saved = next((k for k, v in self.catalog_entries().items() if v == str(root)), None)
        scope = (self.selection(saved) if saved else None) or {}
        if "only" in args:
            scope = self.team_selection(root, args, saved)
        if args.get("repos_only"):
            if saved and not scope.get("repos_only"):
                raise ValueError("Workspace already saved. Use init --repos-only to change its scope.")
            scope = {**scope, "repos_only": True}
        only = folders.selected(root, scope)
        skipped = engine.skipped_counts()
        skip = engine.SKIP.union(scope.get("exclude", ()))
        samples = []
        count = 0
        previous = self.workspace_details(saved).get("worktrees", {}) if saved else {}
        trees = worktrees.plan(root, skip, only, previous)
        sources = (
            source
            for name in sorted(worktrees.roots(trees))
            for source in engine.sources(
                root, skipped, skip, only=only, inactive=worktrees.excluded(trees), subtree=root / name
            )
        )
        for source in sources:
            if source.is_symlink() or not source.is_file():
                continue
            count += 1
            if len(samples) < 10:
                samples.append(str(source.relative_to(root)))
        return dict(
            count=count,
            repositories=sorted(trees),
            examples=samples,
            skipped=skipped,
            exclude=sorted(skip),
            only=sorted(only) if only is not None else None,
        )

    def change_review(self, db, key, args) -> dict:
        from contextvoyage import change_report

        engine.require_current_index(db)
        manifest = args.get("manifest")
        if key == "shared" and db.execute("SELECT 1 FROM metadata WHERE key='hub_synced_at'").fetchone():
            if not isinstance(manifest, str) or not manifest.strip():
                raise ValueError("Paste the expected repository manifest for Enterprise review.")
        elif manifest is not None:
            raise ValueError("Open a synchronized graph to check repository revisions.")
        root = Path(self.repos[key]) if key in self.repos else None
        staged = args.get("staged", False)
        if type(staged) is not bool or (
            (staged or "published" in args) and (not root or args.get("analysis_mode") != "compare")
        ):
            raise ValueError("Use Compare changes in a local Git workspace.")
        published = None
        if "published" in args:
            from contextvoyage import published_review

            published = published_review.dashboard_input(args["published"])
        requirement, capability, conditions = (
            args.get("requirement"),
            args.get("capability"),
            args.get("conditions", []),
        )
        if not isinstance(conditions, list) or ((conditions or capability) and not requirement):
            raise ValueError("Supply a business requirement and a list of conditions.")
        if manifest and (requirement or capability or conditions):
            raise ValueError("Review business intent separately from a synchronized release check.")
        if root and args.get("analysis_mode") in ("before", "proposed", "compare"):
            from contextvoyage import change_review

            options = argparse.Namespace(
                file=args["paths"],
                mode=args["analysis_mode"],
                repo=None,
                base=None,
                staged=staged,
                requirement=requirement,
                capability=capability,
                conditions=conditions,
                remove=None,
            )
            if (
                not options.file
                or not isinstance(options.file, list)
                or not all(isinstance(p, str) for p in options.file)
            ):
                raise ValueError("Select paths in an active checkout.")
            with jobs.acquire(self.home, root):
                try:
                    report = change_review.local(db, root, options, published=published)
                except subprocess.SubprocessError as exc:
                    raise ValueError("Cannot read Git revisions.") from exc
            # The separate, expiring panel never goes into the editable Markdown
            # or browser history. Keep scope and mismatch flags in the draft.
            comparison = report.pop("published_comparison", None)
            result = dict(report=report, markdown=change_review.render(report, True), choices=[])
            if comparison:
                result["published_comparison"] = comparison
                result["markdown"] += (
                    "\nOffline published callers omitted. Check the portal before sharing.\n"
                )
            return result
        report = change_report.build(db, args["paths"], manifest, root=root)
        if not manifest:
            from contextvoyage import change_review, review_service

            plan = change_review.proposal(db, requirement, conditions, capability)
            review_service.enrich(db, report, tuple(conditions))
            if plan:
                change_review.attach_policy(db, report, plan)
        choices = []
        markdown = change_report.markdown(report, provenance=args.get("provenance"), choices=choices)
        return {"report": report, "markdown": markdown, "choices": choices}

    @contextmanager
    def read_snapshot(self, path, action):
        directory = (
            self.directory
            if path == self.shared
            else (self.overlay if path.stem == self.overlay_key else None)
        )
        if self.reader and not directory and action in ("browse", "summary"):
            with self.reader.snapshot(path) as snapshot:
                yield snapshot
        else:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                context = {}
                if directory and action == "connections":
                    with organization.store(directory) as records:
                        organization.bind(db, records, organization.registry(directory))
                        context["team_names"] = {
                            "team:" + t["id"]: t["name"] for t in organization.teams(records).values()
                        }
                else:
                    organization.attach(db, directory)
                db.execute("BEGIN")
                yield db, context

    def _run(self, action, key, value, args):
        if key == "shared" and (
            not self.shared
            or action
            in (
                "remove",
                "delete_workspace",
                "deletion_preview",
                "workspace_checkouts",
                "refresh",
                "start",
                "import",
                "remove_export",
                "cancel",
                "job",
            )
        ):
            raise ValueError("Shared graphs are read-only.")
        if action == "deletion_preview":
            return workspace_admin.deletion_preview(self, key)
        if action == "workspace_checkouts":
            return workspace_admin.repository_choices(self, key)
        if action in ("add", "remove", "delete_workspace", "refresh", "start", "start_add"):
            return self.change(action, key, value, args)
        if action == "job":
            return jobs.status(self.home, key)
        if action == "cancel":
            return jobs.cancel(self.home, key, value)
        if action == "preview_scope":
            return self.preview_scope(value, args)
        if action == "team_checkouts":
            root = Path(value).expanduser()
            if not root.is_absolute():
                raise ValueError("Enter the full folder path.")
            root = onboarding.root_for(root)
            saved = next((k for k, v in self.catalog_entries().items() if v == str(root)), None)
            return self.checkout_choices(root, saved)
        if action in ("summary", "import", "compare", "branches", "compare_source", "remove_export"):
            self.repos = self.catalog_entries()
        if key not in ("demo", "shared") and key not in self.repos:
            raise ValueError("Workspace unavailable. Switch workspaces.")
        path = self.shared if key == "shared" else self.home / (key + ".sqlite")
        worker_graph = (
            key == "shared" and self.directory and path == organization.graph_path(self.directory).resolve()
        )
        if action == "enable_code_search":
            if not worker_graph or args:
                raise ValueError("Use the private local worker graph to enable code search")
            return org_worker.enable_code_search(self.directory)
        if action == "governance_status":
            if key != "shared" or not self.review_state:
                raise ValueError("Open a private graph with --review-state.")
            from contextvoyage import governance

            return governance.status(self.review_state, path, organization=self.directory)
        if action in ("compare", "branches", "compare_source"):
            fields = {"branches": ("repository",), "compare_source": ("repository", "ref", "path")}.get(
                action, ("repository", "base", "head")
            )
            if not all(isinstance(args.get(k), str) and args[k] for k in fields):
                raise ValueError("Choose a repository and two local revisions.")
            if key not in self.repos:
                raise ValueError("Select an indexed local Git workspace.")
            root = Path(self.repos[key])
            with jobs.acquire(self.home, root):
                group = self.workspace_details(key).get("worktrees", {}).get(args.get("repository"))
                if not group or not group["active"]:
                    raise ValueError("Choose an active checkout in this workspace.")
                directory = root / group["active"]
                if directory.resolve() != directory or not directory.is_relative_to(root):
                    raise ValueError("Checkout path changed. Reindex the workspace.")
                scope = self.selection(key) or {}
                if group["active"] == "." and "only" in scope:
                    raise ValueError("Comparing the root checkout requires the whole checkout in scope.")
                if worktrees.describe(directory)[0] != group["id"]:
                    raise ValueError("Checkout identity changed. Reindex the workspace.")
                try:
                    if action == "branches":
                        branches = worktrees.git(
                            directory,
                            "for-each-ref",
                            "--sort=-committerdate",
                            "--count=100",
                            "--format=%(refname:strip=2)",
                            "refs/heads",
                        )
                        return {"branches": branches.splitlines()}
                    exclude = scope.get("exclude", ())
                    if action == "compare_source":
                        return worktrees.compare_source(
                            directory, args["ref"], exclude, args["path"], args["line"]
                        )
                    report = worktrees.compare(
                        directory, args["base"], args["head"], exclude, merge_base=args.get("merge") == "on"
                    )
                    report["prefix"] = "" if group["active"] == "." else group["active"] + "/"
                    return report
                except subprocess.SubprocessError as exc:
                    raise ValueError("Could not read the selected Git revisions.") from exc
        if action == "remove_export" and key in self.repos:
            from contextvoyage.providers.store import remove_export

            with jobs.acquire(self.home, self.repos[key]), jobs.writer(path) as db:
                return remove_export(db, args["provider"], args["artifact"])
        if action == "import" and key in self.repos:
            from contextvoyage.providers import ingest

            artifact = Path(value).expanduser()
            if not artifact.is_absolute() or not artifact.is_file():
                raise ValueError("Provide a full path to a local JSON export.")
            with jobs.acquire(self.home, self.repos[key]), jobs.writer(path) as db:
                return ingest(
                    db,
                    args["provider"],
                    artifact,
                    attest=args.get("attest") is True,
                    preview=args.get("preview") is True,
                    expected=args.get("artifact"),
                    generation=args.get("generation"),
                )
        with self.read_snapshot(path, action) as (db, cache):
            if action == "organization":
                if key != "shared" or not self.directory:
                    raise ValueError("Run web --organization with a private directory to manage teams.")
                result = org_api.local(self.directory, db, self.integrations, **args)
                if args.get("method") == "directory":
                    result["worker"] = self.worker
                return result
            if "_generation" in args:
                args = dict(args)
                evidence.verify(db, args.pop("_generation"))
            if action == "ticket":
                from contextvoyage import ticket

                engine.require_current_index(db)
                return ticket.dashboard(db, args)
            if action == "change_review":
                return self.change_review(db, key, args)
            if action == "find_in_files":
                engine.require_current_index(db)
                return dashboard_search.find(db, **args)
            if action == "browse":
                changed = set()
                warning = None
                if isinstance(args.get("filters"), dict) and args["filters"].get("status") == "changed":
                    if key not in self.repos:
                        raise ValueError("Choose a managed Git workspace.")
                    engine.require_current_index(db)
                    repos = dashboard_views.local_changes(db, Path(self.repos[key]), collect=changed)[
                        "repositories"
                    ]
                    if not repos or any(r.get("error") for r in repos):
                        warning = "Git status unavailable for some or all checkouts. Check Local Changes in Team review."
                return dict(
                    dashboard_browse.browse(db, LINKS, changed=changed, cache=cache, **args), warning=warning
                )
            if action == "components":
                section = args.get("section", "architecture")
                team = args.get("team", "")
                if section not in ("architecture", "services", "folders", "files", "guide") or not isinstance(
                    team, str
                ):
                    raise ValueError("Choose an architecture level.")
                return insights.architecture(
                    db, section, args.get("query", ""), args.get("offset", 0), 20, expanded=True, team=team
                )
            if action == "services":
                return dashboard_views.services(db, **args)
            if action == "local_changes":
                if key not in self.repos:
                    raise ValueError("Select a managed local workspace to see Git changes.")
                engine.require_current_index(db)
                root = Path(self.repos[key])
                data = dashboard_views.local_changes(
                    db, root, args.get("offset", 0), query=args.get("query", "")
                )
                if args.get("check"):
                    changed = [f for repo in data["repositories"] for f in repo["changes"] if f["indexed"]]
                    states = dashboard_views.review_snapshot(db, root, [f["path"] for f in changed])
                    for file, state in zip(changed, states["files"]):
                        file["state"] = state["state"]
                return data
            if action == "freshness":
                return dashboard_views.freshness(db, **args)
            if action == "inventory":
                return dashboard_views.inventory(db, **args)
            if action == "package_details":
                package, offset, team = args.get("package"), args.get("offset", 0), args.get("team", "")
                if (
                    not isinstance(package, str)
                    or not isinstance(team, str)
                    or type(offset) is not int
                    or offset < 0
                ):
                    raise ValueError("Choose a package and a nonnegative offset")
                return impact.package_usage(db, package, offset, team=team)
            if action == "service_map":
                return dashboard_views.service_map(db, **args)
            if action == "connections":
                team_names = cache.get("team_names") if args.get("view") == "explore" else None
                return dashboard_views.connections(db, **args, team_names=team_names)
            if action == "file_review":
                result = dashboard_views.file_review(db, **args)
                server = onboarding.server(path)
                result["cli"] = shlex.join(
                    [
                        server["command"],
                        *server["args"][:-1],
                        "impact_summary",
                        "--path=" + result["file"]["path"],
                        "--limit",
                        "10",
                        "--offset",
                        str(args.get("offset", 0)),
                    ]
                )
                return result
            if action == "summary":
                overview = args.get("overview", True) or args.get("details", False)
                dashboard = bool(args.get("dashboard"))
                cache_key = "dashboard_summary" if dashboard else "summary"
                if overview or args.get("traces"):
                    base = summary(
                        db, path, overview=overview, trace_details=args.get("traces"), dashboard=dashboard
                    )
                else:
                    if cache_key not in cache:
                        cache[cache_key] = summary(db, path, overview=False, dashboard=dashboard)
                    base = cache[cache_key]
                result = dict(
                    base,
                    version=__version__,
                    repos=self.repos,
                    shared=bool(self.shared),
                    directory=key == "shared" and bool(self.directory),
                    governance=key == "shared" and bool(self.review_state),
                    enterprise=key == "shared"
                    and bool(
                        self.directory
                        or db.execute("SELECT 1 FROM metadata WHERE key='hub_synced_at'").fetchone()
                    ),
                )
                if self.directory or (self.overlay and key == self.overlay_key):
                    with organization.store(self.directory or self.overlay) as records:
                        settings = organization.settings(records)[1]
                        result["organization_name"] = settings["name"] if settings else None
                        if key == "shared" or self.overlay:
                            result["team_options"] = [
                                ("team:" + t["id"], t["name"]) for t in organization.teams(records).values()
                            ]
                elif key == "shared":
                    if "team_options" not in cache:
                        catalog = Catalog(db)
                        names = {
                            team for (p,) in db.execute("SELECT path FROM files") for team in catalog.teams(p)
                        }
                        cache["team_options"] = [(name, name.removeprefix("team:")) for name in sorted(names)]
                    result["team_options"] = cache["team_options"]
                if key in self.repos:
                    selection = folders.saved(db) or {}
                    result["workspace_team"] = selection.get("team_name", Path(self.repos[key]).name)
                elif key == "demo":
                    result["workspace_team"] = "Commerce"
                if dashboard:
                    if not args.get("files") and not args.get("overview"):
                        result.pop("folders")
                    if not args.get("traces"):
                        result.pop("traces")
                    if args.get("tools"):
                        result["mcp"] = onboarding.server(path)
                    else:
                        result.pop("mcp")
                if args.get("overview") and key in self.repos:
                    changes = dashboard_views.local_changes(db, Path(self.repos[key]))
                    paths = [
                        f["path"] for repo in changes["repositories"] for f in repo["changes"] if f["indexed"]
                    ]
                    result["attention"] = dict(
                        total=changes["total"],
                        unavailable=any(repo.get("error") for repo in changes["repositories"]),
                        checked=len(paths),
                        summary=graph.run(db, "review_change", paths=paths)["summary"] if paths else None,
                    )
                if args.get("tools"):
                    result["compact"] = sorted(graph.COMPACT)
                if args.get("tools") and key in self.repos:
                    from contextvoyage.providers.store import installed

                    result["explore_mcp"] = onboarding.server(path, explore=True)
                    if installed(db):
                        result["artifacts"] = rows(
                            db,
                            """SELECT provider,artifact, max(imported) imported, revision,peer_revision,count(*) links
                            FROM provider_links GROUP BY provider,artifact,revision,peer_revision ORDER BY provider,links DESC LIMIT 100""",
                        )
                if args.get("search") and result["status"]["native"]["source_search"]:
                    team = args.get("team", "")
                    selected = team if any(t == team for t, _ in result.get("team_options", [])) else ""
                    result["search"] = dashboard_search.options(db, selected)
                if (
                    args.get("search")
                    and worker_graph
                    and db.execute("SELECT 1 FROM metadata WHERE key='organization_worker'").fetchone()
                ):
                    result["local_worker_search"] = {
                        "has_source": bool(db.execute("SELECT 1 FROM chunks LIMIT 1").fetchone()),
                        "running": bool(self.worker),
                    }
                if args.get("impact"):
                    result["capabilities"] = [
                        n
                        for (n,) in db.execute(
                            "SELECT DISTINCT node FROM words WHERE node GLOB 'capability:*' OR node GLOB 'alias:*' ORDER BY node LIMIT 200"
                        )
                    ]
                    conditions = set()
                    for (body,) in db.execute(
                        "SELECT body FROM edges JOIN excerpts USING(path,line) WHERE rel IN ('blocks','supports') LIMIT 500"
                    ):
                        try:
                            rule = json.loads(body)
                            if isinstance(rule, dict) and isinstance(rule.get("conditions"), list):
                                conditions.update(c for c in rule["conditions"] if isinstance(c, str))
                        except (ValueError, TypeError):
                            continue
                    result["conditions"] = sorted(conditions)[:100]
                if args.get("compare") and key in self.repos:
                    result["checkouts"] = worktrees.load(db)
                if key not in ("demo", "shared"):
                    result["job"] = jobs.status(self.home, key)
                if args.get("workspaces"):
                    result["workspaces"] = {
                        k: dict(self.workspace_details(k), job=jobs.status(self.home, k))
                        for k in result["repos"]
                    }
                return result
            if action == "database":
                return database.database_schema(db, **args)
            if action == "batches":
                return batch_catalog.browse(db, **args)
            if action == "api":
                return dashboard_catalog.browse(db, **args)
            if action == "links":
                return rows(
                    db,
                    f"""SELECT src AS source,rel AS relation,dst AS target,path,line,body,files.digest
                    FROM ({LINKS}) LEFT JOIN excerpts USING(path,line) LEFT JOIN files USING(path)
                    WHERE instr(lower(src||' '||rel||' '||dst||' '||path),lower(?))>0
                    ORDER BY rel IN ('flows_to','controls','returns_to'),path,line,src,rel,dst LIMIT 201""",
                    (value,),
                )
            if action not in graph.FUNCTIONS or not isinstance(args, dict):
                raise ValueError("Unknown query.")
            if action == "search_code" and "filters" in args:
                engine.require_current_index(db)
                result = dashboard_search.ranked(db, **args)
            else:
                result = graph.run(db, action, **args)
            if action in ("expand_node", "find_path", "plan_business_change"):
                for row in result["evidence"]:
                    if row.get("provider", "native") == "native":
                        try:
                            row["body"] = graph.get_evidence(db, row["path"], row["line"], row["digest"])[
                                "untrusted_excerpt"
                            ]
                        except ValueError:
                            if key != "shared":
                                raise
                            # Hub bundles normally omit source excerpts.
                            row["body"] = None
            if action == "search_code":
                for hit in result["matches"]:
                    body = db.execute(
                        """SELECT body FROM chunks JOIN code_search ON id=code_search.rowid
                        WHERE path=? AND start=?""",
                        (hit["path"], hit["start"]),
                    ).fetchone()[0]
                    lines = body.split("\n")
                    index = hit["line"] - hit["start"]
                    first = max(0, index - 2)
                    hit["start"] += first
                    hit["body"] = "\n".join(s[:400] for s in lines[first : index + 3])
            return result


class DashboardServer(ThreadingHTTPServer):
    # Chrome can request the dashboard scripts and stylesheet in one burst.
    # Five pending connections (the default on older Python) can drop a script on macOS.
    request_queue_size = max(32, ThreadingHTTPServer.request_queue_size)


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reply(self, status, data, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def log_request(self, code="-", size="-"):
        # Keep local source queries and the private launch URL out of access logs.
        pass

    def do_GET(self):
        files = {
            "/": ("web.html", "text/html"),
            "/web.tasks.js": ("web.tasks.js", "text/javascript"),
            "/web.organization.js": ("web.organization.js", "text/javascript"),
            "/web.planner.js": ("web.planner.js", "text/javascript"),
            "/web.review.js": ("web.review.js", "text/javascript"),
            "/web.workspaces.js": ("web.workspaces.js", "text/javascript"),
            "/web.connections.js": ("web.connections.js", "text/javascript"),
            "/web.js": ("web.js", "text/javascript"),
            "/web.css": ("web.css", "text/css"),
        }
        if self.path not in files:
            return self.reply(404, {})
        name, mime = files[self.path]
        self.reply(200, (HERE / name).read_bytes(), mime)

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (
            self.path != "/api"
            or self.headers.get("Host") != host
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get("Authorization") != "Bearer " + self.server.token
        ):
            return self.reply(403, {"error": "Open the private link printed in your terminal."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError("Invalid request size.")
            data = self.server.workspace.run(**json.loads(self.rfile.read(length)))
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, RecursionError) as exc:
            return self.reply(400, {"error": str(exc)})
        self.reply(200, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    onboarding.workspace_options(parser)
    onboarding.organization_options(parser)
    parser.add_argument("--graph", type=Path, help="Open a local hub graph or replica read-only")
    parser.add_argument("--review-state", type=Path, help="Inspect a registered release with --graph")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    key = None
    if args.workspace is not None:
        try:
            key = onboarding.workspace_key(Workspace(args.home, demo=False).repos, args.workspace)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    start(args, key)


def saved_organization(home):
    path = home.resolve() / organization.DEFAULT_FILENAME
    try:
        with organization.store(path) as db:
            if organization.settings(db)[1]:
                return path
    except FileNotFoundError:
        pass
    return None


def save_checkout_source(directory, source):
    """Keep the approved path in the private, installation-specific worker cache."""
    cache = org_worker.cache(directory)
    with TemporaryDirectory(dir=cache) as temp:
        pending = Path(temp) / CHECKOUT_SOURCE_FILE
        pending.touch(mode=0o600)
        pending.write_bytes(os.fsencode(source.root))
        pending.replace(cache / CHECKOUT_SOURCE_FILE)


def saved_checkout_source(directory):
    path = org_worker.cache(directory) / CHECKOUT_SOURCE_FILE
    try:
        source = Path(os.fsdecode(org_providers.private(path, 16384)))
    except FileNotFoundError:
        return None
    if not source.is_absolute():
        raise ValueError("Expected an approved absolute checkout parent")
    return org_providers.CheckoutRoot(source)


def start(args, key=None):
    shared = getattr(args, "graph", None)
    review_state = getattr(args, "review_state", None)
    directory = getattr(args, "organization", None)
    root = getattr(args, "root", None)
    integrations = getattr(args, "integrations", None)
    if getattr(args, "checkout_root", None):
        integrations = org_providers.CheckoutRoot(args.checkout_root.expanduser().resolve(strict=True))
    poll = getattr(args, "worker_seconds", None)
    if (integrations or poll is not None) and not directory:
        raise SystemExit("Use --organization with provider settings.")
    if getattr(args, "allow_local", False) and poll is None:
        raise SystemExit("Use --allow-local only with --worker-seconds.")
    overlay = None
    if directory and args.workspace is not None and not (root or integrations or poll is not None):
        # Teams mode: read team assignments from an existing onboarding directory.
        overlay, directory = directory.expanduser().resolve(strict=True), None
        with organization.store(overlay) as records:
            if not organization.settings(records)[1]:
                raise SystemExit("Choose an onboarded organization directory.")
    if directory:
        if args.workspace is not None or root:
            raise SystemExit("Choose either an organization or a workspace.")
        providers = org_providers.configuration(integrations) if integrations else None
        if poll is not None and (
            not providers or not 1 <= poll <= 86400 or bool(shared) != ("publish" in providers)
        ):
            raise SystemExit(
                "Provide --integrations or --checkout-root and a 1–86400 second poll interval. Use --graph only for signed publishing."
            )
        with organization.store(directory, create=not directory.exists(), write=True):
            pass
    elif not (shared or review_state or root) and args.workspace is None:
        directory = saved_organization(args.home)
        if directory:
            try:
                integrations = saved_checkout_source(directory)
            except (ValueError, OSError):
                logging.getLogger(__name__).warning(
                    "Could not read the saved local Git source. Reopen Enterprise setup."
                )
            if integrations:
                poll = DASHBOARD_WORKER_SECONDS
    if directory:
        shared = shared or org_worker.local_graph(directory)
    if review_state and not shared:
        raise SystemExit("Use --review-state with --graph.")
    if shared:
        if args.workspace is not None or root:
            raise SystemExit("Choose either --graph or a workspace.")
        shared = shared.resolve(strict=True)
        with closing(sqlite3.connect(shared.as_uri() + "?mode=ro", uri=True)) as db:
            engine.require_current_index(db)
            meta = dict(db.execute("SELECT key,value FROM metadata"))
            if meta.get("mode") != "hub" and "replica" not in meta:
                raise SystemExit("Expected a synchronized hub graph or published replica.")
        key = "shared"
    try:
        server = DashboardServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        raise SystemExit(f"{exc}. Try --port 0 for a free port.")
    with server, closing(dashboard_browse.Reader()) as reader:
        server.workspace = Workspace(
            args.home,
            shared=shared,
            review_state=review_state,
            directory=directory,
            integrations=integrations,
            overlay=overlay,
            overlay_key=key if overlay else None,
        )
        stop = threading.Event()
        server.workspace.reader = reader
        if poll:
            start_worker(server.workspace, stop, poll, getattr(args, "allow_local", False))
        try:
            serve(server, key, not args.no_browser)
        finally:
            stop.set()


def start_worker(workspace, stop, poll, allow_local=False):
    workspace.worker = "Git worker starting"

    def process():
        while not stop.is_set():
            try:
                workspace.worker = "Git worker checking for jobs"
                org_worker.cycle(workspace.directory, workspace.integrations, allow_local=allow_local)
                workspace.worker = f"Git worker polling every {poll} s"
            except (ValueError, OSError, sqlite3.Error):
                workspace.worker = (
                    "Git worker could not check jobs. Verify the checkout folder or provider settings "
                    "and check for another coordinator."
                )
            stop.wait(poll)

    threading.Thread(target=process, name="organization-indexer", daemon=False).start()


def serve(server, key, launch, *, fallback=False):
    server.token = secrets.token_urlsafe(32)
    url = f"http://127.0.0.1:{server.server_port}/#{server.token}"
    if key:
        url += ":" + key
    if launch:
        try:
            opened = webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        if fallback and not opened:
            return False
    print(f"Open this private link on this computer\n{url}\nPress Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return True


if __name__ == "__main__":
    main()
