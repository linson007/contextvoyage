"""Build the public command tree without opening a workspace or running commands."""

import argparse
from pathlib import Path

from contextvoyage import __version__, engine, enterprise, graph, onboarding, org_cli, ticket

HELP = """Offline dependency discovery. Source files are parsed, never imported.

Get started
  sample          Create disposable Commerce checkouts
  init            Choose the folders and assistants to connect
  doctor          Check index health, analysis and client setup
  explore         Ask a question and verify the cited evidence
  review          Review Git edits or selected files privately
  refresh         Update a saved index after changes
  index_status    Inspect indexed scope and parse errors
  connect         Configure assistant skills and MCP profiles
  web             Open the local dashboard

Try a lookup after init
  contextvoyage explore --workspace NAME_OR_PATH "Who calls checkout?"
  contextvoyage COMMAND --help    Show arguments and options

Workspaces and servers
  workspaces  worktrees  index  serve  upgrade (update)
  MCP profiles for serve    --explore  --review-tools  --compact  Full (default)

Reviews and planning
  compare  ticket  team-review  review_change  check_policy  suggest_tests
  plan_business_change  simulate_proposal  simulate_change  investigate_change

Code and evidence
  contextvoyage_explore (explore)  search_code  list_files  list_symbols
  locate_code  file_at  code_slice  get_evidence  find_symbol  references
  symbol_occurrences  file_history  workspace_report  discover  package_usage

Dependencies and impact
  query  dependency_map  impact_summary  python_impact  field_impact
  find_path  expand_node  explore_dependencies  explain_dependency  inspect_flow
  list_services  list_batches  database_schema  reconcile

Incidents and providers
  diagnose_incident  start_investigation  next_investigation_step
  trace_failure_cause  evaluate_hypothesis  explain_root_cause
  provider_status  provider_evidence

Administration
  org  enterprise  enterprise-review
"""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="contextvoyage",
        usage="%(prog)s [GLOBAL OPTIONS] COMMAND [ARGS]",
        description=HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--db", type=Path)
    parser.add_argument(
        "--organization",
        dest="directory",
        type=Path,
        help="Overlay a trusted organization directory on graph reads",
    )
    parser.add_argument("--views", type=Path, help="Trusted local snapshot catalog")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--view", help="Named revision set for a read or stdio session")
    selection.add_argument("--trace-service", help="Select deployed version for incident tools")
    parser.add_argument(
        "--allow", action="append", help="Restrict reads to a top-level directory (repeatable)"
    )
    actions = parser.add_subparsers(
        prog=parser.prog, required=True, dest="action", metavar="COMMAND", help=argparse.SUPPRESS
    )

    onboarding.register(actions)
    org_cli.register(actions)
    enterprise.register(actions)
    ticket.register(actions, onboarding.workspace_options)
    for name, description in (
        ("team-review", "Draft a private change review from indexed files"),
        ("enterprise-review", "Compare a synchronized graph with expected repository revisions"),
    ):
        command = actions.add_parser(name, help=description, description=description)
        onboarding.workspace_options(command, read=True)
        command.add_argument("paths", nargs="+", help="One to 100 indexed paths")
        command.add_argument("--json", action="store_true", help="Print structured data instead of Markdown")
        if name == "team-review":
            command.add_argument(
                "--baseline", type=Path, help="Compare a scoped portal baseline with local commits"
            )
        if name == "enterprise-review":
            command.add_argument(
                "--expect", required=True, type=Path, help="Operator revision manifest (JSON)"
            )
    register_index(actions)
    register_queries(actions)
    register_server(actions)
    return parser


def register_index(actions):
    indexing = actions.add_parser("index", description="Build or refresh a standalone SQLite index.")
    indexing.add_argument("root", type=Path)
    indexing.add_argument(
        "--timings",
        action="store_true",
        help="Include file scan, extraction, link and commit timings in milliseconds",
    )
    indexing.add_argument("--include", action="append", default=[], help="Re-enable a skipped directory name")
    indexing.add_argument(
        "--exclude", action="append", default=[], help="Skip this directory name (repeatable)"
    )
    indexing.add_argument(
        "--fast", action="store_true", help="Trust unchanged filesystem metadata for non-compiler inputs"
    )
    indexing.add_argument("--go", action="store_true", help="Resolve Go packages with go/types")
    indexing.add_argument(
        "--kotlin", action="store_true", help="Compile trusted standalone Kotlin/JVM sources for direct calls"
    )
    indexing.add_argument(
        "--java-modules", action="store_true", help="Run javac separately per src/<set>/java tree"
    )
    indexing.add_argument(
        "--java-group",
        action="append",
        default=[],
        help="Compile comma-separated src/<set>/java roots together (repeatable, implies --java-modules)",
    )
    indexing.add_argument(
        "--java-classpath", type=Path, help="Trusted JAR lock file by source set (implies --java-modules)"
    )
    engine.add_compiler_scope(indexing)
    indexing.add_argument("--java", action="store_true", help="Resolve local methods with javac")
    indexing.add_argument("--semantic", action="store_true", help="Embed local capability labels")
    indexing.add_argument(
        "--typescript", action="store_true", help="Resolve calls with the TypeScript compiler"
    )
    indexing.add_argument(
        "--spring-import", action="append", default=[], help="Approved Git sibling properties path"
    )
    indexing.add_argument("--spring-profile", help="Ordered active profiles, e.g. qa,east")
    indexing.add_argument(
        "--spring-properties", type=Path, help="Private JSON of explicit Spring condition inputs for Java"
    )
    indexing.add_argument(
        "--spring-factories", type=Path, help="Private, source-pinned Spring factory inventory for Java"
    )
    indexing.add_argument(
        "--spring-closed-world",
        action="store_true",
        help="Model a complete Java source context and explicit switches, with no external beans",
    )
    indexing.add_argument("--springdoc", type=Path, help="Revision-bound generated OpenAPI bundle")
    indexing.add_argument("--scip-manifest", type=Path, help="Revision-bound CI compiler exports for --git")
    indexing.add_argument(
        "--region-chunks", action="store_true", help="Align retained chunks to named source regions"
    )
    indexing.add_argument("--code", action="store_true", help="Retain searchable source chunks in SQLite")
    indexing.add_argument(
        "--revision", action="append", default=[], help="Pin [checkout=]full_SHA for every Git checkout"
    )
    indexing.add_argument(
        "--require-clone", action="store_true", help="Require copy-on-write storage with --base"
    )
    indexing.add_argument("--base", type=Path, help="Seed a new Git index from a private base snapshot")
    indexing.add_argument("--git", action="store_true", help="Index committed HEAD snapshots only")


def register_queries(actions):
    for tool in graph.TOOLS:
        action = actions.add_parser(
            "query" if tool["name"] == "analyze_impact" else tool["name"],
            aliases=["explore"] if tool["name"] == "contextvoyage_explore" else [],
            help=tool["description"],
            description=tool["description"],
        )
        onboarding.workspace_options(action, read=True)
        if tool["name"] == "contextvoyage_explore":
            action.add_argument(
                "--brief",
                action="store_true",
                default=argparse.SUPPRESS,
                help="Print compact JSON with path:line citations and a shared file_digests map",
            )
        schema = tool["inputSchema"]
        for key, spec in schema["properties"].items():
            if tool["name"] == "review_change" and key == "paths":
                action.add_argument("paths", nargs="*")
                continue
            flag = key if key in schema["required"] else "--" + key
            action.add_argument(
                flag,
                action="append" if spec["type"] == "array" and flag != key else "store",
                nargs="+" if spec["type"] == "array" and flag == key else None,
                type=int if spec["type"] == "integer" else str,
                default=argparse.SUPPRESS,
                choices=spec.get("enum"),
            )


def register_server(actions):
    serve = actions.add_parser(
        "serve",
        description=f"Run a read-only MCP server over stdio. Defaults to Full ({len(graph.TOOLS)} tools). "
        "Plain connect also uses Full. New setup with connect --both defaults to Explore. "
        "Profiles limit the menu. Gateway grants control access.",
    )
    profiles = serve.add_mutually_exclusive_group()
    profiles.add_argument(
        "--explore", action="store_true", help="Offer only contextvoyage_explore for coding agents"
    )
    profiles.add_argument(
        "--review-tools", action="store_true", help=f"Offer {len(graph.REVIEW_TOOLS)} change review tools"
    )
    profiles.add_argument(
        "--compact",
        action="store_true",
        help=f"Offer {len(graph.COMPACT)} core MCP tools in this stdio session",
    )
    onboarding.workspace_options(serve, read=True)
