"""Map source paths, network names and owners onto services.

An operator-reviewed ``contextvoyage.services.json`` takes precedence over application
names, checkout folders, Kubernetes services and module directories, in that order.
"""

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from contextvoyage.json_util import unique
from contextvoyage.relations import COLUMN_RELATIONS, path_bindings

FILE = "contextvoyage.services.json"
CATALOG = {"catalog-info.yaml", "catalog-info.yml"}
NAME = re.compile(r"[A-Za-z0-9][\w.-]{0,127}")
HOST = re.compile(r"[a-z0-9][a-z0-9.-]{0,252}")
DECLARED, NAMED, FOLDER, CLUSTER, MODULE = range(5)


def line_of(source, value):
    offset = source.find(json.dumps(value))
    return source.count("\n", 0, offset) + 1 if offset >= 0 else 1


DEFAULT_KEYS = ("kafka_cluster", "database", "environment", "owner")


def check_settings(item):
    """Validate settings shared by service declarations and folder defaults."""
    for key in ("kafka_cluster", "database", "environment"):
        if key in item and (not isinstance(item[key], str) or not NAME.fullmatch(item[key])):
            raise ValueError("Invalid " + key)
    owner = item.get("owner")
    if owner is not None and (not isinstance(owner, str) or not re.fullmatch(r"team:\S.{0,120}", owner)):
        raise ValueError("Expected owner as team:name")


def bind_registry(db, rows):
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS org_services(symbol TEXT, role TEXT, node TEXT, line INTEGER)"
    )
    db.execute("DELETE FROM org_services")
    db.executemany("INSERT INTO org_services VALUES(?,?,?,?)", rows)


def declarations(path, source, ports):
    """Validate the whole registry before accepting any entry."""
    document = json.loads(source, object_pairs_hook=unique)
    if (
        not isinstance(document, dict)
        or not {"services"} <= set(document) <= {"services", "defaults"}
        or not isinstance(document["services"], list)
    ):
        raise ValueError("Expected a services list")
    # One object covers everything below the file. A list scopes each object by its own path.
    defaults = document.get("defaults", [])
    defaults = [defaults] if isinstance(defaults, dict) else defaults
    if not isinstance(defaults, list) or len(defaults) > 256:
        raise ValueError("Expected defaults as an object or a list")
    folders = set()
    for item in defaults:
        folder = item.get("path", ".") if isinstance(item, dict) else None
        parts = PurePosixPath(folder).parts if isinstance(folder, str) else ("..",)
        if ".." in parts or not folder or folder.startswith("/") or parts in folders:
            raise ValueError("Defaults need one unique path below the registry folder")
        folders.add(parts)
        if not set(item) <= set(DEFAULT_KEYS) | {"path"} or not set(item).intersection(DEFAULT_KEYS):
            raise ValueError("Expected defaults with owner, database, kafka_cluster or environment")
        check_settings(item)
    allowed = {"name", "path", "hosts", "gateway", "owner", "kafka_cluster", "database", "environment"}
    names = set()
    rows = []
    for item in document["services"]:
        if not isinstance(item, dict) or not {"name", "path"} <= set(item) <= allowed:
            raise ValueError("Each service needs name and path")
        name, folder = item["name"], item["path"]
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in names:
            raise ValueError("Expected unique service names")
        names.add(name)
        parts = PurePosixPath(folder).parts if isinstance(folder, str) else ("..",)
        if ".." in parts or folder.startswith("/"):
            raise ValueError("Service paths stay below the registry folder")
        hosts = item.get("hosts", [])
        if not isinstance(hosts, list) or any(not isinstance(h, str) or not HOST.fullmatch(h) for h in hosts):
            raise ValueError("Expected lowercase host names")
        gateway = item.get("gateway", [])
        if not isinstance(gateway, list) or any(
            not isinstance(g, dict)
            or not {"host", "prefix"} <= set(g) <= {"host", "prefix", "strip"}
            or not isinstance(g["host"], str)
            or not (HOST.fullmatch(g["host"]) or g["host"] == "{}")
            or not isinstance(g["prefix"], str)
            or not g["prefix"].startswith("/")
            or type(g.get("strip", False)) is not bool
            for g in gateway
        ):
            raise ValueError("Expected gateway host and prefix")
        check_settings(item)
        base = PurePosixPath(path).parent / folder
        row = dict(item, path="" if str(base) == "." else str(base) + "/")
        rows.append((json.dumps(row, sort_keys=True), "svc_declared", name, line_of(source, name)))
    for item in defaults:
        base = PurePosixPath(path).parent / item.get("path", ".")
        row = dict(item, path="" if str(base) == "." else str(base) + "/")
        rows.append(
            (json.dumps(row, sort_keys=True), "svc_defaults", "defaults", line_of(source, "defaults"))
        )
    ports.extend(rows)
    return []


def codeowners(path, source, ports):
    for number, line in enumerate(source.split("\n"), 1):
        fields = re.sub(r"(?<!\\)#.*", "", line).split()
        if fields and not fields[0].startswith(("[", "^[", "!")):
            ports.append((fields[0], "svc_codeowner", " ".join(fields[1:]), number))
    return []


def backstage(path, source, ports):
    import yaml

    def get(node, *keys):
        for key in keys:
            if not isinstance(node, yaml.MappingNode):
                return None
            node = next((v for k, v in node.value if getattr(k, "value", None) == key), None)
        return node

    try:
        documents = list(yaml.compose_all(source, Loader=yaml.BaseLoader))
    except yaml.YAMLError as exc:
        raise ValueError("Malformed catalog YAML") from exc
    for document in documents:
        if getattr(get(document, "kind"), "value", None) != "Component":
            continue
        name = get(document, "metadata", "name")
        owner = get(document, "spec", "owner")
        if isinstance(name, yaml.ScalarNode) and NAME.fullmatch(name.value):
            team = ""
            if isinstance(owner, yaml.ScalarNode) and owner.value:
                team = "team:" + owner.value.rpartition("/")[2].removeprefix("group:")
            ports.append((name.value, "svc_catalog", team, name.start_mark.line + 1))
    return []


@lru_cache(maxsize=4096)
def pattern(rule):
    """Compile the CODEOWNERS subset of gitignore patterns."""
    body = rule.strip("/")
    expression = ""
    i = 0
    while i < len(body):
        if body.startswith("**/", i):
            expression += "(?:.*/)?"
            i += 3
        elif body.startswith("**", i):
            expression += ".*"
            i += 2
        else:
            char = body[i]
            if char == "\\" and i + 1 < len(body):
                i += 1
                char = re.escape(body[i])
            else:
                char = {"*": "[^/]*", "?": "[^/]"}.get(char, re.escape(char))
            expression += char
            i += 1
    # A trailing /* covers direct children only. Other matches include a whole folder.
    tail = "/.*" if rule.endswith("/") else "" if body.endswith("/*") else "(?:/.*)?"
    anchored = "/" in rule.rstrip("/")
    return re.compile(("" if anchored else "(?:.*/)?") + expression + tail)


def workload(host):
    """Reduce an explicit cluster-local name to its Kubernetes service."""
    host = host.lower().rstrip(".")
    match = re.fullmatch(r"([a-z0-9-]+)\.[a-z0-9-]+\.svc(?:\.[a-z0-9.-]+)?", host)
    return match[1] if match else host


class Catalog:
    """Service lookups over one visible snapshot."""

    def __init__(self, db):
        checkout = db.execute("SELECT value FROM metadata WHERE key='root_checkout'").fetchone()
        self.checkout = checkout[0] if checkout else ""
        self.directory = {}
        if db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='org_owners'").fetchone():
            self.directory = {p: json.loads(v) for p, v in db.execute("SELECT path,owners FROM org_owners")}
        self.declared = []
        self.defaults = {}
        self.applications = {}
        self.catalog = {}
        self.rules = defaultdict(list)
        self.owner_sites = defaultdict(list)
        self.cluster = defaultdict(set)
        roots = set()
        # Load directory defaults first so repository declarations take precedence.
        registry = (
            db.execute("SELECT symbol,role FROM org_services").fetchall()
            if db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='org_services'").fetchone()
            else []
        )
        for symbol, role in registry:
            row = json.loads(symbol)
            if role == "svc_declared":
                self.declared.append(row)
            else:
                self.defaults[row["path"]] = row
        table = path_bindings(db)
        for path, symbol, role, node, line in db.execute(
            f"SELECT path,symbol,role,node,line FROM {table} WHERE role GLOB 'svc_*' AND role IN "
            "('svc_declared','svc_defaults','svc_module','svc_catalog','svc_codeowner') ORDER BY path,line"
        ):
            folder = path.rpartition("/")[0]
            prefix = folder + "/" if folder else ""
            if role == "svc_declared":
                self.declared.append(json.loads(symbol))
                self.owner_sites[role, self.declared[-1]["path"]].append((path, line))
            elif role == "svc_defaults":
                row = json.loads(symbol)
                self.defaults[row["path"]] = row
                self.owner_sites[role, row["path"]] = [(path, line)]
            elif role == "svc_module":
                roots.add(prefix)
            elif role == "svc_catalog":
                roots.add(prefix)
                self.catalog.setdefault(prefix, set()).add((symbol, node))
                if node:
                    self.owner_sites[role, prefix].append((path, line))
            else:
                base = re.sub(r"(?:^|(?<=/))(?:\.github|\.gitlab|docs)/$", "", prefix)
                self.rules[base].append((symbol, node.split(), path, line))
        names = defaultdict(set)
        for path, value in db.execute("SELECT path,dst FROM edges WHERE rel='application_name'"):
            prefix = path.rpartition("src/main/resources/")[0]
            if not prefix and "/" in path and not path.startswith("src/main/resources/"):
                prefix = path.rpartition("/")[0] + "/"
            names[prefix].add(value.removeprefix("service:"))
        self.applications = {p: next(iter(v)) for p, v in names.items() if len(v) == 1}
        self.roots = {p for p in roots | set(self.applications) if p}
        if self.checkout:
            # Ordinary source folders belong to the root checkout. Nested Git
            # checkouts and explicit module boundaries still stand on their own.
            stats = db.execute("SELECT value FROM metadata WHERE key='checkout_stats'").fetchone()
            self.roots.update(p + "/" for p in json.loads(stats[0]) if p != ".")
        self.declared_paths = {row["path"]: row for row in self.declared}
        if registry:
            self.declared = [row for row in self.declared if self.declared_paths[row["path"]] is row]
        self.cached = {}
        for node, path in db.execute(
            f"SELECT node,path FROM {table} WHERE role GLOB 'deploy_*' AND role='deploy_selector'"
        ):
            self.cluster[node.rpartition("/")[2]].add(self.module(path))

    def module(self, path):
        """Find the closest module prefix, retaining the checkout for loose files."""
        folder = path.rpartition("/")[0]
        if folder in self.cached:
            return self.cached[folder]
        prefix = folder + "/" if folder else ""
        java = re.match(
            r"(.*?)(?:^|(?<=/))src/(?:main|test|integrationTest|intTest|functionalTest|it|testFixtures)/"
            r"(?:java|kotlin|resources)/",
            prefix,
        )
        result = "" if java and not java[1] else None
        while prefix:
            if prefix in self.declared_paths or prefix in self.roots or (java and prefix == java[1]):
                result = prefix
                break
            prefix = prefix[:-1].rpartition("/")[0]
            prefix = prefix + "/" if prefix else ""
        if result is None:
            result = folder.partition("/")[0] + "/" if folder and not self.checkout else ""
        self.cached[folder] = result
        return result

    @staticmethod
    def ancestors(path):
        folder = path if path.endswith("/") else path.rpartition("/")[0] + ("/" if "/" in path else "")
        while folder:
            yield folder
            folder = folder[:-1].rpartition("/")[0]
            if folder:
                folder += "/"
        yield ""

    def entry(self, path):
        """The most specific declaration wins."""
        if self.declared_paths:
            for folder in self.ancestors(path):
                if folder in self.declared_paths:
                    return self.declared_paths[folder]
        return None

    def setting(self, path, key):
        """A service's own declaration wins. Otherwise use the closest registry default."""
        if (value := (self.entry(path) or {}).get(key)) is not None:
            return value
        for folder in self.ancestors(path) if self.defaults else ():
            if (value := self.defaults.get(folder, {}).get(key)) is not None:
                return value
        return None

    def root(self, path):
        """Return the prefix that identifies one service."""
        entry = self.entry(path)
        return entry["path"] if entry else self.module(path)

    def service(self, path):
        if row := self.entry(path):
            return row["name"]
        prefix = self.module(path)
        if prefix in self.applications:
            return self.applications[prefix]
        named = self.catalog.get(prefix, ())
        if len(named) == 1:
            return next(iter(named))[0]
        if prefix:
            return prefix.rstrip("/").rpartition("/")[2]
        if self.checkout:
            return self.checkout
        return "(root)" if "/" in path else PurePosixPath(path).stem

    def component_name(self, path):
        """Keep loose root files together in dashboard views grouped by root."""
        if (
            "/" not in path
            and not self.checkout
            and "" not in self.declared_paths
            and "" not in self.applications
            and len(self.catalog.get("", ())) != 1
        ):
            return "Project root"
        return self.service(path)

    def owners(self, path, sites=None):
        """Return owners with the kind of record that named them."""
        if self.directory:
            # Explicit operator path assignments override repository-provided names.
            current = path.rstrip("/")
            while "/" in current:
                if current in self.directory:
                    return self.directory[current], "organization_path"
                current = current.rpartition("/")[0]
        row = self.entry(path)
        if row and row.get("owner"):
            if sites is not None:
                sites.extend(self.owner_sites["svc_declared", row["path"]])
            return [row["owner"]], "registry"
        # The last matching rule in the closest file wins, including an empty owner list.
        for base in self.ancestors(path) if self.rules else ():
            for rule, owners, source, line in reversed(self.rules.get(base, ())):
                if pattern(rule).fullmatch(path[len(base) :]):
                    if owners:
                        if sites is not None:
                            sites.append((source, line))
                        return ["team:" + o.lstrip("@") for o in owners], "codeowners"
                    break
        teams = sorted({team for _, team in self.catalog.get(self.module(path), ()) if team})
        if teams and sites is not None:
            sites.extend(self.owner_sites["svc_catalog", self.module(path)])
        if teams:
            return teams, "backstage"
        # Registry defaults only fill what no CODEOWNERS rule or catalog entry names.
        for folder in self.ancestors(path) if self.defaults else ():
            if owner := self.defaults.get(folder, {}).get("owner"):
                if sites is not None:
                    sites.extend(self.owner_sites["svc_defaults", folder])
                return [owner], "registry"
        if "/" in path and (owners := self.directory.get(path.partition("/")[0])):
            return owners, "organization"
        return [], None

    def teams(self, path, ownership=None, *, fallback=True):
        """Use directory assignments for team scope and keep file reviewers separate."""
        owners, source = ownership if ownership is not None else self.owners(path)
        if source == "organization_path":
            return owners
        repository = path.partition("/")[0] if "/" in path else ""
        return self.directory.get(repository, owners if fallback else [])

    def claims(self, aliases=None):
        """Index every network name with its evidence level and source prefix."""
        result = defaultdict(lambda: defaultdict(set))
        for row in self.declared:
            for host in {row["name"].lower(), *row.get("hosts", ())}:
                result[host][DECLARED].add(row["path"])
        for prefix, name in self.applications.items():
            result[name.lower()][NAMED].add(prefix)
        for prefix, rows in self.catalog.items():
            for name, _ in rows if len(rows) == 1 else ():
                result[name.lower()][NAMED].add(prefix)
        for name, prefixes in self.cluster.items():
            result[name][CLUSTER].update(prefixes)
        return result

    def gateway(self, host, path):
        """Apply the longest reviewed public route."""
        best = None
        for row in self.declared:
            for route in row.get("gateway", ()):
                prefix = route["prefix"].rstrip("/")
                if route["host"] != host:
                    continue
                # A `{}` segment in the prefix accepts any one segment, such as an API version.
                cut = len(prefix)
                if "{}" in prefix:
                    wanted = prefix.split("/")
                    given = path.split("/")
                    if len(given) < len(wanted) or any(
                        a != b and (a != "{}" or not b) for a, b in zip(wanted, given)
                    ):
                        continue
                    cut = len("/".join(given[: len(wanted)]))
                elif not (path == prefix or path.startswith(prefix + "/") or not prefix):
                    continue
                score = (cut, -prefix.count("{}"))
                match = (row, (path[cut:] or "/") if route.get("strip") else path)
                if best is None or score > best[0]:
                    best = score, match
                elif score == best[0] and match != best[1]:
                    best = score, None
        return best[1] if best else None


def settings(db):
    """Expose configured URLs and constants for deferred expressions."""
    configured = defaultdict(set)
    for path, line, node, target in db.execute(
        "SELECT path,line,src,dst FROM edges WHERE rel='resolves_to' AND src GLOB 'config:*'"
    ):
        configured[node].add((path, line, target))
    environment = defaultdict(list)
    constants = defaultdict(set)
    for path, line, symbol, role, node in db.execute(
        "SELECT path,line,symbol,role,node FROM bindings WHERE role GLOB 'svc_*' AND role IN ('svc_env','svc_const')"
    ):
        if role == "svc_env":
            name, owner = json.loads(symbol)
            environment[relaxed(name)].append((path, line, owner, node))
        else:
            constants[symbol].add((path, line, node))
            constants[symbol.rpartition(".")[2]].add((path, line, node))
    return configured, environment, constants


def relaxed(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def only(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else None


def normalize(target):
    """Staging and production overrides often differ only by namespace."""
    if not target.startswith("url:"):
        return target
    try:
        url = urlsplit(target[4:])
        port = f":{url.port}" if url.port else ""
    except ValueError:
        return target
    return "url:" + url._replace(netloc=workload(url.hostname or "") + port).geturl()


def reference(catalog, facts, path, key, kind, sites=None):
    """Resolve one key from the closest unambiguous declaration. Otherwise abstain."""
    from contextvoyage.extractors import config

    def select(rows):
        if sites is not None:
            sites.update((p, n) for p, n, _ in rows)
        return only(value for _, _, value in rows)

    configured, environment, constants = facts
    if key.endswith(".*"):
        # A runtime suffix can select any visible variant in one main-resource module.
        module, suffix = config(path, key[:-1]).rsplit("/", 1)
        repo = path.partition("/")[0] + "/" if module != "config:." else "src/"
        matches = defaultdict(dict)
        for node, rows in configured.items():
            owner, _, name = node.rpartition("/")
            variant = name.removeprefix(suffix)
            if variant == name or not re.fullmatch(r"[\w-]+", variant):
                continue
            visible = {
                row for row in rows if row[0].startswith(repo) and "/src/main/resources/" in "/" + row[0]
            }
            if visible:
                matches[owner][variant] = visible
        variants = matches.get(module)
        if variants is None and len(matches) == 1:
            variants = next(iter(matches.values()))
        if not variants or len(variants) < 2:
            return None
        value = select({row for rows in variants.values() for row in rows})
        return value if value and value.startswith(kind + ":") else None
    if key.startswith("@"):
        name = key[1:]
        rows = constants.get(name) or constants.get(".".join(name.split(".")[-2:]), ())
        wanted = [(p, n, v) for p, n, v in rows if v.startswith(kind + ":")]
        module, repo = catalog.module(path), path.partition("/")[0] + "/"
        for scope in (module, repo, ""):
            values = [row for row in wanted if row[0].startswith(scope)]
            if values:
                return select(values)
        return None
    if exact := configured.get(config(path, key)):
        # Test resources never configure main code, but a test may use its own values.
        if "/src/test/" not in "/" + path:
            exact = {row for row in exact if "/src/test/" not in "/" + row[0]}
        if exact:
            value = select(exact)
            return value if value and value.startswith(kind + ":") else None
    if "/src/test/" not in "/" + path:
        # A library module reads a value that the application module assembles. Use it only
        # when one main-resource value for the key exists in the caller's own repository.
        repo = path.partition("/")[0] + "/"
        suffix = "/" + key
        found = {
            row
            for node, rows in configured.items()
            if node.startswith("config:" + repo) and node.endswith(suffix)
            for row in rows
            if row[0].startswith(repo) and "/src/main/resources/" in row[0]
        }
        if found:
            value = select(found)
            return value if value and value.startswith(kind + ":") else None
    rows = [row for row in environment.get(relaxed(key), ()) if row[3].startswith(kind + ":")]
    module, service = catalog.module(path), catalog.service(path)
    for choose in (
        lambda row: row[2] == service,
        lambda row: row[0].startswith(module),
    ):
        values = [(p, n, normalize(v)) for p, n, owner, v in rows if choose((p, n, owner, v))]
        if values:
            return select(values)
    return None


def discard(db, path, src, rel, target, line):
    db.execute(
        "DELETE FROM edges WHERE path=? AND src=? AND rel=? AND line=? AND dst=?",
        (path, src, rel, line, target),
    )
    if not db.execute(
        "SELECT 1 FROM edges WHERE path=? AND (src=? OR dst=?) LIMIT 1", (path, target, target)
    ).fetchone():
        db.execute("DELETE FROM words WHERE path=? AND node=?", (path, target))
        db.execute("DELETE FROM concepts WHERE path=? AND node=?", (path, target))


def replace_target(db, path, src, rel, line, old, new):
    """Move one edge, keeping search terms in step with the graph."""
    from contextvoyage.engine import store_edge

    if old != new:
        discard(db, path, src, rel, old, line)
        store_edge(db, path, src, rel, new, line)


def stream_targets(db, catalog):
    """Resolve only StreamBridge sends. Preserve the raw binding for later refreshes."""
    names = defaultdict(set)
    for path, src, dst in db.execute("SELECT path,src,dst FROM edges WHERE rel='stream_binding'"):
        names[catalog.module(path), src.rpartition("#")[2]].add(dst)
    for path, name, scope, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_stream'"
    ):
        targets = names.get((catalog.module(path), name.removeprefix("topic:")), ())
        yield path, scope, line, only(targets) or name


def bridged_topics(db):
    """Yield `(path, scope, relation, line, topic)` for a library module's bare `${key}` topic.

    The library reads a key that its application module defines, so the module-scoped
    `config:` node has no value. Use the key's value elsewhere in the same repository only
    when every main-resource definition agrees. The `config:` edge stays for its citations.
    """
    values = defaultdict(set)
    for path, src, dst in db.execute(
        "SELECT path,src,dst FROM edges WHERE rel='resolves_to' AND src GLOB 'config:*' "
        "AND path GLOB '*/src/main/resources/*'"
    ):
        values[path.partition("/")[0], src.rpartition("/")[2]].add(dst)
    resolved = {src for (src,) in db.execute("SELECT DISTINCT src FROM edges WHERE rel='resolves_to'")}
    for path, scope, relation, dst, line in db.execute(
        "SELECT path,src,rel,dst,line FROM edges WHERE rel IN ('publishes','consumes') AND dst GLOB 'config:*'"
    ).fetchall():
        if dst in resolved or "/src/test/" in "/" + path:
            continue
        found = values.get((path.partition("/")[0], dst.rpartition("/")[2]), ())
        if len(found) == 1 and (target := next(iter(found))).startswith("topic:"):
            yield path, scope, relation, line, target


def resolve_topics(db):
    """Resolve cross-file topic constants, then separate declared broker clusters."""
    rows = db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_topic' ORDER BY path,line"
    ).fetchall()
    scoped = db.execute("SELECT 1 FROM edges WHERE dst GLOB 'topic:*/*' LIMIT 1").fetchone()
    catalog = Catalog(db)
    clusters = any("kafka_cluster" in row for row in (*catalog.declared, *catalog.defaults.values()))

    def qualify(path, raw):
        cluster = catalog.setting(path, "kafka_cluster")
        return f"topic:{cluster}/{raw}" if cluster else "topic:" + raw

    # Remember derived targets so a refresh can replace them without reparsing.
    for path, symbol, scope, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='svc_derived'"
    ).fetchall():
        discard(db, path, scope, *json.loads(symbol), line)
    db.execute("DELETE FROM bindings WHERE role='svc_derived'")
    from contextvoyage.engine import store_edge

    expected = defaultdict(set)
    for path, scope, line, target in stream_targets(db, catalog):
        expected[path, scope, "publishes", line].add(qualify(path, target.removeprefix("topic:")))
    for path, scope, relation, line, target in bridged_topics(db):
        expected[path, scope, relation, line].add(
            qualify(path, target.removeprefix("topic:").rpartition("/")[2])
        )
    if rows:
        facts = settings(db)
        for path, symbol, scope, line in rows:
            relation, key, default = json.loads(symbol)
            sites = set()
            target = reference(catalog, facts, path, key, "topic", sites)
            if target is None and not sites and default and re.fullmatch(r"[\w.-]+", default):
                target = "topic:" + default
            missing = f"unresolved:{scope}:{line}"
            discard(db, path, scope, relation, missing, line)
            target = qualify(path, target.removeprefix("topic:").rpartition("/")[2]) if target else missing
            expected[path, scope, relation, line].add(target)
    for (path, scope, relation, line), targets in expected.items():
        for target in sorted(targets):
            store_edge(db, path, scope, relation, target, line)
            db.execute(
                "INSERT INTO bindings VALUES(?,?,?,?,?)",
                (path, json.dumps([relation, target]), "svc_derived", scope, line),
            )
    # A table name means nothing outside its database. Share one only by declaration.
    from contextvoyage import mybatis

    qualify_database(db, catalog)
    mybatis.resolve(db, catalog)
    if not (scoped or clusters):
        return
    for path, src, rel, dst, line in db.execute(
        "SELECT path,src,rel,dst,line FROM edges WHERE dst GLOB 'topic:*' "
        "AND rel IN ('publishes','consumes','resolves_to')"
    ).fetchall():
        if path.endswith(".cs") and dst.startswith("topic:dotnet:"):
            continue
        raw = dst.removeprefix("topic:").rpartition("/")[2]
        replace_target(db, path, src, rel, line, dst, qualify(path, raw))


def qualify_database(db, catalog):
    """Re-scope both endpoints of foreign keys, including after registry-only edits."""
    from contextvoyage.graph import terms
    from contextvoyage.sql_columns import resolve_candidates
    from contextvoyage.relations import SCHEMA_LINKS

    @lru_cache(maxsize=4096)
    def scope(path):
        database = catalog.setting(path, "database") or "~" + catalog.root(path)
        return database.rstrip("/")

    def qualify(node, database):
        kind, _, name = node.partition(":")
        return f"{kind}:{database}/{name.rpartition('/')[2]}"

    changes = []
    replacements = {}
    for rowid, path, src, rel, dst in db.execute(
        "SELECT rowid,path,src,rel,dst FROM edges WHERE dst GLOB 'column:*' OR "
        "(dst GLOB 'table:*' AND rel IN ('defines_table','reads_table','writes_table','maps_table'))"
    ):
        if dst.startswith("column:") and (rel not in COLUMN_RELATIONS or rel in SCHEMA_LINKS):
            continue
        new_src = qualify(src, scope(path)) if rel == "references_column" else src
        new_dst = qualify(dst, scope(path))
        if src != new_src:
            replacements[path, src] = new_src
        if dst != new_dst:
            replacements[path, dst] = new_dst
        if (src, dst) != (new_src, new_dst):
            changes.append((new_src, new_dst, rowid))
    # The same database identity applies to every static use in a file. Move
    # graph endpoints together, then replace ordinary word keys once per node.
    # Use complete primary keys so a large migration does not rescan each file.
    db.executemany("UPDATE edges SET src=?,dst=? WHERE rowid=?", changes)
    db.executemany(
        "DELETE FROM words WHERE path=? AND term=? AND node=?",
        ((path, term, old) for path, old in replacements for term in terms(old)),
    )
    db.executemany(
        "INSERT OR IGNORE INTO words VALUES(?,?,?)",
        ((path, term, new) for (path, _), new in replacements.items() for term in terms(new)),
    )
    resolve_candidates(db, scope)
