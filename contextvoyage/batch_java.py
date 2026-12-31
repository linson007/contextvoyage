"""Spring Batch and file boundaries from the existing Java syntax tree."""

import re
from collections import defaultdict

from contextvoyage.batch import Facts, ROLES, component, name, outcome
from contextvoyage.grpc_links import nodes
from contextvoyage.languages import field, text

# Avoid an extra traversal on unrelated Java sources.
SIGNALS = (
    "org.springframework.batch.",
    "JobBuilder",
    "StepBuilder",
    "JobLauncher",
    "JobExecutionDecider",
    "JobExecutionListener",
    "StepExecutionListener",
    "JobOperator",
    "Tasklet",
    "ItemReader",
    "ItemWriter",
    "ItemProcessor",
    "Scheduled",
    "CronScheduleBuilder",
    "FileOutputStream",
    "FileInputStream",
    "FileReader",
    "FileWriter",
    "Files.",
    "S3Client",
    "S3AsyncClient",
    "AmazonS3",
    "ChannelSftp",
    "FTPClient",
    "SftpRemoteFileTemplate",
    "BlobClient",
    "ItemStreamReader",
    "ItemStreamWriter",
    "org.quartz.",
    "FileSystemResource",
    "UrlResource",
    "ClassPathResource",
    "PathResource",
)
RESOURCES = {
    "Resource",
    "WritableResource",
    "FileSystemResource",
    "UrlResource",
    "ClassPathResource",
    "PathResource",
}
STORAGE_CLIENTS = {
    "AmazonS3": "com.amazonaws.services.s3.AmazonS3",
    "S3Client": "software.amazon.awssdk.services.s3.S3Client",
    "S3AsyncClient": "software.amazon.awssdk.services.s3.S3AsyncClient",
    "ChannelSftp": "com.jcraft.jsch.ChannelSftp",
    "FTPClient": "org.apache.commons.net.ftp.FTPClient",
    "SftpRemoteFileTemplate": "org.springframework.integration.sftp.session.SftpRemoteFileTemplate",
    "BlobClient": "com.azure.storage.blob.BlobClient",
}
SKIP = ("class_declaration", "class_body", "interface_declaration")
ROLE_METHODS = {
    "writer": ("write",),
    "reader": ("read",),
    "processor": ("process",),
    "tasklet": ("execute",),
    "decider": ("decide",),
    "listener": ("beforeJob", "afterJob", "beforeStep", "afterStep"),
}


def line(node):
    return node.start_point.row + 1


def simple(node):
    return text(field(node, "type")).partition("<")[0].strip().split(".")[-1]


def args(node):
    group = field(node, "arguments")
    return [arg for arg in group.named_children if "comment" not in arg.type] if group else []


def attrs(node):
    return {
        text(field(p, "key")) if p.type == "element_value_pair" else "value": field(p, "value")
        if p.type == "element_value_pair"
        else p
        for p in args(node)
    }


def annotations(node):
    for child in node.named_children:
        if child.type == "modifiers":
            for tag in nodes(child, "annotation", "marker_annotation"):
                yield text(field(tag, "name")).split(".")[-1], tag


def receiver(node):
    return text(field(node, "object")).removeprefix("this.")


def chain(expr):
    """Only follow the receiver, never calls in the arguments of a builder."""
    calls = []
    while expr and expr.type == "method_invocation":
        calls.append((text(field(expr, "name")), args(expr), line(field(expr, "name"))))
        expr = field(expr, "object")
    return expr, calls[::-1]


def entries(node):
    return node.named_children if node and node.type == "element_value_array_initializer" else [node]


def variables(root, evaluate):
    types, aliases = {}, {}
    for declaration in nodes(
        root, "formal_parameter", "field_declaration", "local_variable_declaration", skip=SKIP
    ):
        qualifier = None
        for key, ann in annotations(declaration):
            if key in ("Qualifier", "Resource", "Named"):
                attr = attrs(ann)
                qualifier = name(evaluate(attr.get("name") or attr.get("value")))
        for entry in [declaration] if declaration.type == "formal_parameter" else declaration.named_children:
            if entry.type in ("variable_declarator", "formal_parameter"):
                key = text(field(entry, "name"))
                types[key] = simple(declaration)
                aliases[key] = qualifier
    return types, aliases


def local_values(body):
    values = defaultdict(list)
    for node in nodes(body, "variable_declarator", "assignment_expression", skip=SKIP):
        if node.type == "assignment_expression":
            values[text(field(node, "left"))].append(None)
        else:
            values[text(field(node, "name"))].append(field(node, "value"))
    return {k: v[0] for k, v in values.items() if len(v) == 1 and v[0] is not None}


def java_resource(expr, evaluate, locals_, depth=0):
    if expr is None or depth > 5:
        return None
    if expr.type == "identifier" and text(expr) in locals_:
        return java_resource(locals_[text(expr)], evaluate, locals_, depth + 1)
    if expr.type == "object_creation_expression":
        kind = simple(expr)
        if (
            kind
            in (
                "FileSystemResource",
                "WritableResource",
                "PathResource",
                "File",
                "UrlResource",
                "ClassPathResource",
            )
            and len(args(expr)) == 1
        ):
            value = java_resource(args(expr)[0], evaluate, locals_, depth + 1)
            return "classpath:" + value if value and kind == "ClassPathResource" else value
        return None
    if expr.type == "method_invocation":
        method = receiver(expr) + "." + text(field(expr, "name"))
        if method in ("Path.of", "Paths.get", "java.nio.file.Path.of", "java.nio.file.Paths.get"):
            parts = [evaluate(param) for param in args(expr)]
            if parts and all(parts) and all(not p.startswith("/") for p in parts[1:]):
                return "/".join(parts)
            return None
        if method in ("URI.create", "java.net.URI.create") and len(args(expr)) == 1:
            return evaluate(args(expr)[0])
        if method.endswith(".toFile"):
            return java_resource(field(expr, "object"), evaluate, locals_, depth + 1)
        return None
    return evaluate(expr)


def file_io(facts, owner, body, types, evaluate, locals_, imports):
    """A literal filename alone does not prove I/O. Require an operation and a known receiver."""

    def resource(expr):
        return java_resource(expr, evaluate, locals_)

    for expression in nodes(body, "object_creation_expression", "method_invocation", skip=SKIP):
        arguments = args(expression)
        if not arguments:
            continue
        n = line(expression)
        first = arguments[0]
        if expression.type == "object_creation_expression":
            kind = simple(expression)
            if (
                kind in ("FileOutputStream", "FileWriter", "FileInputStream", "FileReader")
                and text(field(expression, "type")) in (kind, "java.io." + kind)
                and imports.get(kind, "java.io." + kind) == "java.io." + kind
            ):
                role = "reader" if kind in ("FileReader", "FileInputStream") else "writer"
                facts.artifact(owner, role, resource(first), n)
            continue
        obj = receiver(expression)
        method = text(field(expression, "name"))
        if (
            obj in ("Files", "java.nio.file.Files")
            and imports.get("Files", "java.nio.file.Files") == "java.nio.file.Files"
        ):
            if method in ("write", "writeString", "newBufferedWriter", "newOutputStream"):
                facts.artifact(owner, "writer", resource(first), n)
            elif method in (
                "readString",
                "readAllBytes",
                "lines",
                "readAllLines",
                "newInputStream",
                "newBufferedReader",
            ):
                facts.artifact(owner, "reader", resource(first), n)
            elif method in ("move", "copy") and len(arguments) >= 2:
                if src := resource(first):
                    facts.artifact(owner, "reader", src, n)
                if dest := resource(arguments[1]):
                    facts.artifact(owner, "writer", dest, n)
        kind = types.get(obj)
        if kind not in STORAGE_CLIENTS or imports.get(kind, STORAGE_CLIENTS[kind]) != STORAGE_CLIENTS[kind]:
            continue
        if kind in ("AmazonS3", "S3Client", "S3AsyncClient") and method in ("putObject", "getObject"):
            bucket = key = None
            request = locals_.get(text(first), first) if first.type == "identifier" else first
            if (
                kind == "AmazonS3"
                and request.type == "object_creation_expression"
                and simple(request) in ("PutObjectRequest", "GetObjectRequest")
                and len(args(request)) >= 2
            ):
                bucket, key = map(evaluate, args(request)[:2])
            elif kind == "AmazonS3" and len(arguments) >= 2:
                bucket, key = evaluate(first), evaluate(arguments[1])
            else:
                if request.type == "lambda_expression":
                    request = field(request, "body")
                _, calls = chain(request)
                for call, params, _ in calls:
                    if call == "bucket" and len(params) == 1:
                        bucket = evaluate(params[0])
                    if call == "key" and len(params) == 1:
                        key = evaluate(params[0])
            value = f"s3://{bucket}/{key}" if key and bucket and re.fullmatch(r"[\w.-]+", bucket) else None
            writing = method == "putObject"
            facts.artifact(owner, "writer" if writing else "reader", value, n, "s3")
            if len(arguments) >= 2:
                data = arguments[-1]
                if (
                    data.type == "method_invocation"
                    and text(field(data, "name")) in ("fromFile", "toFile")
                    and args(data)
                ):
                    data = args(data)[0]
                if (
                    data.type in ("object_creation_expression", "method_invocation")
                    or types.get(text(data)) in ("Path", "File")
                ) and (source := resource(data)):
                    facts.artifact(owner, "reader" if writing else "writer", source, n)
        if kind in ("ChannelSftp", "SftpRemoteFileTemplate", "FTPClient") and method in (
            "put",
            "get",
            "storeFile",
            "retrieveFile",
            "send",
        ):
            writing = method in ("put", "send", "storeFile")
            protocol = "ftp" if kind == "FTPClient" else "sftp"
            # A remote path without an endpoint must not collide with local files.
            dest = arguments[1] if kind == "ChannelSftp" and writing and len(arguments) > 1 else first
            value = evaluate(dest) or ""
            facts.artifact(
                owner,
                "writer" if writing else "reader",
                value if value.startswith(protocol + "://") else None,
                n,
                protocol,
            )
            if kind == "ChannelSftp" and len(arguments) > 1:
                if local := resource(first if writing else arguments[1]):
                    facts.artifact(owner, "reader" if writing else "writer", local, n)
        if kind == "BlobClient" and method in (
            "upload",
            "uploadFromFile",
            "downloadToFile",
            "downloadStream",
        ):
            writing = method.startswith("upload")
            facts.artifact(owner, "writer" if writing else "reader", None, n, "azure")
            if method.endswith("File") and (value := resource(first)):
                facts.artifact(owner, "reader" if writing else "writer", value, n)


def extract(path, root, evaluate, ports):
    facts = Facts(path, ports)
    imports = {}
    package = ""
    spring = False
    for item in root.named_children:
        if item.type == "package_declaration":
            package = text(item).removeprefix("package").strip().rstrip(";") + "."
        if item.type == "import_declaration":
            value = text(item).removeprefix("import").strip().rstrip(";")
            if not value.endswith("*"):
                imports[value.split(".")[-1]] = value
            spring |= value.startswith("org.springframework.batch.")

    for cls in nodes(root, "class_declaration", "record_declaration"):
        if field(cls, "body"):
            ClassContext(cls, facts, package, imports, spring, evaluate).inspect()
    return list(facts.edges)


class ClassContext:
    """Declared types, injection aliases and Spring component identities in one class."""

    def __init__(self, cls, facts, package, imports, spring, evaluate):
        self.cls = cls
        self.body = field(cls, "body")
        self.imports = imports
        self.package = package
        self.spring = spring
        self.facts = facts
        self.evaluate = evaluate
        parent = cls
        parts = []
        while parent:
            if parent.type in ("class_declaration", "record_declaration"):
                parts.insert(0, text(field(parent, "name")))
            parent = parent.parent
        self.name = ".".join(parts)
        self.fqn = package + self.name
        self.owner = f"java:{facts.path}.{self.name}"
        self.types, self.aliases = {}, {}
        self.resources = set()
        self.deciders = set()
        for child in self.body.named_children:
            if child.type == "method_declaration":
                if simple(child) in RESOURCES:
                    self.resources.add(text(field(child, "name")))
                if simple(child) == "JobExecutionDecider" and self.valid(simple(child)):
                    self.deciders.add(text(field(child, "name")))
            if child.type == "field_declaration":
                fields, labels = variables(child, evaluate)
                self.types.update(fields)
                self.aliases.update(labels)
        self.constructor_injections()
        tags = dict(annotations(cls))
        self.bean = ""
        for tag in ("Component", "Service", "Configuration", "Controller", "RestController"):
            if tag in tags:
                value = attrs(tags[tag]).get("value")
                default = parts[-1] if parts[-1][:2].isupper() else parts[-1][:1].lower() + parts[-1][1:]
                self.bean = name(evaluate(value)) if value else default
        self.implements = text(field(cls, "interfaces")) + " " + text(field(cls, "superclass"))
        self.roles = {
            role
            for kind in re.findall(r"\w+", self.implements)
            if (role := component(kind)) and self.valid(kind)
        }

    def valid(self, kind):
        return kind not in self.imports or self.imports[kind].startswith("org.springframework.batch.")

    def constructor_injections(self):
        constructors = [m for m in self.body.named_children if m.type == "constructor_declaration"]
        if len(constructors) != 1:
            return
        params, aliases = variables(constructors[0], self.evaluate)
        for assignment in nodes(constructors[0], "assignment_expression", skip=SKIP):
            key = text(field(assignment, "left")).removeprefix("this.")
            source = text(field(assignment, "right"))
            if key in self.types and self.types[key] == params.get(source) and self.aliases.get(key) is None:
                self.aliases[key] = (
                    aliases[source]
                    if aliases.get(source) is not None
                    else (source if source != key else None)
                )

    def inspect(self):
        if self.roles:
            self.facts.define(self.owner, "type:" + self.fqn, line(self.cls))
            if self.bean:
                self.facts.define(self.owner, "bean:" + self.bean, line(self.cls))
            self.facts.detail(self.owner, "batch_component", self.fqn, line(self.cls))
        for method in self.body.named_children:
            if method.type == "method_declaration" and field(method, "body"):
                Method(self, method).inspect()


class Method:
    """Extract launcher, schedule, resource and builder evidence at method scope."""

    def __init__(self, cls, method):
        self.cls = cls
        self.method = method
        self.evaluate = cls.evaluate
        self.facts = cls.facts
        self.fn = text(field(method, "name"))
        self.owner = cls.owner + "." + self.fn
        self.body = field(method, "body")
        self.declared = simple(method)
        self.annotations = list(annotations(method))
        self.tags = dict(self.annotations)
        named = attrs(self.tags["Bean"]) if "Bean" in self.tags else {}
        value = named.get("name") or named.get("value")
        self.beans = [name(self.evaluate(x)) for x in entries(value)] if value else [self.fn]
        if "Qualifier" in self.tags:
            self.beans.append(name(self.evaluate(attrs(self.tags["Qualifier"]).get("value"))))
        local_types, labels = variables(method, self.evaluate)
        self.types = {**cls.types, **local_types}
        self.aliases = {**cls.aliases, **labels}
        self.local = local_values(self.body)
        self.schedule_count = 0

    def ref(self, expr, kind):
        if expr is None:
            return ""
        if expr.type == "method_invocation" and receiver(expr) in ("", "this"):
            return "call:" + self.cls.fqn + "/" + text(field(expr, "name"))
        if expr.type == "identifier" or (expr.type == "field_access" and text(expr).startswith("this.")):
            key = text(expr).removeprefix("this.")
            alias = self.aliases.get(key)
            if alias is not None:
                return kind + ":" + name(alias)
            if kind in ("job", "step", "flow") and self.types.get(key) == kind.capitalize():
                return "typed:" + kind + "/" + name(key)
            return kind + ":" + name(key)
        if expr.type == "object_creation_expression":
            typ = simple(expr)
            return "type:" + self.cls.imports.get(typ, self.cls.package + typ)
        return ""

    def bind(self, node, kind, n):
        self.facts.define(node, "call:" + self.cls.fqn + "/" + self.fn, n)
        if "Bean" in self.tags:
            for alias in set(self.beans):
                if alias:
                    self.facts.define(node, kind + ":" + alias, n)

    def resource(self, target, role, expr, n):
        if role not in ("reader", "writer"):
            return
        raw = java_resource(expr, self.evaluate, self.local)
        is_method = expr.type == "method_invocation" and text(field(expr, "name")) in self.cls.resources
        if not raw and (is_method or self.types.get(text(expr).removeprefix("this.")) in RESOURCES):
            self.facts.ref(
                target, "reads_resource" if role == "reader" else "writes_resource", self.ref(expr, "bean"), n
            )
        else:
            self.facts.artifact(target, role, raw, n)

    def settings(self, target, role, calls):
        for call, params, n in calls:
            if call in ("resource", "setResource") and params:
                self.resource(target, role, params[0], n)
            elif call in ("sql", "setSql") and len(params) == 1:
                self.facts.sql(target, self.evaluate(params[0]), n)
            elif call in ("names", "setNames") and role in ("reader", "writer"):
                self.facts.fields(target, [self.evaluate(arg) for arg in params], n)
            elif call in ("delegate", "setDelegate") and params:
                self.facts.ref(target, "uses_delegate", self.ref(params[0], "bean"), n)

    def schedule(self, n):
        self.schedule_count += 1
        suffix = "" if self.schedule_count == 1 else f"/{self.schedule_count}"
        schedule = f"schedule:{self.facts.path}#{self.cls.name}.{self.fn}{suffix}"
        self.facts.edge(schedule, "schedules", self.owner, n)
        return schedule

    def schedules(self):
        for label, tag in self.annotations:
            if label != "Scheduled" or not self.cls.imports.get(
                "Scheduled", "org.springframework.scheduling.annotation.Scheduled"
            ).startswith("org.springframework.scheduling."):
                continue
            schedule = self.schedule(line(tag))
            config = attrs(tag)
            for key, expr in config.items():
                if key.removesuffix("String") not in ("cron", "fixedDelay", "fixedRate", "initialDelay"):
                    continue
                timing = (
                    text(expr).rstrip("Ll").replace("_", "")
                    if expr.type == "decimal_integer_literal"
                    else self.evaluate(expr)
                )
                zone = (self.evaluate(config.get("zone")) or "?") if "zone" in config else ""
                unit = text(config.get("timeUnit")).split(".")[-1]
                self.facts.timing(schedule, key.removesuffix("String"), timing, line(tag), zone, unit)

    def trigger(self):
        if self.schedule_count:
            return "Scheduled"
        if any(t.endswith("Mapping") for t in self.tags):
            return "HTTP"
        if {"KafkaListener", "RabbitListener", "JmsListener", "SqsListener"} & self.tags.keys():
            return "Message"
        if self.declared in ("CommandLineRunner", "ApplicationRunner") or (
            self.fn == "run" and re.search(r"\b(CommandLineRunner|ApplicationRunner)\b", self.cls.implements)
        ):
            return "Startup"
        return "Launcher"

    def launchers(self):
        for call in nodes(self.body, "method_invocation", skip=SKIP):
            op = text(field(call, "name"))
            if op not in ("run", "start", "cronSchedule", "forJob", "newJob"):
                continue
            obj = receiver(call)
            kind = self.types.get(obj)
            params = args(call)
            if not params:
                continue
            if (
                op == "cronSchedule"
                and obj == "CronScheduleBuilder"
                and self.cls.imports.get(obj, "org.quartz.CronScheduleBuilder")
                == "org.quartz.CronScheduleBuilder"
            ):
                schedule = self.schedule(line(call))
                self.facts.timing(schedule, "cron", self.evaluate(params[0]), line(call))
                continue
            if (
                op == "newJob"
                and obj == "JobBuilder"
                and self.declared == "JobDetail"
                and self.cls.imports.get(obj, "org.quartz.JobBuilder") == "org.quartz.JobBuilder"
            ):
                self.bind(self.owner, "bean", line(call))
                job_class = text(params[0]).removesuffix(".class")
                if name(job_class) and params[0].type == "class_literal":
                    full = self.cls.imports.get(
                        job_class, job_class if "." in job_class else self.cls.package + job_class
                    )
                    method = "method:" + full + "/"
                    self.facts.ref(self.owner, "invokes_method", method + "execute", line(call))
                    self.facts.ref(self.owner, "invokes_method", method + "executeInternal", line(call))
                continue
            if (
                op == "forJob"
                and self.declared in ("Trigger", "CronTrigger", "SimpleTrigger")
                and "TriggerBuilder" in obj
            ):
                self.facts.ref(self.owner, "runs_job_detail", self.ref(params[0], "bean"), line(call))
                continue
            launcher = op == "run" and (
                kind in ("JobLauncher", "TaskExecutorJobLauncher", "SimpleJobLauncher")
                or (obj == "jobLauncher" and not kind and self.cls.spring)
            )
            operator = op == "start" and kind == "JobOperator"
            if not (launcher or operator) or not self.cls.valid(kind):
                continue
            job = name(self.evaluate(params[0])) if operator else ""
            self.facts.ref(
                self.owner,
                "launches_job",
                "jobName:" + job if job else self.ref(params[0], "job"),
                line(call),
            )
            self.facts.detail(self.owner, "trigger_kind", self.trigger(), line(call))

    def inspect(self):
        if any(self.fn in ROLE_METHODS[role] for role in self.cls.roles):
            self.facts.edge(self.cls.owner, "batch_component", self.owner, line(self.method))
        self.schedules()
        self.launchers()
        file_io(self.facts, self.owner, self.body, self.types, self.evaluate, self.local, self.cls.imports)
        if any(
            (self.owner, rel) in self.facts.operations
            for rel in ("launches_job", "writes_artifact", "reads_artifact")
        ):
            self.facts.define(self.owner, "method:" + self.cls.fqn + "/" + self.fn, line(self.method))
            if self.cls.bean:
                self.facts.define(self.owner, "method:" + self.cls.bean + "/" + self.fn, line(self.method))
        if not (
            component(self.declared)
            or self.declared in ("Job", "Step", "Flow", "SimpleJob", "TaskletStep", "FlowJob", "SimpleFlow")
            or "Bean" in self.tags
        ):
            return
        returns = [s for s in self.body.named_children if s.type == "return_statement" and s.named_children]
        if len(returns) != 1:
            return
        result = returns[0].named_children[-1]
        expr = self.local.get(text(result), result) if result.type == "identifier" else result
        if self.declared in RESOURCES and "Bean" in self.tags:
            self.bind(self.owner, "bean", line(self.method))
            self.facts.location(self.owner, java_resource(expr, self.evaluate, self.local), line(expr))
            return
        base, calls = chain(expr)
        builder = simple(base) if base and base.type == "object_creation_expression" else ""
        factory = self.types.get(text(base).removeprefix("this."), "")
        if (
            not factory
            and self.cls.spring
            and text(base) in ("jobBuilderFactory", "jobBuilders", "stepBuilderFactory", "stepBuilders")
        ):
            factory = "JobBuilderFactory" if text(base).startswith("job") else "StepBuilderFactory"
        kind = {"JobBuilder": "job", "StepBuilder": "step", "FlowBuilder": "flow"}.get(builder)
        parameters = args(base) if builder else []
        if (
            not kind
            and factory in ("JobBuilderFactory", "StepBuilderFactory")
            and calls
            and calls[0][0] == "get"
            and self.cls.valid(factory)
        ):
            kind = "job" if factory == "JobBuilderFactory" else "step"
            parameters = calls[0][1]
        if (
            kind
            and self.cls.valid(builder)
            and self.cls.valid(self.declared)
            and (self.cls.spring or "Bean" in self.tags or self.declared in ("Job", "Step", "Flow"))
            and any(c == "build" for c, _, _ in calls)
        ):
            self.workflow(kind, parameters, calls, line(base))
            return
        role = component(builder) or component(self.declared)
        if role and self.cls.valid(self.declared) and (self.cls.valid(builder) or component(self.declared)):
            self.bind(self.owner, "bean", line(self.method))
            self.facts.detail(
                self.owner,
                "batch_component",
                (builder or self.declared).removesuffix("Builder"),
                line(self.method),
            )
            if "StepScope" in self.tags or "JobScope" in self.tags:
                self.facts.detail(
                    self.owner,
                    "batch_scope",
                    "step" if "StepScope" in self.tags else "job",
                    line(self.method),
                )
            if (
                expr.type == "object_creation_expression"
                and args(expr)
                and simple(expr) in ("FlatFileItemReader", "FlatFileItemWriter")
            ):
                self.resource(self.owner, role, args(expr)[0], line(expr))
            if builder:
                self.facts.ref(self.owner, "uses_implementation", self.ref(base, "bean"), line(base))
            if result.type == "identifier":
                calls.extend(
                    (text(field(c, "name")), args(c), line(c))
                    for c in nodes(self.body, "method_invocation", skip=SKIP)
                    if receiver(c) == text(result)
                )
            self.settings(self.owner, role, calls)

    def workflow(self, kind, parameters, calls, n):
        literal = name(self.evaluate(parameters[0])) if parameters else ""
        implicit = (
            "Bean" in self.tags
            and len(parameters) == 1
            and self.types.get(text(parameters[0])) == "JobRepository"
        )
        key = literal or (self.fn if implicit else "?")
        target = f"{kind}:{self.facts.path}#{self.cls.name}.{self.fn}/{key}"
        self.facts.edge(target, "declares_" + kind, self.owner, n)
        self.bind(target, kind, n)
        if kind == "job" and key != "?":
            self.facts.define(target, "jobName:" + key, n)
        previous, condition = [], None
        for op, params, loc in calls:
            if kind in ("job", "flow"):
                if op == "on" and params:
                    condition = self.evaluate(params[0]) or "?"
                elif op in ("start", "next", "from", "to", "flow", "add") and params:
                    for param in params if op == "add" else params[:1]:
                        typ = self.types.get(text(param).removeprefix("this."))
                        decider = (typ == "JobExecutionDecider" and self.cls.valid(typ)) or (
                            param.type == "method_invocation"
                            and receiver(param) in ("", "this")
                            and text(field(param, "name")) in self.cls.deciders
                        )
                        key = "flow" if op in ("flow", "add") or typ == "Flow" else "step"
                        step = self.ref(param, "bean" if decider else key)
                        if op != "from":
                            rel = "starts_step" if op in ("start", "flow") else "includes_step"
                            self.facts.ref(target, "uses_decider" if decider else rel, step, loc)
                            if op in ("next", "to"):
                                for branch in previous:
                                    self.facts.transition(target, branch, step, condition, loc)
                        # add(...) contributes parallel flows. A following
                        # transition must include each branch of the split.
                        if op == "add":
                            previous.append(step or "?")
                        else:
                            previous = [step or "?"]
                        condition = None
                elif op in ("stop", "end", "fail") and condition:
                    self.facts.detail(
                        target,
                        "batch_outcome",
                        op + " " + outcome(condition),
                        loc,
                    )
                    condition = None
            if op in (*ROLES, "listener") and params:
                self.part(target, op, params[0], loc)
            elif op == "chunk" and params:
                size = text(params[0]).replace("_", "")
                self.facts.detail(
                    target, "chunk_size", size if re.fullmatch(r"[1-9]\d{0,8}", size) else "", loc
                )
            elif op == "job" and params:
                self.facts.ref(target, "launches_job", self.ref(params[0], "job"), loc)
            elif (op == "partitioner" and len(params) == 1) or (op == "step" and params):
                self.facts.ref(target, "includes_step", self.ref(params[0], "step"), loc)

    def part(self, target, role, expr, loc):
        root, calls = chain(expr)
        if expr.type in ("lambda_expression", "method_reference"):
            key = "local:" + target + "#" + role
            self.facts.define(self.owner, key, loc)
        elif root and root.type == "object_creation_expression" and component(simple(root)):
            inline = f"component:{target}#{role}@{loc}"
            key = "local:" + inline
            self.facts.define(inline, key, loc)
            self.facts.detail(inline, "batch_component", simple(root).removesuffix("Builder"), loc)
            self.facts.ref(inline, "uses_implementation", self.ref(root, "bean"), loc)
            self.settings(inline, role, calls)
        else:
            key = self.ref(expr, "bean")
        self.facts.ref(target, "uses_" + role, key, loc)
