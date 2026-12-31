"""Read-only workflow catalog shared by CLI, MCP, local dashboard and Commerce."""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import PurePosixPath

from contextvoyage import batch, evidence
from contextvoyage.services import Catalog
from contextvoyage.test_selection import java_tests

SECTIONS = ("jobs", "schedules", "steps", "exports", "imports", "files", "runs")
EXPORTS = batch.FILES_OUT
IMPORTS = batch.FILES_IN
FILES = EXPORTS | IMPORTS
IO = FILES | {"reads_table", "writes_table", "publishes", "consumes"}
DEFINITIONS = {"declares_job", "declares_step", "declares_flow"}
ROOTS = {
    "declares_job": "jobs",
    "declares_step": "steps",
    "declares_flow": "steps",
    "schedules": "schedules",
    "observed_run": "runs",
}
PARENTS = {"starts_step", "includes_step", "uses_flow"}
TRIGGERS = {"launches_job", "invokes_method", "schedules", "runs_component", "runs_job_detail"}
# Follow a file operation up through custom implementations and delegates
# without treating a shared location as a link between unrelated jobs.
UPSTREAM = (
    TRIGGERS
    | PARENTS
    | {
        "uses_reader",
        "uses_writer",
        "uses_processor",
        "uses_tasklet",
        "uses_listener",
        "uses_decider",
        "uses_delegate",
        "uses_implementation",
        "uses_parent",
        "batch_component",
    }
)
LABELS = {
    "declares_job": "Job",
    "declares_step": "Step",
    "declares_flow": "Flow",
    "schedules": "Schedule",
    "batch_component": "Component",
    "batch_transition": "Transition",
    "batch_outcome": "Outcome",
    "starts_step": "First step",
    "includes_step": "Step",
    "uses_reader": "Reader",
    "uses_writer": "Writer",
    "uses_processor": "Processor",
    "uses_tasklet": "Tasklet",
    "uses_listener": "Listener",
    "uses_decider": "Decider",
    "launches_job": "Launch",
    "trigger_kind": "Trigger",
    "scheduled_at": "Timing",
    "artifact_field": "Column",
    "batch_scope": "Scope",
    "batch_template": "Template",
    "reads_artifact": "Import",
    "reads_resource": "Import",
    "writes_resource": "Export",
    "uses_resource": "Resource bean",
    "resource_location": "Location",
    "writes_artifact": "Export",
    "reads_table": "Reads table",
    "writes_table": "Writes table",
    "batch_setting": "Configured value",
    "batch_selector": "Startup selection",
    "batch_job_name": "Configured job name",
    "batch_enabled": "Startup enabled",
    "uses_timing": "Timing property",
    "batch_zone": "Time zone",
    "uses_implementation": "Implementation",
    "observed_run": "Observed run",
    "declared_import": "Declared import",
    "declared_export": "Declared export",
}
PAGE = 25
MAX_TRAIL = 40
MAX_SITES = 12


def label(node):
    kind, _, value = node.partition(":")
    if kind in ("job", "step", "flow"):
        return value.rpartition("#")[2].rsplit("/", 1)[-1]
    if kind == "artifact" and value.startswith("local:"):
        return value.partition("#")[2] + " (local)"
    if kind == "config":
        return value.rsplit("/", 1)[-1]
    if kind == "java":
        return value.rpartition(".java.")[2]
    if kind in ("batch", "xml", "component", "schedule", "transition", "unresolved"):
        return value.rpartition("#")[2].replace("%23", "#")
    return value or node


def framework(path):
    return {
        ".java": "Java",
        ".xml": "Spring XML",
        ".yml": "Kubernetes",
        ".yaml": "Kubernetes",
        ".jsonl": "Manifest",
    }.get(PurePosixPath(path).suffix, "Other")


class Index:
    """Only join facts from the caller's visible SQLite views, never from main.*."""

    def __init__(self, db):
        self.db = db
        self.catalog = Catalog(db)
        self.tests = java_tests(db)
        self.out = defaultdict(list)
        self.incoming = defaultdict(list)
        self.roots = defaultdict(list)
        self.extra = set()
        configured = defaultdict(dict)
        unnamed = defaultdict(list)
        for row in db.execute(f"""SELECT e.src,e.rel,e.dst,e.path,e.line,f.digest
                FROM edges e JOIN files f ON f.path=e.path WHERE rel IN ({batch.CATALOG_SQL})
                ORDER BY e.path,e.line,e.rel,e.src,e.dst"""):
            src, rel, dst, path, *_ = row
            if rel == "batch_job_name":
                value = label(dst) if dst.startswith("batch:") else ""
                configured[self.catalog.module(path), self.test(path)].setdefault(value, row)
            elif rel == "declares_job" and label(src) == "?":
                unnamed[self.catalog.module(path), self.test(path)].append(src)
            self.out[src].append(row)
            if rel in UPSTREAM and not dst.startswith("batch:"):
                self.incoming[dst].append(row)
            if rel in ROOTS:
                self.roots[ROOTS[rel]].append(row)
            if rel in FILES:
                self.roots["exports" if rel in EXPORTS else "imports"].append(row)
                if dst.startswith("artifact:"):
                    self.roots["files"].append(row)
            if rel in ("uses_writer", "uses_reader") and dst.startswith("unresolved:"):
                self.roots["exports" if rel == "uses_writer" else "imports"].append(row)

        # Attach a visible setting as display evidence only. Never rename the
        # graph node or turn a configured label into a startup selection.
        self.job_names = {}
        for group, jobs in unnamed.items():
            values = configured.get(group, {})
            if len(jobs) == len(values) == 1 and "" not in values:
                name, setting = next(iter(values.items()))
                self.job_names[jobs[0]] = name
                self.out[jobs[0]].append(setting)

        for rows in self.out.values():
            rows.sort(
                key=lambda r: (
                    r[1] != "batch_job_name",
                    r[4],
                    {"starts_step": 0, "includes_step": 1, "batch_transition": 2}.get(r[1], 0),
                )
            )

        # JDBC, messaging and framework adapters belong in the catalog only
        # when they participate in a batch. Ordinary application SQL stays out.
        for dst, incoming in self.incoming.items():
            for row in incoming:
                if row[1] not in ("uses_writer", "uses_reader") or dst.startswith("unresolved:"):
                    continue
                section = "exports" if row[1] == "uses_writer" else "imports"
                if not any(edge[1] in FILES for edge in self.out.get(dst, ())):
                    self.roots[section].append(row)

    def enrich(self, node):
        if node in self.extra or not node.startswith(("java:", "xml:", "component:")):
            return
        self.extra.add(node)
        self.out[node].extend(
            self.db.execute(
                """SELECT e.src,e.rel,e.dst,e.path,e.line,f.digest
            FROM edges e JOIN files f ON f.path=e.path WHERE src=? AND rel IN
            ('reads_table','writes_table','publishes','consumes','handles') ORDER BY e.path,e.line,e.rel,e.dst""",
                (node,),
            )
        )

    def trail(self, root, section):
        """Show incoming triggers and outgoing steps without walking into another job via a shared step."""
        src, rel, dst, *_ = root
        result = []
        seen = {root}
        expanded = set()
        clipped = False

        def visit(node, depth, direction):
            nonlocal clipped
            if (node, direction) in expanded:
                return
            expanded.add((node, direction))
            self.enrich(node)
            rows = self.incoming.get(node, ()) if direction == "up" else self.out.get(node, ())
            for edge in rows:
                source, role, target, path, n, digest = edge
                if section in ("imports", "exports") and rel in FILES and role in IO:
                    continue
                if (
                    edge in seen
                    or role in ("from_step", "next_step", "conditional_step")
                    and not target.startswith("unresolved:")
                ):
                    continue
                if direction == "trigger" and role not in (
                    "scheduled_at",
                    "trigger_kind",
                    "consumes",
                    "handles",
                    "schedules",
                    "batch_zone",
                    "batch_selector",
                    "uses_timing",
                ):
                    continue
                if depth > 8 or len(result) >= MAX_TRAIL:
                    clipped = True
                    return
                seen.add(edge)
                other = source if direction == "up" else target
                title = LABELS.get(role, role.replace("_", " ").capitalize())
                if role in DEFINITIONS:
                    title = "Definition"
                elif direction == "up" and role not in TRIGGERS:
                    kind = source.partition(":")[0]
                    title = kind.capitalize() if kind in ("job", "flow", "step") else "Component"
                elif role in PARENTS and target.startswith("flow:"):
                    title = "First flow" if role == "starts_step" else "Flow"
                result.append(
                    dict(
                        role=title,
                        symbol=label(other),
                        node=other,
                        relation=role,
                        path=path,
                        line=n,
                        digest=digest,
                        depth=depth,
                        unresolved=target.startswith("unresolved:"),
                        quality="Inferred" if role == "batch_job_name" else evidence.quality(role, target),
                    )
                )
                if direction == "up":
                    visit(other, depth + 1, "trigger")
                    visit(other, depth + 1, "up")
                elif (
                    (direction == "down" or role == "uses_timing")
                    and role not in IO
                    and not target.startswith(("unresolved:", "batch:"))
                ):
                    visit(other, depth + 1, "down")

        if section not in ("files", "runs"):
            if section != "schedules":
                visit(src, 0, "up")
            if rel in ("uses_writer", "uses_reader", "schedules"):
                visit(dst, 0, "down")
            if section not in ("exports", "imports") or rel in FILES:
                visit(src, 0, "down")
        return result, clipped

    def scheduled(self, node, depth=0):
        if depth > 4:
            return False
        return any(
            rel == "schedules"
            or (rel in ("invokes_method", "runs_job_detail") and self.scheduled(src, depth + 1))
            for src, rel, *_ in self.incoming.get(node, ())
        )

    def triggers(self, job):
        result = set()
        for launcher, rel, *_ in self.incoming.get(job, ()):
            if rel != "launches_job":
                continue
            triggers = {
                label(dst) for _, kind, dst, *_ in self.out.get(launcher, ()) if kind == "trigger_kind"
            }
            if launcher.startswith("config:"):
                triggers.add("Startup")
            if self.scheduled(launcher):
                triggers.add("Scheduled")
                triggers.discard("Launcher")
            result.update(triggers or {"Launcher"})
        return sorted(result or {"Unknown"})

    def counts(self, scopes, scope, tests, team):
        """Category totals reflect the selected team, source scope and test toggle."""

        @lru_cache(maxsize=4096)
        def visible(path):
            return (
                (scope is None or scopes.for_path(path) == scope)
                and (tests or not self.test(path))
                and (not team or team in self.catalog.teams(path))
            )

        result = {}
        for kind in SECTIONS:
            rows = (row for row in self.roots[kind] if visible(row[3]))
            result[kind] = len({r[2] for r in rows}) if kind == "files" else sum(1 for _ in rows)
        return result

    def test(self, path):
        return batch.test_source(path, self.tests)

    def rows(self, section, scopes=None):
        @lru_cache(maxsize=4096)
        def details(path):
            owners, source = self.catalog.owners(path)
            return dict(
                service=self.catalog.component_name(path),
                owners=owners,
                owner_source=source,
                teams=self.catalog.teams(path, (owners, source)),
                language=framework(path),
                scope=scopes.for_path(path) if scopes else "",
                test=self.test(path),
            )

        for edge in self.roots[section]:
            src, rel, dst, path, n, digest = edge
            info = details(path)
            node = dst if section in ("imports", "exports", "files", "runs") else src
            role = LABELS[rel]
            if section == "jobs":
                role = " · ".join(self.triggers(src))
            if rel == "schedules" and src.startswith("schedule:"):
                role = "CronJob" if path.endswith((".yml", ".yaml")) else "Scheduled task"
            name = self.job_names.get(node, label(node))
            symbol = label(src if node == dst else dst)
            if rel.startswith("declared_") or rel == "observed_run":
                info = dict(info, service=label(src))
            observation = {}
            if rel == "observed_run":
                raw = self.db.execute(
                    "SELECT body FROM excerpts WHERE path=? AND line=?", (path, n)
                ).fetchone()
                if raw:
                    record = json.loads(raw[0])
                    observation = {
                        k: record[k]
                        for k in ("observed_at", "environment", "status", "duration_ms")
                        if k in record
                    }
                    symbol = " · ".join(str(v) for v in observation.values())
            unresolved = dst.startswith("unresolved:") or name == "?"
            site = dict(
                **info,
                role=role,
                path=path,
                line=n,
                digest=digest,
                symbol=symbol,
                source=src,
                target=dst,
                relation=rel,
                unresolved=unresolved,
                **observation,
            )
            site["search"] = " ".join(
                (path, src, dst, name, symbol, role, info["language"], info["service"], *info["owners"])
            )
            key = (node,) if section == "files" else (node, path, n, src, rel)
            yield key, name, site, edge

    def expand(self, site, edge, section):
        trail, clipped = self.trail(edge, section)
        site.update(trail=trail, truncated=clipped)
        site["unresolved"] |= any(r["unresolved"] for r in trail)
        site["search"] += " " + " ".join(f"{r['role']} {r['symbol']} {r['path']}" for r in trail)


def groups(
    index,
    section,
    *,
    scopes=None,
    query="",
    scope=None,
    tests=False,
    unresolved=False,
    filters=None,
    export=False,
    options=None,
    offset=0,
    limit=PAGE,
):
    from contextvoyage.dashboard_browse import matches

    filters = dict(filters or {})
    if section == "jobs" and filters.get("role"):
        filters["trigger"] = filters.pop("role")
    tokens = query.lower().split()
    items = {}
    for key, name, site, edge in index.rows(section, scopes):
        if filters.get("team") and filters["team"] not in site["teams"]:
            continue
        if options is not None:
            for role in site["role"].split(" · "):
                options.setdefault((site["path"], role, site["service"]), dict(site, role=role))
        if filters.get("trigger") and filters["trigger"] not in site["role"].split(" · "):
            continue
        if not export and (
            not matches(site, filters)
            or (scope is not None and site["scope"] != scope)
            or (not tests and site["test"])
        ):
            continue
        # Search includes nested steps. For unfiltered pages expand only
        # returned rows, keeping memory linear in the number of declarations.
        if unresolved or tokens:
            summary = site["search"]
            index.expand(site, edge, section)
            if (unresolved and not site["unresolved"]) or not all(
                t in site["search"].lower() for t in tokens
            ):
                continue
            del site["trail"]
            site["search"] = summary
        if key not in items:
            items[key] = dict(
                name=name,
                node=key[0],
                section="" if section == "files" else site["service"],
                evidence=[],
                total=0,
            )
        item = items[key]
        item["total"] += 1
        if export or len(item["evidence"]) < MAX_SITES:
            item["evidence"].append((site, edge))
    ordered = sorted(items.values(), key=lambda i: (i["section"].lower(), i["name"].lower(), i["node"]))
    if section == "runs":
        from datetime import datetime

        ordered.sort(
            key=lambda i: datetime.fromisoformat(i["evidence"][0][0]["observed_at"].replace("Z", "+00:00")),
            reverse=True,
        )
    page = ordered if export else ordered[offset : offset + limit]
    for item in page:
        sites = []
        for site, edge in item["evidence"]:
            index.expand(site, edge, section)
            if not export:
                del site["search"]
            sites.append(site)
        item["evidence"] = sites
    return page, len(ordered)


def list_batches(
    db,
    section="jobs",
    query="",
    service="",
    tests="exclude",
    status="all",
    offset=0,
    limit=10,
    trigger="",
    language="",
):
    """List one bounded page of workflows and their cited steps or exchanges."""
    index = Index(db)
    if trigger and section != "jobs":
        raise ValueError("Use trigger with the jobs section")
    rows, total = groups(
        index,
        section,
        query=query,
        filters={"service": service, "language": language, "trigger": trigger},
        tests=tests == "include",
        unresolved=status == "unresolved",
        offset=offset,
        limit=limit,
    )
    return dict(
        section=section,
        items=rows,
        total=total,
        next_offset=offset + limit if offset + limit < total else None,
        parse_errors=db.execute("SELECT count(*) FROM files WHERE error IS NOT NULL").fetchone()[0],
        coverage="Static declarations and potential links. Runs require supplied observations. Dynamic configuration, custom adapters and missing parsers can leave gaps.",
    )


def browse(
    db, kind="jobs", query="", scope=None, tests=False, unresolved=False, offset=0, filters=None, method=""
):
    from contextvoyage.dashboard_browse import facets
    from contextvoyage.dashboard_catalog import Scopes

    if (
        kind not in SECTIONS
        or method != ""
        or not isinstance(query, str)
        or len(query) > 250
        or (scope is not None and not isinstance(scope, str))
        or type(tests) is not bool
        or type(unresolved) is not bool
        or type(offset) is not int
        or offset < 0
        or (
            filters is not None
            and (
                not isinstance(filters, dict)
                or not all(
                    k in ("language", "team", "role", "service", "owner") and isinstance(v, str)
                    for k, v in filters.items()
                )
            )
        )
    ):
        raise ValueError("Choose valid batch filters.")
    scopes = Scopes(db)
    options = {}
    index = Index(db)
    counts = index.counts(scopes, scope, tests, (filters or {}).get("team"))
    items, total = groups(
        index,
        kind,
        scopes=scopes,
        query=query,
        scope=scope,
        tests=tests,
        unresolved=unresolved,
        filters=filters,
        options=options,
        offset=offset,
    )
    return dict(
        items=items,
        counts=counts,
        total=total,
        next_offset=offset + PAGE if offset + PAGE < total else None,
        facets=facets(options.values()),
        scope_label=scopes.label,
        scopes=sorted(scopes.labels.items()),
        methods=[],
        available_methods=[],
    )


def demo_snapshot(db):
    from contextvoyage.dashboard_catalog import Scopes

    scopes = Scopes(db)
    index = Index(db)
    return dict(
        scope_label=scopes.label,
        scopes=sorted(scopes.labels.items()),
        methods=[],
        page_size=PAGE,
        citations=MAX_SITES,
        sections={kind: groups(index, kind, scopes=scopes, export=True)[0] for kind in SECTIONS},
    )
