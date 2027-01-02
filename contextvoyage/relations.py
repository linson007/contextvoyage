"""Shared edge semantics for traversal, provenance, refresh and contract review."""

from contextvoyage.batch import DECLARATIONS, FILES_IN, FILES_OUT, LINKS


def path_bindings(db):
    """Table for the specific definition, Python and ownership roles in graph.restrict."""
    # A missing fast view falls back to the ordinary bindings view, including its
    # full grant checks. Never qualify the fallback with the main schema.
    if db.execute("SELECT 1 FROM sqlite_temp_master WHERE type='view' AND name='path_bindings'").fetchone():
        return "temp.path_bindings"
    return "bindings"


PUBLISHERS = {"publishes", "declared_publish", "observed_publish"}
SUBSCRIBERS = {"consumes", "declared_consume", "observed_consume"}
TABLE_READS = {"reads_table", "declared_read", "observed_read"}
TABLE_WRITES = {"writes_table", "declared_write", "observed_write"}
SCHEMA_LINKS = {"schema_read", "schema_filter", "schema_join", "schema_property"}
COLUMN_USES = {
    "reads_column",
    "filters_column",
    "joins_column",
    "writes_column",
    "maps_column",
    "inferred_column",
    "binds_column",
    "references_column",
    "indexes_column",
    *SCHEMA_LINKS,
}
COLUMN_SCHEMA = {
    "defines_column",
    "model_type",
    "primary_key",
    "foreign_key",
    "unique_key",
    "not_null",
    "alters_column",
    "drops_column",
    "renames_column",
    "renamed_column",
}
COLUMN_GAPS = {"reads_all_columns", "positional_insert", "uncertain_columns"}
COLUMN_RELATIONS = COLUMN_USES | COLUMN_SCHEMA | COLUMN_GAPS
OBSERVATIONS = {
    "observed_run",
    "observed_call",
    "observed_publish",
    "observed_consume",
    "observed_read",
    "observed_write",
}
REVERSE = SUBSCRIBERS | {"handles", "mentions", "java_overrides", *FILES_IN}
PROVENANCE = {
    "rust_calls": "inferred",
    **{rel: "configuration" for rel in DECLARATIONS},
    **{rel: "inferred" for rel in LINKS},
    "declared_import": "declared",
    "declared_export": "declared",
    **{
        key: "declared"
        for key in COLUMN_SCHEMA | {"maps_column", "maps_table", "indexes_column", "references_column"}
    },
    **{key: "inferred" for key in COLUMN_GAPS | SCHEMA_LINKS | {"inferred_column", "binds_column"}},
    "maps_statement": "inferred",
    "scip_calls": "compiler",
    "scip_references": "compiler",
    "scip_defined_in": "compiler",
    "scip_implemented_by": "compiler",
    "injects": "inferred",
    "cs_calls": "inferred",
    "kotlin_calls": "compiler",
    "queues_event": "inferred",
    "may_publish": "inferred",
    "py_receiver": "inferred",
    "type_check": "inferred",
    "imports_symbol": "declared",
    "go_http_handler": "inferred",
    "java_http": "inferred",
    "configured_address": "configuration",
    "service_dns": "configuration",
    "selects_workload": "inferred",
    "ts_workflow": "inferred",
    "feign_calls": "inferred",
    "webclient_calls": "inferred",
    "application_name": "configuration",
    "context_path": "configuration",
    "cloud_context": "configuration",
    "cloud_profile_context": "configuration",
    "http_handler": "inferred",
    "http_client": "inferred",
    "spring_handler": "inferred",
    "ts_http_template": "inferred",
    "declares_rpc": "contract",
    "declares_avro": "contract",
    **{
        key: "declared"
        for key in (
            "provided_by",
            "depends_on",
            "optional_dependency",
            "provides_version",
            "requests_version",
        )
    },
    "grpc_calls": "inferred",
    "grpc_handler": "inferred",
    "grpc_go_handler": "inferred",
    **{key: "compiler" for key in ("ts_calls", "ts_flows", "ts_controls", "ts_returns", "ts_http")},
    **{
        key: "contract"
        for key in (
            "defines_operation",
            "includes_schema",
            "declares_field",
            "requires_field",
            "accepts_body",
            "declares_type",
        )
    },
    **{
        key: "compiler"
        for key in ("java_calls", "java_external_calls", "java_flows", "java_returns", "java_overrides")
    },
    **{key: "compiler" for key in ("uses_symbol", "defined_in")},
    "internally_calls": "inferred",
    **{key: "compiler" for key in ("go_calls", "go_flows", "go_returns")},
    "implemented_by": "inferred",
    "mentions": "documented",
    **{key: "observed" for key in OBSERVATIONS},
    "declared_publish": "declared",
    "declared_consume": "declared",
    "declared_read": "declared",
    "declared_write": "declared",
    "declared_call": "declared",
    "resolves_to": "configuration",
    "timeout_for": "configuration",
    "timeout_value": "configuration",
    **{key: "declared" for key in ("blocks", "supports", "owned_by")},
    "alias": "declared",
    "implements": "declared",
    "requires": "declared",
    "constraint": "declared",
    "maps_to": "declared",
}
# For each relation, record which side depends on the other.
SOURCE_DEPENDS = {
    *COLUMN_USES,
    "maps_table",
    "maps_statement",
    *(LINKS - FILES_OUT),
    *DECLARATIONS,
    *FILES_IN,
    "injects",
    "cs_calls",
    "kotlin_calls",
    "calls",
    "py_calls",
    "py_receiver",
    "imports_symbol",
    "ts_calls",
    "java_calls",
    "java_external_calls",
    "go_calls",
    "rust_calls",
    "uses_symbol",
    "defined_in",
    "internally_calls",
    "http_client",
    "http_handler",
    "spring_handler",
    "go_http_handler",
    "grpc_calls",
    "grpc_handler",
    "grpc_go_handler",
    "feign_calls",
    "webclient_calls",
    *SUBSCRIBERS,
    "observed_call",
    "declared_call",
    "depends_on",
    "requests_version",
    "provided_by",
    "accepts_body",
    "defines_operation",
    "declares_field",
    "includes_schema",
    "ts_http",
    "ts_http_template",
    *TABLE_READS,
    "uses_operation",
    "resolves_field",
    "implements",
    "resolves_to",
}
TARGET_DEPENDS = {
    "defines_column",
    "drops_column",
    "renames_column",
    "alters_column",
    *FILES_OUT,
    "handles",
    *PUBLISHERS,
    "queues_event",
    "may_publish",
    "declares_rpc",
    "maps_to",
    *TABLE_WRITES,
    "resolves_to",
    "defines_table",
    "java_overrides",
}
# These rows describe the provider, so they never add an affected service.
PROVIDER = {
    "http_handler",
    "spring_handler",
    "go_http_handler",
    "grpc_handler",
    "grpc_go_handler",
    "provided_by",
    "defined_in",
    "declares_field",
    "includes_schema",
    "accepts_body",
    "defines_operation",
    "resolves_field",
    "implements",
    "resolves_to",
}
REMOVED = {
    "declares_job": "removed_batch_job",
    "declares_step": "removed_batch_step",
    "writes_artifact": "removed_export",
    "reads_artifact": "removed_import",
    "reads_resource": "removed_import",
    "writes_resource": "removed_export",
    "resource_location": "removed_resource",
    "declared_export": "removed_export",
    "declared_import": "removed_import",
    "artifact_field": "removed_artifact_field",
    "scheduled_at": "removed_schedule",
    "batch_setting": "removed_schedule_setting",
    "context_path": "removed_context_path",
    "cloud_context": "removed_context_path",
    "cloud_profile_context": "removed_context_path",
    "accepts_body": "removed_body",
    "includes_schema": "removed_schema_link",
    "requires": "removed_requirement",
    "owned_by": "removed_owner",
    "alias": "removed_alias",
    "feign_calls": "removed_feign_target",
    "webclient_calls": "removed_webclient_target",
    "grpc_handler": "removed_rpc_handler",
    "grpc_go_handler": "removed_rpc_handler",
    "depends_on": "removed_dependency",
    "handles": "removed_route",
    "defines_operation": "removed_operation",
    "declares_field": "removed_field",
    "consumes": "removed_subscription",
    "publishes": "removed_publisher",
    "declares_rpc": "removed_rpc",
    "declares_avro": "removed_avro_record",
}
ADDED = {
    "drops_column": "drop_column_statement",
    "renames_column": "rename_column_statement",
    "alters_column": "alter_column_statement",
    "declares_job": "added_batch_job",
    "declares_step": "added_batch_step",
    "writes_artifact": "added_export",
    "reads_artifact": "added_import",
    "reads_resource": "added_import",
    "writes_resource": "added_export",
    "resource_location": "added_resource",
    "declared_export": "added_export",
    "declared_import": "added_import",
    "artifact_field": "added_artifact_field",
    "scheduled_at": "added_schedule",
    "batch_setting": "added_schedule_setting",
    "context_path": "added_context_path",
    "cloud_context": "added_context_path",
    "cloud_profile_context": "added_context_path",
    "declares_field": "added_field",
    "requires": "added_requirement",
    "owned_by": "added_owner",
    "accepts_body": "added_body",
    "includes_schema": "added_schema_link",
    "alias": "added_alias",
    "feign_calls": "added_feign_target",
    "webclient_calls": "added_webclient_target",
    "grpc_handler": "added_rpc_handler",
    "grpc_go_handler": "added_rpc_handler",
    "depends_on": "added_dependency",
    "requires_field": "required_field",
    "blocks": "policy_block",
}


def families(roles, relations) -> set[str]:
    """Invalidate joins on both removal and insertion of their input facts."""
    result = set()
    for role in roles:
        if role in ("rust_definition", "rust_call_site", "rust_crate_site", "rust_module"):
            result.add("rust")
        if role in ("mapper_statement", "mapper_method", "sql_candidate"):
            result.add("topics")
        if role.startswith("batch_") or role in ("svc_module", "svc_declared", "java_test"):
            result.add("batch")
        if role.startswith("di_") or role == "definition":
            result.add("injection")
        if role.startswith("rpc_"):
            result.add("rpc")
        if role.startswith("kit_") or role == "deploy_host":
            result.add("go")
        if role.startswith("deploy_"):
            result.add("deployment")
        if role in (
            "definition",
            "reexport",
            "py_calls",
            "alias_definition",
            "package_definition",
            "imports_symbol",
            "py_receiver",
            "type_check",
            "py_argument",
            "py_result",
        ):
            result.add("python")
        if role == "http_route":
            result.update(("http", "spring"))
        if role == "svc_stream":
            result.add("java")
        if role == "svc_declared":
            result.add("spring")
        if role.startswith("svc_") or role == "deploy_selector":
            result.update(("http", "topics"))
    for rel in relations:
        if rel in COLUMN_RELATIONS or rel == "maps_table":
            result.add("topics")
        if rel in ("batch_setting", "batch_selector", "batch_enabled", "batch_job_name"):
            result.add("batch")
        if rel in ("java_calls", "java_overrides") or rel.startswith("calls_"):
            result.add("java")
        if rel in ("http_client", "publishes", "consumes", "reads_table", "writes_table"):
            result.add("java")
        if rel in ("cloud_context", "cloud_profile_context"):
            result.update(("http", "spring"))
        if rel.startswith("calls_") or rel in ("handles", "context_path"):
            result.add("http")
        if rel in ("handles", "context_path", "application_name"):
            result.add("spring")
        if rel in ("application_name", "resolves_to", "feign_calls", "webclient_calls"):
            result.add("http")
        if rel in (
            "publishes",
            "consumes",
            "stream_binding",
            "resolves_to",
            "reads_table",
            "writes_table",
            "defines_table",
        ):
            result.add("topics")
    return result
