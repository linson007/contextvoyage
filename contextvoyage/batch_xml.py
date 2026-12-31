"""Namespace-aware Spring XML. No schema loading, imports, entities or bean instantiation."""

import re
from collections import Counter
from dataclasses import dataclass, field
from xml.parsers import expat

from contextvoyage.batch import Facts, ROLES, component, name, outcome

BATCH = "www.springframework.org/schema/batch"
BEANS = "www.springframework.org/schema/beans"
TASK = "www.springframework.org/schema/task"
P = "www.springframework.org/schema/p"


@dataclass
class Element:
    ns: str
    tag: str
    attrs: dict
    line: int
    children: list = field(default_factory=list)
    value: str = ""

    def get(self, key):
        return self.attrs.get(key, "")

    def first(self, ns, tag):
        return next((c for c in self.children if c.ns == ns and c.tag == tag), None)


def split(tag):
    ns, _, local = tag.rpartition(" ")
    return ns.removeprefix("https://").removeprefix("http://"), local


def parse(source):
    parser = expat.ParserCreate(namespace_separator=" ")
    root = Element("", "", {}, 1)
    stack = [root]
    count = 0

    def reject(*args):
        raise ValueError("Unsupported Spring XML declaration")

    def start(tag, attrs):
        nonlocal count
        count += 1
        if len(stack) > 96 or count > 100000:
            raise ValueError("Spring XML limit")
        node = Element(*split(tag), attrs, parser.CurrentLineNumber)
        stack[-1].children.append(node)
        stack.append(node)

    def data(text):
        if stack[-1].tag == "value" and len(stack[-1].value) <= 8192:
            stack[-1].value += text

    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = data
    try:
        parser.Parse(source, True)
    except expat.ExpatError as exc:
        raise ValueError("Malformed Spring XML") from exc
    return root.children[0]


def properties(bean):
    for attr, value in bean.attrs.items():
        ns, key = split(attr)
        if ns == P:
            yield key.removesuffix("-ref"), value, key.endswith("-ref"), bean.line
    for prop in bean.children:
        if prop.ns != BEANS or prop.tag not in ("property", "constructor-arg"):
            continue
        ref = prop.first(BEANS, "ref")
        literal = prop.first(BEANS, "value")
        key = prop.get("name") or prop.tag
        value = prop.get("ref") or prop.get("value")
        if ref:
            value = ref.get("bean") or ref.get("local")
        elif literal:
            value = literal.value.strip()
        yield key, value, bool(ref or prop.get("ref")), prop.line


RESOURCES = {"FileSystemResource", "ClassPathResource", "UrlResource", "PathResource"}


def resource_value(bean):
    if bean and bean.get("class").rsplit(".", 1)[-1] in RESOURCES:
        args = [v for k, v, r, _ in properties(bean) if k == "constructor-arg" and not r]
        if len(args) == 1:
            return ("classpath:" if bean.get("class").endswith("ClassPathResource") else "") + args[0]


def extract(path, source, ports):
    if "www.springframework.org/schema/" not in source:
        return []
    root = parse(source)
    facts = Facts(path, ports)
    aliases = {}
    roots = []
    schedules = Counter()

    def collect(node):
        if node.ns in ("", BEANS) and node.tag == "beans":
            for child in node.children:
                collect(child)
        elif node.ns == BEANS and node.tag == "alias":
            aliases.setdefault(name(node.get("name")), []).append(name(node.get("alias")))
        elif node.ns in (BEANS, BATCH, TASK):
            roots.append(node)

    collect(root)

    def define(owner, kind, key, line):
        if key:
            facts.define(owner, kind + ":" + key, line)
            for alias in aliases.get(key, ()):
                if alias:
                    facts.define(owner, kind + ":" + alias, line)

    def bean(node, inline="", expected=""):
        keys = [name(k) for k in [node.get("id"), *re.split(r"[,;\s]+", node.get("name"))] if name(k)]
        key = inline or (keys[0] if keys else "")
        if not key:
            return ""
        owner = f"xml:{path}#{key}"
        cls = name(node.get("class"))
        simple = cls.split(".")[-1]
        role = expected or component(simple)
        is_batch = cls.startswith("org.springframework.batch.")
        is_job = is_batch and simple in ("SimpleJob", "FlowJob", "JobParserJobFactoryBean")
        is_step = is_batch and simple in (
            "TaskletStep",
            "StepParserStepFactoryBean",
            "SimpleStepFactoryBean",
            "FaultTolerantStepFactoryBean",
        )
        if is_job or is_step:
            kind = "job" if is_job else "step"
            target = f"{kind}:{path}#{key}"
            facts.edge(target, "declares_" + kind, owner, node.line)
            if node.get("abstract") == "true":
                facts.detail(target, "batch_template", "Abstract " + kind, node.line)
            else:
                if is_job:
                    define(target, "jobName", key, node.line)
                for alias in keys:
                    define(target, kind, alias, node.line)
            owner = target
        if inline:
            facts.define(owner, "local:" + key, node.line)
        else:
            for alias in set(keys):
                define(owner, "bean", alias, node.line)
                if cls:
                    facts.define(owner, "class:" + alias + "/" + cls, node.line)
        if simple in RESOURCES:
            arg = node.first(BEANS, "constructor-arg")
            facts.location(owner, resource_value(node), arg.line if arg else node.line)
        quartz = cls.startswith("org.springframework.scheduling.quartz.")
        if not (is_batch or role or quartz):
            return owner
        if cls:
            facts.detail(owner, "batch_component", cls, node.line)
        if node.get("scope") in ("job", "step"):
            facts.detail(owner, "batch_scope", node.get("scope"), node.line)
        if parent := name(node.get("parent")):
            facts.ref(owner, "uses_parent", "bean:" + parent, node.line)
        props = list(properties(node))
        if quartz and simple == "MethodInvokingJobDetailFactoryBean":
            target = next((name(v) for k, v, r, _ in props if k == "targetObject" and r), "")
            method = next((name(v) for k, v, r, _ in props if k == "targetMethod" and not r), "")
            if target and method:
                facts.ref(owner, "invokes_method", f"method:{target}/{method}", node.line)
        if is_batch or role:
            for prop in node.children:
                if prop.ns != BEANS or prop.tag != "property":
                    continue
                attribute = prop.get("name")
                if attribute == "names" and (group := prop.first(BEANS, "list")):
                    facts.fields(
                        owner,
                        [
                            child.value.strip()
                            for child in group.children
                            if child.ns == BEANS and child.tag == "value"
                        ],
                        prop.line,
                    )
                if attribute not in (
                    "fieldExtractor",
                    "lineAggregator",
                    "lineMapper",
                    "lineTokenizer",
                    "delegate",
                    "delegates",
                ):
                    continue
                group = prop.first(BEANS, "list") or prop
                for index, child in enumerate(group.children):
                    if child.ns != BEANS:
                        continue
                    if child.tag == "bean":
                        local = f"{key}.{attribute}/{index}"
                        bean(child, local, role if attribute in ("delegate", "delegates") else "")
                        facts.ref(owner, "uses_delegate", "local:" + local, child.line)
                    elif child.tag == "ref" and group is not prop:
                        facts.ref(
                            owner,
                            "uses_delegate",
                            "bean:" + name(child.get("bean") or child.get("local")),
                            child.line,
                        )

        for attr, value, ref, n in props:
            if attr == "resource" and role in ("reader", "writer"):
                nested = next(
                    (p.first(BEANS, "bean") for p in node.children if p.get("name") == "resource"), None
                )
                if ref:
                    facts.ref(
                        owner,
                        "reads_resource" if role == "reader" else "writes_resource",
                        "bean:" + name(value),
                        n,
                    )
                else:
                    facts.artifact(owner, role, value or resource_value(nested), n)
            elif attr in ("sql", "queryString") and not ref and simple.startswith("Jdbc"):
                facts.sql(owner, value, n)
            elif (
                attr
                in (
                    "reader",
                    "writer",
                    "processor",
                    "itemReader",
                    "itemWriter",
                    "itemProcessor",
                    "tasklet",
                    "delegate",
                )
                and ref
            ):
                facts.ref(owner, "uses_" + attr.removeprefix("item").lower(), "bean:" + name(value), n)
            elif attr == "commitInterval" and value.isdigit():
                facts.detail(owner, "chunk_size", value[:10], n)
            elif attr == "names" and not ref:
                facts.fields(owner, [v.strip() for v in value.split(",")], n)
            elif attr in ("fieldExtractor", "lineAggregator", "lineMapper", "lineTokenizer") and ref:
                facts.ref(owner, "uses_delegate", "bean:" + name(value), n)
            elif quartz and simple in ("CronTriggerFactoryBean", "SimpleTriggerFactoryBean"):
                if attr in ("cronExpression", "repeatInterval"):
                    schedule = f"schedule:{path}#{key}"
                    facts.edge(schedule, "schedules", owner, n)
                    facts.timing(schedule, "cron" if attr == "cronExpression" else "repeatInterval", value, n)
                elif attr == "jobDetail" and ref:
                    facts.ref(owner, "runs_job_detail", "bean:" + name(value), n)
            elif quartz and simple == "JobDetailFactoryBean" and attr == "jobClass" and name(value):
                for method in ("execute", "executeInternal"):
                    facts.ref(owner, "invokes_method", f"method:{value}/{method}", n)
            elif quartz and simple == "MethodInvokingJobDetailFactoryBean" and attr == "targetObject" and ref:
                facts.ref(owner, "runs_component", "bean:" + name(value), n)
        if is_job:
            for prop in node.children:
                if prop.get("name") == "steps":
                    for group in prop.children:
                        if group.ns == BEANS and group.tag == "list":
                            previous = ""
                            for child in group.children:
                                if child.ns == BEANS and child.tag == "ref":
                                    target = "step:" + name(child.get("bean") or child.get("local"))
                                    facts.ref(
                                        owner,
                                        "includes_step" if previous else "starts_step",
                                        target,
                                        child.line,
                                    )
                                    facts.transition(owner, previous, target, None, child.line)
                                    previous = target
        return owner

    def part(node, owner):
        n = node.line
        if node.tag in ("tasklet", "chunk"):
            for role in ROLES:
                value = node.get("ref" if role == "tasklet" else role)
                if value:
                    facts.ref(owner, "uses_" + role, "bean:" + name(value), n)
            if size := node.get("commit-interval"):
                facts.detail(owner, "chunk_size", size if re.fullmatch(r"[1-9]\d{0,8}", size) else "", n)
        if node.tag in (*ROLES, "listener"):
            link = node.first(BEANS, "ref")
            ref = (link.get("bean") or link.get("local")) if link else node.get("ref")
            nested = node.first(BEANS, "bean")
            if nested:
                key = f"{owner}.{node.tag}@{n}"
                bean(nested, key, node.tag)
                facts.ref(owner, "uses_" + node.tag, "local:" + key, nested.line)
            elif ref and (node.tag != "tasklet" or link):
                facts.ref(owner, "uses_" + node.tag, "bean:" + name(ref), n)
        if node.tag == "partition" and node.get("step"):
            facts.ref(owner, "includes_step", "step:" + name(node.get("step")), n)
        if node.tag == "job" and node.get("ref"):
            facts.ref(owner, "launches_job", "job:" + name(node.get("ref")), n)
        for child in node.children:
            if child.ns == BATCH:
                part(child, owner)

    def workflow(node, parent="", key=""):
        key = key or name(node.get("id"))
        if not key:
            return
        kind = node.tag if node.tag in ("job", "step") else "flow"
        local = f"{parent}/{key}" if parent else key
        owner = f"{kind}:{path}#{local}"
        facts.edge(owner, "declares_" + kind, f"xml:{path}#{local}", node.line)
        abstract = node.get("abstract") == "true"
        if abstract:
            facts.detail(owner, "batch_template", "Abstract " + kind, node.line)
        else:
            define(owner, "local" if parent else kind, local, node.line)
        if not parent:
            define(owner, "bean", key, node.line)
            if kind == "job" and not abstract:
                define(owner, "jobName", key, node.line)
        if base := name(node.get("parent")):
            facts.ref(owner, "uses_parent", "bean:" + base, node.line)
        if ref := name(node.get("ref")):
            facts.ref(owner, "uses_flow" if kind == "flow" else "uses_parent", kind + ":" + ref, node.line)
        if decider := name(node.get("decider")):
            facts.ref(owner, "uses_decider", "bean:" + decider, node.line)
        first = True
        branch = 0
        for child in node.children:
            if child.ns != BATCH:
                continue
            if kind == "step" or child.tag not in ("step", "flow", "split", "decision"):
                part(child, owner)
                continue
            child_id = name(child.get("id"))
            if node.tag == "split" and child.tag == "flow":
                # Anonymous branches are legal. A parent-local ordinal keeps
                # equal step names in different branches distinct even when
                # the XML is on one line. Brackets cannot collide with NAME.
                branch += 1
                if not child.get("id"):
                    child_id = f"branch[{branch}]"
            if not child_id:
                continue
            workflow(child, local, child_id)
            start = "local:" + local + "/" + child_id
            facts.ref(
                owner, "starts_step" if first and node.tag != "split" else "includes_step", start, child.line
            )
            first = False
            if target := name(child.get("next")):
                facts.transition(owner, start, "local:" + local + "/" + target, None, child.line)
            for rule in child.children:
                if rule.ns != BATCH:
                    continue
                if rule.tag == "next":
                    facts.transition(
                        owner, start, "local:" + local + "/" + name(rule.get("to")), rule.get("on"), rule.line
                    )
                if rule.tag in ("end", "stop", "fail"):
                    facts.detail(
                        owner,
                        "batch_outcome",
                        child_id + " " + rule.tag + " " + outcome(rule.get("on")),
                        rule.line,
                    )

    for node in roots:
        if node.ns == BATCH and node.tag in ("job", "step", "flow"):
            workflow(node)
        elif node.ns == BEANS and node.tag == "bean":
            bean(node)
        elif node.ns == TASK and node.tag == "scheduled-tasks":
            for task in node.children:
                if task.ns != TASK or task.tag != "scheduled":
                    continue
                key, method = name(task.get("ref")), name(task.get("method"))
                schedules[key, method] += 1
                count = schedules[key, method]
                suffix = "" if count == 1 else f"/{count}"
                owner = f"schedule:{path}#{key}.{method}{suffix}"
                facts.edge(owner, "schedules", f"xml:{path}#{key}.{method}", task.line)
                facts.ref(owner, "runs_component", "bean:" + key, task.line)
                facts.ref(owner, "invokes_method", f"method:{key}/{method}", task.line)
                for item in ("cron", "fixed-delay", "fixed-rate", "initial-delay"):
                    if task.get(item):
                        facts.timing(owner, item, task.get(item), task.line, task.get("zone"))
    return list(facts.edges)
