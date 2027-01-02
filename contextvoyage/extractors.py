"""Offline extractors emit (source, relation, target, line) facts."""

import ast
import json
import re
import symtable
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from contextvoyage import deployment, event_contracts, flow
from contextvoyage import orm, schemas, services, values
from contextvoyage.contracts import openapi
from contextvoyage.java_context import maven
from contextvoyage.packages import MANIFESTS, dependencies
from contextvoyage.json_util import unique
from contextvoyage.py_links import bindings, local_versions, resolved_loops
from contextvoyage.regions import python_regions
from contextvoyage.relations import OBSERVATIONS

VERBS = {"post", "put", "delete", "get", "patch"}


def endpoint(value):
    try:
        url = urlsplit(value)
        if url.scheme in ("http", "https") and url.hostname and url.username is None and url.password is None:
            return "url:" + url._replace(query="", fragment="").geturl()
    except ValueError:
        pass


def literal(call, key):
    arg = next((k.value for k in call.keywords if k.arg == key), None)
    if arg is None and call.args:
        arg = call.args[0]
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return arg.value


class Extract(ast.NodeVisitor):
    def __init__(self, path):
        self.scope = "python:" + path
        self.edges = []

    def visit_FunctionDef(self, node):
        previous = self.scope
        self.scope += "." + node.name
        self.generic_visit(node)
        self.scope = previous

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def topic(self, node, relation, value):
        if value is None:
            arg = next(
                (k.value for k in node.keywords if k.arg == "topic"), node.args[0] if node.args else None
            )
            # A lone publish argument is the message.
            if (
                relation == "publishes"
                and getattr(node.func, "attr", None) == "publish"
                and len(node.args) < 2
            ):
                arg = next((k.value for k in node.keywords if k.arg == "topic"), None)
            value = self.values.evaluate(arg)
        return topic_target(self.path, self.scope, relation, value, node.lineno, self.ports)

    def url(self, node, owner, verb, arg):
        value = self.values.evaluate(arg)
        base = self.bases.get(owner)
        if base is not None and value and value.startswith("/"):
            value = (self.values.evaluate(base) or values.UNKNOWN).rstrip("/") + value
        return http_target(self.path, self.scope, verb.upper(), value, node.lineno, self.ports)

    def kafka_consumer(self, node):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            return (
                func.value.id in self.kafka_modules
                and not self.values.bound(func.value)
                and func.attr in ("KafkaConsumer", "AIOKafkaConsumer")
            )
        return isinstance(func, ast.Name) and func.id in self.consumers and not self.values.bound(func)

    def faststream_receiver(self, receiver):
        if not isinstance(receiver, ast.Name):
            return False
        writes = self.values.bound(receiver)
        if len(writes) != 1:
            return False
        value = writes[0]
        if value is None:
            return receiver.id in self.injected_brokers
        return isinstance(value, ast.Call) and self.faststream.get(ast.unparse(value.func)) in (
            "KafkaRouter",
            "KafkaBroker",
        )

    def message_receiver(self, receiver, depth=0):
        """Prefer a known constructor over a suggestive variable name."""
        if depth > 5:
            return False
        if self.faststream_receiver(receiver):
            return True
        if isinstance(receiver, ast.Call):
            return self.kafka_consumer(receiver) or ast.unparse(receiver.func).split(".")[-1] in {
                "KafkaBroker",
                "RabbitBroker",
                "RedisBroker",
                "NatsBroker",
                "Broker",
                "Consumer",
            }
        if isinstance(receiver, ast.Name):
            writes = self.values.bound(receiver)
            if any(writes):
                return len(writes) == 1 and self.message_receiver(writes[0], depth + 1)
        if isinstance(receiver, (ast.Name, ast.Attribute)):
            name = ast.unparse(receiver).split(".")[-1]
            return bool(re.search(r"(?:^|_)(?:bus|broker|consumer|pubsub|subscriber|queue)$", name, re.I))
        return False

    def payload(self, node, method, faststream=False):
        # Record only bounded identifier keys, never message values. The binding
        # is local and matched with the resolved event by source and line.
        index = (
            0 if method == "publish" and (faststream or any(k.arg == "topic" for k in node.keywords)) else 1
        )
        arg = next(
            (k.value for k in node.keywords if k.arg in ("message", "value")),
            node.args[index] if len(node.args) > index else None,
        )
        if not isinstance(arg, ast.Dict) or len(arg.keys) > 64:
            return
        event_contracts.shape(self.ports, self.scope, node.lineno, event_contracts.structure(arg))

    def subscription_topics(self, args, subscription_line=None):
        # A decorator identifies the handler by its starting line, even for
        # multiline subscriptions. KafkaConsumer arguments use their own lines.
        for i, arg in enumerate(args):
            line = subscription_line or arg.lineno
            count = len(self.ports or ())
            target = topic_target(
                self.path, self.scope, "consumes", self.values.evaluate(arg), line, self.ports
            )
            if not target:
                # A service binding can replace the line's unresolved edge.
                # A dynamic sibling on that line needs an independent marker.
                suffix = f":arg{i}" if len(args) > 1 and len(self.ports or ()) == count else ""
                target = f"unresolved:{self.scope}:{line}{suffix}"
            self.edges.append((self.scope, "consumes", target, line))

    def faststream_topics(self, node, args):
        # An empty or pattern-based subscription has no static topic.
        keyword = next((k.value for k in node.keywords if k.arg == "topic"), None)
        self.subscription_topics(args or [keyword], node.lineno)

    def integration(self, node):
        if self.kafka_consumer(node):
            self.subscription_topics(node.args)
            return
        if (
            isinstance(node.func, ast.Name)
            and self.faststream.get(node.func.id) == "KafkaRoute"
            and not self.values.bound(node.func)
        ):
            self.faststream_topics(node, node.args[1:])
            for kw in node.keywords:
                if kw.arg == "publishers" and isinstance(kw.value, (ast.Tuple, ast.List)):
                    for pub in kw.value.elts:
                        if (
                            isinstance(pub, ast.Call)
                            and isinstance(pub.func, ast.Name)
                            and self.faststream.get(pub.func.id) == "KafkaPublisher"
                            and not self.values.bound(pub.func)
                        ):
                            target = self.topic(pub, "publishes", literal(pub, "topic"))
                            self.edges.append(
                                (
                                    self.scope,
                                    "publishes",
                                    target or f"unresolved:{self.scope}:{pub.lineno}",
                                    pub.lineno,
                                )
                            )
            return
        if not isinstance(node.func, ast.Attribute):
            return
        method = node.func.attr
        owner = ast.unparse(node.func.value)
        target = relation = None
        faststream = method in ("publish", "publisher", "subscriber") and self.faststream_receiver(
            node.func.value
        )
        if method == "subscriber" and faststream:
            self.faststream_topics(node, node.args)
            return
        if method == "publisher" and faststream:
            # FastStream decorators publish the handler's return value.
            if node not in self.publisher_decorators:
                return
            relation = "publishes"
            target = self.topic(node, relation, literal(node, "topic"))
        elif method == "publish" and faststream:
            arg = next(
                (k.value for k in node.keywords if k.arg == "topic"),
                node.args[1] if len(node.args) > 1 else None,
            )
            relation = "publishes"
            target = topic_target(
                self.path, self.scope, relation, self.values.evaluate(arg), node.lineno, self.ports
            )
        elif method in {"publish", "subscriber", "subscribe"}:
            if method != "publish" and not self.message_receiver(node.func.value):
                return
            value = literal(node, "topic")
            # publish(message, topic=...) or publish(topic, message)
            if (
                method == "publish"
                and len(node.args) < 2
                and not any(k.arg == "topic" for k in node.keywords)
            ):
                value = None
            relation = "publishes" if method == "publish" else "consumes"
            target = self.topic(node, relation, value)
        elif method in ("send", "send_and_wait") and owner in self.producers:
            relation = "publishes"
            target = self.topic(node, relation, literal(node, "topic"))
        elif method == "request" and owner in self.clients:
            verb = (literal(node, "method") or "").lower()
            arg = next(
                (k.value for k in node.keywords if k.arg == "url"),
                node.args[1] if len(node.args) > 1 else None,
            )
            relation = "calls_" + (verb if verb in VERBS else "http")
            target = self.url(node, owner, verb, arg)
        elif method in VERBS and owner in self.clients:
            relation = "calls_" + method
            arg = next(
                (k.value for k in node.keywords if k.arg == "url"), node.args[0] if node.args else None
            )
            target = self.url(node, owner, method, arg)
        elif method in VERBS | {"route", "api_route"} and owner in self.routers:
            route = literal(node, "path")
            prefix = self.routers[owner]
            verbs = [method]
            if method in ("route", "api_route"):
                methods = next((k.value for k in node.keywords if k.arg == "methods"), None)
                verbs = (
                    ["get"]
                    if methods is None
                    else [
                        v.value.lower()
                        for v in getattr(methods, "elts", [])
                        if isinstance(v, ast.Constant)
                        and isinstance(v.value, str)
                        and v.value.lower() in VERBS
                    ]
                )
            if route and route.startswith("/") and prefix is not None and verbs:
                for verb in verbs[1:]:
                    self.edges.append(
                        (self.scope, "handles", "route:" + verb.upper() + " " + prefix + route, node.lineno)
                    )
                target = "route:" + verbs[0].upper() + " " + prefix + route
            relation = "handles"
        if relation in ("publishes", "consumes") or (relation and relation.startswith("calls_")):
            position = 1 if faststream and method == "publish" else 0
            arg = next(
                (k.value for k in node.keywords if k.arg in ("topic", "url")),
                node.args[position] if len(node.args) > position else None,
            )
            if isinstance(arg, ast.Call) and ast.unparse(arg.func) == "os.getenv":
                key = literal(arg, "key")
                if key:
                    target = config(self.path, key)
        if relation == "publishes" and self.ports is not None:
            self.payload(node, method, faststream)
        if relation:
            return relation, target or f"unresolved:{self.scope}:{node.lineno}"


def config(path, name):
    parent = str(Path(path).parent)
    if "/src/main/java/" in "/" + path:
        parent = ("/" + path).split("/src/main/java/")[0].lstrip("/") or "."
    elif parent.endswith("src/main/resources"):
        parent = parent[: -len("src/main/resources")].rstrip("/") or "."
    return f"config:{parent}/{name}"


def setting(name):
    """Classify a configuration key by its last word."""
    word = re.sub(r"([a-z0-9])([A-Z])", r"\1.\2", name)
    parts = re.split(r"[._-]", word)
    if len(parts) < 2:
        return None
    if parts[-1].lower() == "name" and parts[-2].lower() == "topic":
        # `spring.kafka.mail.topic.name` names a topic the same way `mail.topic` does.
        return "topic"
    return {"topic": "topic", "url": "url", "uri": "url", "endpoint": "url"}.get(parts[-1].lower())


def configured(value):
    """Use a visible non-local default. Runtime overrides remain unknown."""
    text, default = values.settle(value)
    if default and values.REFERENCE.fullmatch(text) and values.remote(default):
        return default
    return text


def destination(path, kind, value):
    if not value:
        return None
    placeholder = re.fullmatch(r"\$\{([\w.-]+)\}", value)
    if placeholder:
        return config(path, placeholder[1])
    if kind == "topic":
        if values.UNKNOWN in value or "${" in value:
            # Environment placeholders vary per deployment. Join on the literal part, as stream bindings do.
            from contextvoyage.spring_links import stream_topic

            name = stream_topic(value.replace(values.UNKNOWN, "${}"))
            return "topic:" + name if name else None
        return "topic:" + value if re.fullmatch(r"[\w.-]+", value) else None
    return endpoint(value)


class PythonGraph(Extract):
    """Syntactic dependencies. Use reaching definitions for supported local reassignments."""

    def __init__(self, path, tree, versions, unreachable, loops, nested_locals, ports=None):
        self.values = PythonValues(tree)
        self.ports = ports
        self.bases = {}
        self.nested_locals = nested_locals
        self.loops = loops
        self.unreachable = unreachable
        self.versions = versions
        super().__init__(path)
        self.path = path
        self.clients = {
            "client",
            "self.client",
            "requests",
            "httpx",
            "requests.Session()",
            "httpx.Client()",
            "httpx.AsyncClient()",
        }
        self.producers = set()
        self.consumers = {"KafkaConsumer", "AIOKafkaConsumer"}
        self.kafka_modules = {"kafka", "aiokafka"}
        self.faststream = {}
        self.publisher_decorators = set()
        self.injected_brokers = set()
        for stmt in tree.body:
            if isinstance(stmt, (ast.ImportFrom, ast.Import)):
                for alias in stmt.names:
                    name = alias.asname or alias.name.split(".")[0]
                    self.faststream.pop(name, None)
                    if (
                        isinstance(stmt, ast.ImportFrom)
                        and not stmt.level
                        and stmt.module in ("faststream.kafka", "faststream.kafka.annotations", "faststream")
                    ):
                        self.faststream[name] = alias.name
                    self.consumers.discard(name)
                    self.kafka_modules.discard(name)
                    if isinstance(stmt, ast.Import):
                        if alias.name in ("kafka", "aiokafka"):
                            self.kafka_modules.add(name)
                    elif (
                        not stmt.level
                        and (stmt.module or "").split(".")[0] in ("kafka", "aiokafka")
                        and alias.name in ("KafkaConsumer", "AIOKafkaConsumer")
                    ):
                        self.consumers.add(name)
            elif isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                self.faststream.pop(stmt.name, None)
                self.consumers.discard(stmt.name)
                self.kafka_modules.discard(stmt.name)
        self.routers = {"app": "", "router": ""}
        for stmt in ast.walk(tree):
            if (
                isinstance(stmt, ast.withitem)
                and stmt.optional_vars
                and isinstance(stmt.context_expr, ast.Call)
            ):
                name, call = ast.unparse(stmt.optional_vars), stmt.context_expr
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)) and isinstance(stmt.value, ast.Call):
                name = ast.unparse(stmt.targets[0] if isinstance(stmt, ast.Assign) else stmt.target)
                call = stmt.value
            else:
                continue
            ctor = ast.unparse(call.func)
            if ctor in ("requests.Session", "requests.session", "httpx.Client", "httpx.AsyncClient"):
                self.clients.add(name)
                self.bases[name] = next((kw.value for kw in call.keywords if kw.arg == "base_url"), None)
            if ctor.split(".")[-1] in ("KafkaProducer", "AIOKafkaProducer"):
                self.producers.add(name)
            if ctor.split(".")[-1] in ("APIRouter", "Blueprint", "FastAPI", "Flask"):
                prefix = next((kw.value for kw in call.keywords if kw.arg in ("prefix", "url_prefix")), None)
                self.routers[name] = (
                    ""
                    if prefix is None
                    else prefix.value.rstrip("/")
                    if isinstance(prefix, ast.Constant) and isinstance(prefix.value, str)
                    else None
                )
        self.module = self.scope
        self.functions = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.assigned = set()
        self.guards = []
        self.in_function = False

    def visit(self, node):
        if node not in self.unreachable:
            return super().visit(node)

    def visit_FunctionDef(self, node):
        previous = self.in_function, self.guards, self.assigned
        self.assigned = {
            n.id
            for n in ast.walk(node)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n not in self.nested_locals
        }
        self.in_function, self.guards = True, []
        injected = self.injected_brokers
        self.injected_brokers = set()
        for arg in node.args.args:
            if (
                self.faststream
                and arg.annotation
                and self.faststream.get(ast.unparse(arg.annotation)) == "KafkaBroker"
            ):
                self.injected_brokers.add(arg.arg)
        for arg, default in zip(reversed(node.args.args), reversed(node.args.defaults)):
            if (
                arg.arg == "broker"
                and isinstance(default, ast.Call)
                and self.faststream.get(ast.unparse(default.func)) == "Context"
            ):
                self.injected_brokers.add(arg.arg)
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if decorator.func.attr == "publisher":
                self.publisher_decorators.add(decorator)
            if (
                self.ports is not None
                and decorator.func.attr == "subscriber"
                and self.message_receiver(decorator.func.value)
            ):
                event_contracts.python_reads(
                    self.ports, self.scope + "." + node.name, decorator.lineno, node, self.unreachable
                )
        super().visit_FunctionDef(node)
        self.injected_brokers = injected
        self.in_function, self.guards, self.assigned = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def variable(self, name):
        return f"value:{self.scope}:{name}"

    def flow(self, expr, target, line, *, call_input=False):
        if not self.in_function:
            return
        if not call_input:  # visit_Call emits guards once, including zero-argument calls.
            for guard in self.guards:
                self.edges.append((guard, "controls", target, line))
        if expr is None:
            return
        names = set()
        for node in ast.walk(expr):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value not in self.nested_locals:
                    names.add(ast.unparse(node))
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node not in self.nested_locals:
                    names.update(self.versions.get(node, (node.id,)))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func not in self.nested_locals
                and node.func.id in self.functions
            ):
                relation = "call_returns_to" if call_input else "returns_to"
                self.edges.append((self.module + "." + node.func.id, relation, target, line))
        relation = "call_flows_to" if call_input else "flows_to"
        for name in sorted(names - self.functions):
            self.edges.append((self.variable(name), relation, target, line))

    def visit_Assign(self, node):
        for target in node.targets:
            if isinstance(target, (ast.Name, ast.Attribute)):
                name = self.versions.get(target, (ast.unparse(target),))[0]
                self.flow(node.value, self.variable(name), node.lineno)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node.value:
            name = self.versions.get(node.target, (ast.unparse(node.target),))[0]
            self.flow(node.value, self.variable(name), node.lineno)
        self.generic_visit(node)

    def visit_Return(self, node):
        self.flow(node.value, self.scope, node.lineno)
        self.generic_visit(node)

    def visit_Raise(self, node):
        self.flow(node, f"raise:{self.scope}:{node.lineno}", node.lineno)
        self.generic_visit(node)

    def visit_If(self, node):
        self.visit_branches(node, node.test)

    visit_While = visit_If

    def visit_For(self, node):
        targets = self.loops[node]
        if targets is None:
            return self.generic_visit(node)
        self.visit_branches(node, node.iter, targets.items())

    visit_AsyncFor = visit_For

    def visit_branches(self, node, expr, targets=()):
        self.visit(expr)
        for outcome, body in (("true", node.body), ("false", node.orelse)):
            if not body:
                continue
            guard = f"condition:{self.scope}:{node.lineno}:{outcome}"
            self.flow(expr, guard, node.lineno)
            self.guards.append(guard)
            if outcome == "true":
                for target, inputs in targets:
                    name = self.versions.get(target, (target.id,))[0]
                    # Group the original reads so even an empty capture gets one guard.
                    self.flow(ast.Tuple(elts=inputs, ctx=ast.Load()), self.variable(name), node.lineno)
            for stmt in body:
                self.visit(stmt)
            self.guards.pop()

    def visit_Call(self, node):
        self.generic_visit(node)
        if (
            isinstance(node.func, ast.Name)
            and node.func not in self.nested_locals
            and node.func.id in self.functions
        ):
            result = "calls", self.module + "." + node.func.id
        else:
            result = self.integration(node)
        if not result:
            return
        rel, target = result
        self.edges.append((self.scope, rel, target, node.lineno))
        if rel.startswith("calls_") and target.startswith("url:"):
            for kw in node.keywords:
                if kw.arg != "timeout":
                    continue
                value = kw.value
                if (
                    isinstance(value, ast.Call)
                    and ast.unparse(value.func) in ("int", "float")
                    and len(value.args) == 1
                ):
                    value = value.args[0]
                if isinstance(value, ast.Call) and ast.unparse(value.func) == "os.getenv":
                    key = literal(value, "key")
                    if key and re.fullmatch(r"[\w.-]+", key):
                        self.edges.append((config(self.path, key), "timeout_for", target, node.lineno))
        if rel in ("consumes", "handles"):
            return
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            if (
                rel == "calls"
                or isinstance(arg, ast.Attribute)
                or (isinstance(arg, ast.Name) and arg.id in self.assigned)
            ):
                self.flow(arg, target, node.lineno, call_input=rel == "calls")
        control = "call_controls" if rel == "calls" else "controls"
        for guard in self.guards:
            self.edges.append((guard, control, target, node.lineno))


class PythonValues(ast.NodeVisitor):
    """Evaluate literal, f-string and environment expressions with one visible write."""

    def __init__(self, tree):
        self.writes = {}
        self.scopes = {}
        self.scope = None
        self.visit(tree)

    def write(self, name, value):
        self.writes.setdefault((self.scope, name), []).append(value)

    def visit(self, node):
        self.scopes[node] = self.scope
        super().visit(node)

    def visit_FunctionDef(self, node):
        previous, self.scope = self.scope, (node, self.scope)
        for arg in ast.walk(node.args):
            if isinstance(arg, ast.arg):
                self.write(arg.arg, None)
        self.generic_visit(node)
        self.scope = previous

    visit_AsyncFunctionDef = visit_Lambda = visit_FunctionDef

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.write(node.id, None)

    def visit_Assign(self, node):
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            self.write(node.targets[0].id, node.value)
            self.visit(node.value)
        else:
            self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.value:
            self.write(node.target.id, node.value)
            self.visit(node.value)
        else:
            self.generic_visit(node)

    def bound(self, node):
        scope = self.scopes.get(node)
        while True:
            if (scope, node.id) in self.writes:
                return self.writes[scope, node.id]
            if scope is None:
                return ()
            scope = scope[1]

    def evaluate(self, node, scope=None, depth=0):
        if node is None or depth > 8:
            return None
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        scope = self.scopes.get(node, scope)

        def inner(child):
            return self.evaluate(child, scope, depth + 1)

        if isinstance(node, ast.JoinedStr):
            return "".join(
                inner(part.value if isinstance(part, ast.FormattedValue) else part) or values.UNKNOWN
                for part in node.values
            )
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = inner(node.left), inner(node.right)
            return (left or values.UNKNOWN) + (right or values.UNKNOWN) if left or right else None
        if isinstance(node, ast.Name):
            while True:
                if (scope, node.id) in self.writes:
                    found = self.writes[scope, node.id]
                    return self.evaluate(found[0], scope, depth + 1) if len(found) == 1 else None
                if scope is None:
                    return values.Values.external(node.id)
                scope = scope[1]
        if isinstance(node, ast.Attribute):
            name = ast.unparse(node)
            return values.Values.external(name) if re.fullmatch(r"[\w.]+", name) else None
        key = default = None
        if isinstance(node, ast.Subscript) and ast.unparse(node.value) == "os.environ":
            key = node.slice
        elif isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name in ("os.getenv", "os.environ.get") and node.args:
                key, default = node.args[0], node.args[1] if len(node.args) > 1 else None
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "rstrip":
                return inner(node.func.value)
        if (
            isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and re.fullmatch(r"[\w.-]+", key.value)
        ):
            fallback = inner(default)
            return "${" + key.value + (":" + fallback if fallback and "{" not in fallback else "") + "}"
        return None

    def exported(self, path):
        stem = Path(path).stem
        for (scope, name), found in self.writes.items():
            if (
                scope is None
                and len(found) == 1
                and found[0] is not None
                and values.NAMED.search(stem + " " + name)
            ):
                value = self.evaluate(found[0])
                if value and values.UNKNOWN not in value:
                    yield stem + "." + name, value, found[0].lineno


def constants(path, rows, ports):
    """Retain only topic names and URLs. Drop other literal values."""
    for name, value, line in rows:
        value = configured(value)
        if target := endpoint(value):
            ports.append((name, "svc_const", target, line))
        elif re.search(r"topic|queue|channel|event", name, re.I) and re.fullmatch(r"[\w.-]{1,249}", value):
            ports.append((name, "svc_const", "topic:" + value, line))


def http_target(path, scope, verb, value, line, ports):
    """Return a visible target and record configured bases for a later join."""
    if value is None:
        return None
    value, default = values.settle(value)
    match = re.match(r"\$\{(" + values.KEY + r")\}", value)
    if not match:
        host = value.split("/")[2] if value.count("/") > 1 else value
        return None if values.UNKNOWN in host else endpoint(re.sub(r"[?#].*", "", value))
    if ports is not None:
        suffix = re.sub(r"[?#].*", "", value[match.end() :])
        if default is not None:
            safe = endpoint(default) if values.remote(default) else None
            default = safe[4:] if safe else None
        ports.append((json.dumps([verb, match[1], suffix, default]), "svc_url", scope, line))
    return None if match.end() < len(value) or match[1].startswith("@") else config(path, match[1])


def topic_target(path, scope, relation, value, line, ports):
    if value is None:
        return None
    value, default = values.settle(value)
    match = re.fullmatch(r"\$\{(" + values.KEY + r")\}", value)
    if match and ports is not None and (default or match[1].startswith("@")):
        ports.append((json.dumps([relation, match[1], default]), "svc_topic", scope, line))
        return None
    return destination(path, "topic", value) if values.UNKNOWN not in value else None


def python(path, source, regions=None, ports=None, flows=None):
    tree = ast.parse(source)
    if flows is not None:
        flows.extend(flow.graphs(tree))
    unreachable = set()
    literals = {}
    try:
        module = symtable.symtable(source, path, "exec")
    except SyntaxError:
        # Some parseable trees have invalid scope declarations.
        module = None
    nested_locals = set()
    versions = local_versions(tree, unreachable, literals, module, nested_locals)
    loops = resolved_loops(tree, literals)
    if ports is not None:
        ports.extend(
            bindings(path, tree, versions, unreachable, loops, module=module, nested_locals=nested_locals)
        )
    if ports is not None and module is not None and "fastapi" in source:
        from contextvoyage.injection import fastapi

        fastapi(path, tree, ports, module)
    if regions is not None:
        regions.extend(python_regions(tree))
    visitor = PythonGraph(path, tree, versions, unreachable, loops, nested_locals, ports)
    visitor.visit(tree)
    if "__tablename__" in source or "db_table" in source:
        visitor.edges.extend(orm.python_models(path, tree))
    if ports is not None:
        constants(path, visitor.values.exported(path), ports)
    return list(dict.fromkeys(visitor.edges))


def markdown(path, source):
    return [
        ("doc:" + path, "mentions", url, n)
        for n, line in enumerate(source.split("\n"), 1)
        for match in re.findall(r"https?://[^\s)<>]+", line)
        if (url := endpoint(match.rstrip(".,;")))
    ]


def expand(value, entries):
    """Substitute ${key} references declared in the same file. Other references stay as they are."""

    # Bound work even when two keys repeatedly expand each other.
    for _ in range(32):
        if len(value) > 4096:
            return ""
        for match in re.finditer(r"\$\{([\w.-]+)(?::([^{}]*))?\}", value):
            if match[1] in entries or (
                match[2] is not None
                and values.remote(match[2])
                and match[2].startswith(("http://", "https://"))
            ):
                value = value[: match.start()] + entries.get(match[1], match[2]) + value[match.end() :]
                break
        else:
            return value
    return ""


def properties(path, source, profile=None):
    from contextvoyage.batch import setting as batch_setting

    lines = source.split("\n")
    entries = {}
    for line in lines:
        if match := re.fullmatch(r"\s*([\w.-]+)\s*=\s*(\S+)\s*", line):
            entries[match[1]] = match[2]
    for n, line in enumerate(lines, 1):
        if prop := re.fullmatch(r"\s*([\w.-]+)\s*[:=]\s*(.*?)\s*", line):
            yield from batch_setting(path, prop[1], prop[2], n)
        context = re.fullmatch(r"\s*server\.servlet\.context-path\s*[:=]\s*(.*?)\s*", line)
        if context:
            from contextvoyage.spring_links import context_value

            yield (
                config(path, "server.servlet.context-path"),
                "context_path",
                context_value(path, expand(context[1], entries), n),
                n,
            )
        app = re.fullmatch(r"\s*spring\.application\.name\s*=\s*([a-z][a-z0-9-]*)\s*", line)
        if app:
            yield "spring:" + path, "application_name", "service:" + app[1], n
        elif profile and re.match(r"\s*spring\.application\.name\s*=", line):
            yield "spring:" + path, "unresolved_application", f"unresolved:{path}:{n}", n
        timeout = re.fullmatch(
            r"\s*([\w.-]+[._]timeout(?:[._](?:ms|seconds))?)\s*=\s*(\d{1,9}(?:\.\d{1,6})?(?:ms|s)?)\s*",
            line,
            re.IGNORECASE,
        )
        if timeout:
            yield config(path, timeout[1]), "timeout_value", "duration:" + timeout[2], n
        match = re.fullmatch(r"\s*([\w.-]+)\s*=\s*(\S+)\s*", line)
        if not match:
            continue
        key = match[1]
        client = values.CLIENT_KEY.fullmatch(key)
        kind = setting(key) or ("url" if client else None)
        value = match[2]
        if kind == "url" or (not kind and path.endswith("-application.properties")):
            value = expand(value, entries)
            if value.startswith(("http://", "https://")):
                kind = "url"
        if kind:
            target = destination(path, kind, configured(value))
            if target or profile or client:
                yield config(path, key), "resolves_to", target or f"unresolved:{path}:{n}", n


HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE", "CONNECT")
KAFKA_TOPIC = re.compile(r"(?!\.{1,2}$)[A-Za-z0-9._-]{1,249}")
KAFKA_CLUSTER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def valid_topic(target):
    cluster, sep, name = target.removeprefix("topic:").partition("/")
    return target.startswith("topic:") and (
        (KAFKA_CLUSTER.fullmatch(cluster) and KAFKA_TOPIC.fullmatch(name))
        if sep
        else KAFKA_TOPIC.fullmatch(cluster)
    )


def valid_table(target):
    """Accept only qualified database identities and canonical, simple table names."""
    database, sep, name = target.removeprefix("table:").partition("/")
    return (
        target.startswith("table:")
        and sep
        and services.NAME.fullmatch(database)
        and name == name.lower()
        and re.fullmatch(r"[\w$]+(?:\.[\w$]+)*", name)
    )


def manifest(path, source):
    """Explicit, one-record-per-line facts. Never accept arbitrary SQL or code."""
    for n, line in enumerate(source.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line, object_pairs_hook=unique)
        except json.JSONDecodeError as exc:
            raise json.JSONDecodeError(
                exc.msg, source, sum(len(part) + 1 for part in source.split("\n")[: n - 1]) + exc.pos
            ) from exc
        if not isinstance(row, dict):
            raise json.JSONDecodeError("Expected an object", line, 0)
        src, rel, dst = (row.get(k) for k in ("source", "relation", "target"))
        if rel not in (
            "implements",
            "alias",
            "observed_call",
            "observed_run",
            "declared_export",
            "declared_import",
            "declared_call",
            "observed_publish",
            "observed_consume",
            "declared_publish",
            "declared_consume",
            "observed_read",
            "observed_write",
            "declared_read",
            "declared_write",
            "requires",
            "constraint",
            "maps_to",
            "owned_by",
            "blocks",
            "supports",
        ):
            raise ValueError("Unknown manifest relation")
        if (
            rel in ("declared_call", "observed_call")
            and "method" in row
            and (row["method"] not in HTTP_METHODS or len(line) > 400)
        ):
            raise ValueError("Expected an HTTP method and a bounded manifest line")
        if rel in OBSERVATIONS:
            if len(line) > 400:
                raise ValueError("Observation exceeds excerpt limit")
            stamp = row.get("observed_at")
            if (
                not isinstance(stamp, str)
                or not isinstance(row.get("environment"), str)
                or not row["environment"]
            ):
                raise ValueError("Observation needs timestamp and environment")
            if not datetime.fromisoformat(stamp.replace("Z", "+00:00")).tzinfo:
                raise ValueError("Observation needs a timezone")
        for node in (src, dst):
            if not isinstance(node, str) or not re.fullmatch(r"[a-z]+:.{1,480}", node):
                raise ValueError("Expected a typed identifier")
            if node.startswith("url:") and endpoint(node[4:]) != node:
                raise ValueError("Use canonical URLs")
        if rel in ("declared_import", "declared_export", "observed_run"):
            from contextvoyage import batch

            allowed = {"source", "relation", "target"}
            if len(line) > 400 or not re.fullmatch(r"service:[\w.-]+", src):
                raise ValueError("Expected a bounded batch manifest and service")
            if rel == "observed_run":
                allowed.update(("environment", "observed_at", "status", "duration_ms"))
                if (
                    not re.fullmatch(r"run:" + re.escape(src[8:]) + r"/[\w.-]{1,128}", dst)
                    or row.get("status")
                    not in (
                        "COMPLETED",
                        "FAILED",
                        "STOPPED",
                        "STARTED",
                        "STARTING",
                        "STOPPING",
                        "ABANDONED",
                        "UNKNOWN",
                    )
                    or not services.NAME.fullmatch(row["environment"])
                    or type(row.get("duration_ms", 0)) is not int
                    or not 0 <= row.get("duration_ms", 0) < 2**53
                ):
                    raise ValueError("Invalid batch job observation")
            elif not dst.startswith("artifact:") or not batch.shared(dst[9:]):
                raise ValueError("Expected a fully qualified file exchange")
            if row.keys() - allowed:
                raise ValueError("Unexpected batch metadata")
        if rel.endswith(("_publish", "_consume")) and (
            not re.fullmatch(r"service:[\w./-]+", src) or not valid_topic(dst) or "method" in row
        ):
            raise ValueError("Messaging evidence requires a service and a topic without an HTTP method")
        if rel.endswith(("_read", "_write")) and (
            not re.fullmatch(r"service:[\w./-]+", src) or not valid_table(dst) or "method" in row
        ):
            raise ValueError(
                "Database evidence requires a service and table:database/name without an HTTP method"
            )
        if rel.endswith(("_read", "_write", "_publish", "_consume")):
            allowed = {"source", "relation", "target"}
            if rel in OBSERVATIONS:
                allowed.update(("observed_at", "environment"))
            if row.keys() - allowed:
                raise ValueError("Keep only the interface identity and observation metadata")
        if rel in ("blocks", "supports"):
            conditions = row.get("conditions", [])
            if (
                not src.startswith("url:")
                or not dst.startswith("capability:")
                or len(line) > 400
                or not isinstance(conditions, list)
                or len(conditions) > 16
                or not all(isinstance(c, str) and 0 < len(c) <= 100 for c in conditions)
                or set(row) - {"source", "relation", "target", "conditions", "expires", "reference"}
            ):
                raise ValueError("Invalid endpoint policy")
            if "expires" in row:
                if not isinstance(row["expires"], str) or not re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}", row["expires"]
                ):
                    raise ValueError("Invalid policy expiry")
                date.fromisoformat(row["expires"])
        if rel == "owned_by" and not dst.startswith("team:"):
            raise ValueError("Expected a team identifier")
        yield src, rel, dst, n


def compiled(path, source, regions=None, flows=None, ports=None, route_hints=None):
    from contextvoyage.languages import parse

    return parse(path, source, regions, flows, ports, route_hints)


def rust(path, source, regions, ports):
    from contextvoyage.rust_links import parse

    return parse(path, source, regions, ports)


def kotlin(path, source, ports=None, regions=None):
    from contextvoyage.languages import kotlin as parse

    return parse(path, source, ports, regions)


JAVASCRIPT = (
    "fetch",
    "axios",
    "producer.send",
    "kafkajs",
    "kafka.producer",
    "kafka.consumer",
    "consumer.subscribe",
    "Router",
    "fastify",
    "TOPIC",
    "Topic",
    "gql",
)


# Match module syntax or router calls. The word "expressions" in a library
# comment is not evidence of an Express application.
EXPRESS = re.compile(
    r"""\b(?:require|import|from)\s*(?:\(\s*)?['"]express['"]|\bexpress\s*\("""
    r"""|\b(?:app|router)\s*\.\s*(?:get|post|put|patch|delete|use|all|route)\s*\("""
)


def javascript(path, source, ports=None, regions=None):
    from contextvoyage.grpc_links import javascript as registrations

    yield from registrations(path, source)
    if any(name in source for name in JAVASCRIPT) or EXPRESS.search(source):
        yield from compiled(path, source, regions=regions, ports=ports)
    elif regions is not None:
        # Keep the dependency-free JavaScript registration path available.
        try:
            yield from compiled(path, source, regions=regions, ports=ports)
        except ImportError:
            return


def proto(path, source, ports=None):
    from contextvoyage.grpc_links import proto as declarations

    return declarations(path, source, ports)


def spring_application(path, source, profile=None):
    from contextvoyage.spring_links import application

    return application(path, source, profile)


def go_module(path, source):
    return dependencies(path, source)


def avro_document(source):
    """Associate field names with their JSON object, including repeated nested names."""
    objects = []

    def capture(pairs):
        obj = unique(pairs)
        objects.append(obj)
        return obj

    document = json.loads(source, object_pairs_hook=capture)
    # JSON object hooks fire in closing-brace order. Ignore braces and names
    # inside strings, including defaults, which must never enter the graph.
    closed = iter(objects)
    stack = []
    locations = {}
    line = 1
    for match in re.finditer(r'"(?:\\.|[^"\\])*"(?P<key>[ \t\r]*:)?|[{}\n]', source):
        token = match[0]
        if token == "\n":
            line += 1
        elif token == "{":
            stack.append(None)
        elif token == "}":
            obj = next(closed)
            locations[id(obj)] = stack.pop() or line
        elif match["key"] and json.loads(token[: -len(match["key"])]) == "name":
            stack[-1] = line
    return document, locations


def avro_type(spec, depth=0):
    """Summarize the type only. Never serialize nested defaults, docs or field values."""
    if depth >= 12:
        return None
    if isinstance(spec, str):
        return spec if re.fullmatch(r"[.\w]{1,256}", spec) else None
    if isinstance(spec, list) and 0 < len(spec) <= 32:
        parts = [avro_type(branch, depth + 1) for branch in spec]
        if all(parts):
            label = "|".join(parts)
            return label if len(label) <= 400 else None
    if isinstance(spec, dict):
        kind = spec.get("type")
        if kind in ("map", "array"):
            inner = avro_type(spec.get("values" if kind == "map" else "items"), depth + 1)
            return f"{kind}<{inner}>" if inner else None
        return avro_type(kind, depth + 1)
    return None


def avro_schema(path, source, ports=None):
    """Walk inline records, including nullable and collection members."""
    document, locations = avro_document(source)
    if not isinstance(document, dict) or document.get("type") != "record":
        return
    name = document.get("name")
    namespace = document.get("namespace", "")
    if not isinstance(name, str) or not isinstance(namespace, str):
        return
    full = name if "." in name or not namespace else namespace + "." + name
    if not re.fullmatch(r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*", full):
        return
    yield "file:" + path, "declares_avro", "avro:" + full, 1

    def visit(spec, prefix, depth):
        if depth >= 12:
            return
        if isinstance(spec, list):
            branches = [s for s in spec if s != "null"]
            if len(branches) == 1:
                yield from visit(branches[0], prefix, depth + 1)
            return
        if not isinstance(spec, dict):
            return
        kind = spec.get("type")
        if kind in ("array", "map"):
            key, marker = ("items", "[]") if kind == "array" else ("values", "{}")
            yield from visit(spec.get(key), prefix + marker, depth + 1)
        if kind != "record":
            return
        fields = spec.get("fields", [])
        if not isinstance(fields, list):
            raise ValueError("Expected an Avro field list")
        seen = set()
        for item in fields:
            if not isinstance(item, dict) or "type" not in item:
                continue
            label = item.get("name")
            if not isinstance(label, str) or not re.fullmatch(r"[a-zA-Z_]\w*", label) or label in seen:
                raise ValueError("Invalid or duplicate Avro field name")
            seen.add(label)
            child = prefix + "." + label
            line = locations[id(item)]
            identifier = f"field:{path}#{child}"
            yield "avro:" + full, "declares_field", identifier, line
            if ports is not None:
                ports.append(("present" if "default" in item else "absent", "avro_default", identifier, line))
            if typ := avro_type(item["type"]):
                yield identifier, "declares_type", "type:" + typ, line
            yield from visit(item["type"], child, depth + 1)

    yield from visit(document, full, 0)


def csharp(path, source, regions, ports):
    from contextvoyage.dotnet import parse

    return parse(path, source, regions, ports if ports is not None else [])


def typescript_config(path, source):
    # Alias configuration invalidates the compiler unit but contributes no syntax edges.
    return []


REGISTRY = {
    "tsconfig.json": typescript_config,
    ".cs": csharp,
    **dict.fromkeys(MANIFESTS, dependencies),
    ".avsc": avro_schema,
    "pom.xml": maven,
    "go.mod": go_module,
    "application.yml": spring_application,
    "application.yaml": spring_application,
    "bootstrap.yml": spring_application,
    "bootstrap.yaml": spring_application,
    ".js": javascript,
    ".mjs": javascript,
    ".cjs": javascript,
    ".jsx": javascript,
    ".tsx": compiled,
    ".graphql": schemas.graphql,
    ".graphqls": schemas.graphql,
    ".gql": schemas.graphql,
    ".sql": schemas.sql,
    ".prisma": orm.prisma,
    ".xml": schemas.mybatis,
    ".kt": kotlin,
    ".proto": proto,
    "openapi.yml": openapi,
    "openapi.yaml": openapi,
    "openapi.json": openapi,
    ".py": python,
    ".md": markdown,
    ".java": compiled,
    ".ts": compiled,
    ".go": compiled,
    ".rs": rust,
    ".contextvoyage.jsonl": manifest,
    ".incident.jsonl": lambda path, source: (),  # Indexed separately from static edges.
    "application.properties": properties,
    services.FILE: services.declarations,
    "CODEOWNERS": services.codeowners,
    **dict.fromkeys(services.CATALOG, services.backstage),
}


PROFILE_FILE = re.compile(r"application-([\w-]+)\.(yml|yaml|properties)")
SHARED_SPRING = re.compile(r"(?:^|/)src/main/resources/shared/([a-z][a-z0-9-]*)\.(?:ya?ml|properties)$")


def cloud_context(path, source, profile=None):
    from contextvoyage.spring_links import shared_context

    return shared_context(path, source, profile)


def handler(path):
    name = path.rpartition("/")[2]
    if path.endswith((".yml", ".yaml", ".properties")) and SHARED_SPRING.search(path):
        if name not in REGISTRY and not PROFILE_FILE.fullmatch(name):
            return cloud_context
    if path.endswith((".yml", ".yaml")) and deployment.manifest(path) and name not in REGISTRY:
        return deployment.read
    if path.endswith((".yml", ".yaml", ".properties")) and PROFILE_FILE.fullmatch(name):
        return properties if path.endswith(".properties") else spring_application
    if path.endswith("-application.properties"):
        return properties
    if HELM.search("/" + path):
        return schemas.helm
    # Exact manifest names and simple extensions are disjoint. Multi-part
    # suffixes must still match names like orders.contextvoyage.jsonl.
    named = REGISTRY.get(name)
    if named is None:
        if name.endswith(".jsonl"):
            named = next(
                (
                    fn
                    for suffix, fn in REGISTRY.items()
                    if suffix.endswith(".jsonl") and name.endswith(suffix)
                ),
                None,
            )
        else:
            _, dot, suffix = name.rpartition(".")
            named = REGISTRY.get(dot + suffix) if dot else None
    if named is None and path.endswith((".yaml", ".yml", ".json")):
        if "asyncapi" in name.lower():
            return schemas.asyncapi
        if SPECIFICATION.search("/" + path.lower()):
            return specification
    return named


HELM = re.compile(r"/(?:values[\w.-]*\.ya?ml|(?:charts?|helm)/(?:[^/]+/)*templates/[^/]+\.ya?ml)$")
SPECIFICATION = re.compile(
    r"/[^/]*(?:openapi|swagger)[^/]*$|/(?:openapi|swagger|api-specs?|specs|apis|contracts)/(?:[^/]+/)*[^/]+$"
)


def specification(path, source):
    """Identify a contract by its declared format, not its folder."""
    if re.search(r"""^\s*["']?asyncapi["']?\s*:""", source, re.M):
        return schemas.asyncapi(path, source)
    if re.search(r"""^\s*\{?\s*["']?openapi["']?\s*:""", source, re.M):
        return openapi(path, source)
    return []


def supported(path):
    return handler(path) is not None


def extract(path, source, regions=None, ports=None, flows=None, *, profile=None, route_hints=None):
    fn = handler(path)
    if fn is schemas.mybatis:
        from contextvoyage import batch_xml

        return [*fn(path, source, ports), *batch_xml.extract(path, source, ports)]
    if fn is cloud_context:
        return list(fn(path, source, profile))
    if fn in (spring_application, properties):
        selected = PROFILE_FILE.fullmatch(Path(path).name)
        if selected and selected[1] not in (profile or "").split(","):
            return []
        return list(fn(path, source, profile))
    if fn is deployment.read:
        return fn(path, source, ports if ports is not None else [])
    if fn in (csharp, rust):
        return fn(path, source, regions, ports)
    if fn is python:
        return python(path, source, regions, ports, flows)
    if fn is go_module and ports is not None:
        from contextvoyage.grpc_links import module

        module(path, source, ports)
    if fn is compiled:
        return list(fn(path, source, regions, flows, ports, route_hints))
    if fn in (javascript, kotlin):
        return list(fn(path, source, ports, regions))
    if fn in (avro_schema, proto, schemas.sql):
        return list(fn(path, source, ports))
    if fn in (services.declarations, services.codeowners, services.backstage, schemas.helm):
        return fn(path, source, ports if ports is not None else [])
    return list(fn(path, source))
