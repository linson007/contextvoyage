"""Static batch declarations, resource identities and scoped Spring bean joins."""

import re
from collections import defaultdict
from functools import lru_cache

from contextvoyage import schemas
from contextvoyage.test_selection import JAVA_TEST_DIR, is_test, java_tests

NAME = re.compile(r"[\w][\w.:-]{0,159}")
# Compute these links from source bindings and effective settings. Never publish
# a resolved target into a caller's words, excerpts or raw bindings.
LINKS = {
    "starts_step",
    "includes_step",
    "next_step",
    "from_step",
    "conditional_step",
    "uses_reader",
    "uses_processor",
    "uses_writer",
    "uses_tasklet",
    "uses_listener",
    "uses_decider",
    "uses_parent",
    "uses_flow",
    "uses_delegate",
    "launches_job",
    "invokes_method",
    "runs_component",
    "runs_job_detail",
    "uses_implementation",
    "uses_timing",
    "uses_resource",
    "reads_resource",
    "writes_resource",
}
LINK_SQL = ",".join("'" + rel + "'" for rel in sorted(LINKS))
ROLES = ("reader", "processor", "writer", "tasklet")
DECLARATIONS = {
    "declares_job",
    "declares_step",
    "declares_flow",
    "schedules",
    "batch_transition",
    "batch_component",
    "chunk_size",
    "scheduled_at",
    "batch_scope",
    "batch_template",
    "trigger_kind",
    "artifact_field",
    "batch_outcome",
    "batch_setting",
    "batch_selector",
    "batch_job_name",
    "batch_enabled",
    "batch_zone",
    "resource_location",
}
READS = ("reads_artifact", "reads_resource")
WRITES = ("writes_artifact", "writes_resource")
FILES_IN = {*READS, "declared_import"}
FILES_OUT = {*WRITES, "declared_export"}


def transfer_roles(rel):
    """A literal and a referenced Resource can describe the same file operation."""
    return READS if rel in READS else WRITES if rel in WRITES else (rel,)


CATALOG_RELATIONS = LINKS | DECLARATIONS | FILES_IN | FILES_OUT | {"observed_run"}
CATALOG_SQL = ",".join("'" + rel + "'" for rel in sorted(CATALOG_RELATIONS))
SHARED = re.compile(
    r"(?:(?:s3|gs|sftp|ftp|az)://[a-zA-Z0-9][\w.-]{0,252}(?::[0-9]{1,5})?|"
    r"https://[a-z0-9-]+\.blob\.core\.windows\.net)/[\w./-]{1,256}"
)
LOCAL = re.compile(r"(?:classpath:|file:)?[\w./-]{1,256}")
# Restrict extracted values to schedule syntax. Do not retain arbitrary
# free text from a property just because its key happens to end in ".cron".
CRON_PART = r"(?:[0-9LWC?,*/#-]|SUN|MON|TUE|WED|THU|FRI|SAT|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)+"
CRON = re.compile(
    rf"(?:{CRON_PART}\s+){{4,6}}{CRON_PART}|@(?:yearly|annually|monthly|weekly|daily|midnight|hourly|reboot)|-",
    re.I,
)
DURATION = re.compile(r"(?:\d{1,14}(?:ms|s|m|h|d)?|P[0-9DT.HMS]{1,32})", re.I)


def name(value):
    return value if value and NAME.fullmatch(value) else ""


def outcome(value):
    return value if value and re.fullmatch(r"[\w.*?-]{1,80}", value) else "?"


def shared(value):
    return bool(value and SHARED.fullmatch(value) and not {"", "..", "."}.intersection(value.split("/")[3:]))


def resource(path, value):
    """Only a complete remote location can identify an exchange across modules."""
    if shared(value):
        return "artifact:" + value
    if not value or not LOCAL.fullmatch(value) or value.endswith("/"):
        return
    if ".." in value.removeprefix("file:").removeprefix("classpath:").split("/"):
        return
    if re.match(r"(?:(?:classpath|file):)?/+(?:Users|home|private|root|etc|var/run/secrets)(?:/|$)", value):
        return
    # A working directory or mounted volume is a runtime choice. Even an
    # absolute file name is local to this source module.
    unit = re.split(r"(?:^|/)src/(?:main|test)/(?:java|resources)/", path, maxsplit=1)
    root = unit[0] if len(unit) > 1 else path.rpartition("/")[0]
    if "/src/test/" in "/" + path:
        root += "/src/test"
    return f"artifact:local:{root or '.'}#{value}"


def component(kind):
    for suffix, role in (
        (("ItemReader", "ItemStreamReader"), "reader"),
        (("ItemWriter", "ItemStreamWriter"), "writer"),
        ("ItemProcessor", "processor"),
        ("Tasklet", "tasklet"),
        ("JobExecutionDecider", "decider"),
        (("JobExecutionListener", "StepExecutionListener"), "listener"),
    ):
        if kind.removesuffix("Builder").endswith(suffix):
            return role


# Only extract settings that are useful to a workflow. Never store a property
# map, substitute runtime values, or keep an arbitrary value as timing evidence.
TIMING_PROPERTY = re.compile(
    r"[\w.-]{1,120}[._-](?:cron|cron-expression|fixed-delay|fixed-rate|initial-delay)", re.I
)
REFERENCE = re.compile(r"\$\{([\w.-]{1,150})\}")


def setting(path, key, value, line):
    from contextvoyage.extractors import config

    if TIMING_PROPERTY.fullmatch(key):
        valid = CRON if "cron" in key.lower().split(".")[-1] else DURATION
        rel = "batch_setting"
        selected = " ".join(value.split()) if len(value) <= 100 and valid.fullmatch(value) else ""
    elif key in ("spring.batch.job.name", "spring.batch.job.names"):
        jobs = [name(s.strip()) for s in value.split(",")]
        selected = ",".join(jobs) if len(value) <= 240 and all(jobs) else ""
        rel = "batch_selector"
    elif re.fullmatch(r"[\w-]{1,120}\.(?:job-name|jobName)", key):
        # A properties class can supply a job name built at runtime.
        selected = value if name(value) and len(value) <= 120 else ""
        rel = "batch_job_name"
    elif key == "spring.batch.job.enabled":
        selected = value.lower() if value.lower() in ("true", "false") else ""
        rel = "batch_enabled"
    else:
        return
    owner = config(path, key)
    target = (
        f"batch:{path}#" + selected.replace("#", "%23") if selected else f"unresolved:{path}:{line}#{key}"
    )
    yield owner, rel, target, line


class Facts:
    def __init__(self, path, ports):
        self.path = path
        self.ports = ports if ports is not None else []
        self.edges = {}
        self.operations = set()

    def edge(self, owner, rel, target, line):
        self.edges[owner, rel, target, line] = None
        self.operations.add((owner, rel))

    def define(self, owner, key, line):
        if key and not key.endswith(":"):
            self.ports.append((key, "batch_def", owner, line))

    def ref(self, owner, rel, key, line):
        if rel not in LINKS:
            raise ValueError("Unknown batch reference")
        self.ports.append((rel + ":" + (key or "?"), "batch_ref", owner, line))
        self.operations.add((owner, rel))

    def detail(self, owner, rel, value, line):
        # A chunk size or a cron literal is not a global join key.
        node = f"batch:{owner}#" + value.replace("#", "%23") if value else f"unresolved:{owner}@{line}#{rel}"
        self.edge(owner, rel, node, line)

    def transition(self, owner, previous, target, condition, line):
        if not previous:
            return
        status = outcome(condition)
        left, right = (key.rpartition(":")[2].rsplit("/", 1)[-1] or "?" for key in (previous, target))
        transition = f"transition:{owner}#{left} → {right}" + (
            f" [{status}]" if condition is not None else ""
        )
        self.edge(owner, "batch_transition", transition, line)
        self.ref(transition, "from_step", previous, line)
        self.ref(transition, "conditional_step" if condition is not None else "next_step", target, line)

    def timing(self, owner, kind, value, line, zone="", unit=""):
        valid = CRON if kind == "cron" else DURATION
        label = ""
        if value and (prop := REFERENCE.fullmatch(value)) and TIMING_PROPERTY.fullmatch(prop[1]):
            self.ref(owner, "uses_timing", "timing:" + prop[1], line)
            if zone:
                self.detail(owner, "batch_zone", zone if re.fullmatch(r"[\w/+:.-]{1,64}", zone) else "", line)
            return
        if value and len(value) <= 100 and valid.fullmatch(value):
            label = kind + " " + " ".join(value.split())
            if unit and re.fullmatch(r"[A-Z]{1,16}", unit):
                label += " " + unit.lower()
            if zone:
                label += " · " + (zone if re.fullmatch(r"[\w/+:.-]{1,64}", zone) else "unknown zone")
        self.detail(owner, "scheduled_at", label, line)

    def artifact(self, owner, role, value, line, protocol=""):
        if role not in ("reader", "writer"):
            return
        target = resource(self.path, value)
        if not target:
            target = f"unresolved:{owner}@{line}#{protocol or 'resource'}"
        self.edge(owner, "reads_artifact" if role == "reader" else "writes_artifact", target, line)

    def location(self, owner, value, line):
        target = resource(self.path, value) or f"unresolved:{owner}@{line}#resource"
        self.edge(owner, "resource_location", target, line)

    def fields(self, owner, values, line):
        if 0 < len(values) <= 100 and all(name(v) for v in values):
            for position, value in enumerate(values, 1):
                self.detail(owner, "artifact_field", f"{position} {value}", line)

    def sql(self, owner, value, line):
        if value and len(value) <= 8192 and not any(marker in value for marker in ("\0", "${", "#{", "{}")):
            for _, rel, table, _ in schemas.sql(self.path, value):
                if rel in ("reads_table", "writes_table"):
                    self.edge(owner, rel, table, line)


def test_source(path, tests):
    """Use the Java test directories for XML and application settings too."""
    return is_test(path, tests) or ("/src/main/" not in "/" + path and bool(JAVA_TEST_DIR.search(path)))


def resolve(db):
    """Prefer module-local beans. Only explicit parents can use a sibling module."""
    db.execute(f"DELETE FROM edges WHERE rel IN ({CATALOG_SQL}) AND rel IN ({LINK_SQL})")
    if (
        not db.execute("SELECT 1 FROM bindings WHERE role='batch_ref' OR role='batch_def' LIMIT 1").fetchone()
        and not db.execute(
            f"SELECT 1 FROM edges WHERE rel IN ({CATALOG_SQL}) AND rel='batch_selector' LIMIT 1"
        ).fetchone()
    ):
        return
    from contextvoyage.services import Catalog

    catalog = Catalog(db)
    tests = java_tests(db)

    @lru_cache(maxsize=4096)
    def scope(path):
        return (
            path.partition("/")[0] if "/" in path else "",
            catalog.module(path),
            test_source(path, tests),
        )

    defs = defaultdict(set)
    parents = defaultdict(set)
    for path, key, node, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='batch_def'"
    ):
        group = scope(path)
        definition = (node, path, line)
        defs[group, key].add(definition)
        if key.startswith("bean:"):
            top, _, test = group
            parents[top, test, key].add(definition)

        if key.startswith(("job:", "step:", "flow:")):
            defs[group, "candidate:" + key.partition(":")[0]].add(definition)

    resources = defaultdict(set)
    for src, dst in db.execute(
        f"SELECT src,dst FROM edges WHERE rel IN ({CATALOG_SQL}) AND rel='resource_location'"
    ):
        resources[src].add(dst)

    # Use effective settings only. Profile precedence has already been applied
    # by the Spring resolver. An unknown or conflicting selector cannot launch a job.
    selectors = defaultdict(list)
    switches = defaultdict(set)
    for path, src, rel, dst, line in db.execute(f"""
        SELECT path,src,rel,dst,line FROM edges WHERE rel IN ({CATALOG_SQL})
            AND rel IN ('batch_setting','batch_selector','batch_enabled')"""):
        group = scope(path)
        value = dst.rpartition("#")[2] if dst.startswith("batch:") else ""
        if rel == "batch_setting":
            defs[group, "timing:" + src.rpartition("/")[2]].add((src, path, line))
        elif rel == "batch_selector":
            selectors[group].append((path, src, value, line))
        else:
            switches[group].add(value)

    # Resolve task:scheduled ref="bean" method="run" against the XML
    # class, even when its Java component has a different default name.
    bean_classes = defaultdict(set)
    for group, alias in defs:
        if alias.startswith("class:"):
            bean, _, cls = alias[6:].partition("/")
            if len(defs.get((group, "bean:" + bean), ())) == 1:
                bean_classes[group, bean].add(cls)

    def references():
        for group, items in selectors.items():
            if len(items) == 1 and items[0][2] and switches.get(group, {"true"}) == {"true"}:
                path, src, value, line = items[0]
                for job in sorted(set(value.split(","))):
                    yield path, "launches_job:jobName:" + job, src, line
        for (group, bean), classes in bean_classes.items():
            if len(classes) == 1:
                owner, path, line = next(iter(defs[group, "bean:" + bean]))
                yield path, "uses_implementation:type:" + next(iter(classes)), owner, line
        yield from db.execute("SELECT DISTINCT path,symbol,node,line FROM bindings WHERE role='batch_ref'")

    def joins():
        for path, key, owner, line in references():
            rel, _, alias = key.partition(":")
            if rel not in LINKS:
                raise ValueError("Unknown batch reference")
            candidates = defs.get((scope(path), alias), ())
            if alias.startswith("typed:"):
                kind, _, bean = alias[6:].partition("/")
                candidates = defs.get((scope(path), kind + ":" + bean), ())
                if not candidates:
                    candidates = defs.get((scope(path), "candidate:" + kind), ())
            if rel == "uses_parent" and not candidates and alias.startswith("bean:"):
                top, _, test = scope(path)
                candidates = parents.get((top, test, alias), ())
            if rel == "invokes_method" and alias.startswith("method:"):
                bean, _, method = alias[7:].partition("/")
                classes = bean_classes.get((scope(path), bean), ())
                if len(classes) == 1:
                    candidates = defs.get((scope(path), "method:" + next(iter(classes)) + "/" + method), ())
            # XML already cites the scheduled method and target bean. Add
            # a Java bridge only when the launcher implementation is indexed.
            if rel in ("invokes_method", "uses_implementation") and not candidates:
                continue
            if len(candidates) == 1:
                target = next(iter(candidates))[0]
            else:
                target = f"unresolved:{owner}@{line}#{alias.rpartition(':')[2] or '?'}"
            if rel in ("reads_resource", "writes_resource"):
                # Keep the reference and the configuration site independently
                # citable. Only a unique, literal Resource is an exchange.
                if not target.startswith("unresolved:"):
                    yield path, owner, "uses_resource", target, line
                locations = resources.get(target, ())
                location = next(iter(locations)) if len(locations) == 1 else ""
                # An unresolved reference belongs to the caller. The missing
                # location may be declared in a folder outside its grant.
                target = (
                    location if location.startswith("artifact:") else f"unresolved:{owner}@{line}#resource"
                )
            if owner != target:
                yield path, owner, rel, target, line

    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)", joins())
