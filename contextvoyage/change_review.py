"""Advisory path reviews shared by the CLI and read-only agent tools."""

import hashlib
import json
import os
import sqlite3
import stat
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import evidence, review_service, route_changes


def proposal(db, requirement, conditions=(), capability=None, remove=None):
    from contextvoyage import graph

    if not requirement:
        if conditions or capability or remove:
            raise ValueError(
                "Provide a business requirement for conditions, a capability or a proposed removal."
            )
        return None
    return graph.run(
        db,
        "plan_business_change",
        requirement=requirement,
        conditions=list(conditions) if isinstance(conditions, tuple) else conditions,
        mode="native",
        **({"capability": capability} if capability is not None else {}),
        **({"remove": remove} if remove is not None else {}),
    )


def review_change(
    db, paths=None, requirement=None, conditions=(), remove=None, analysis_mode=None, capability=None
):
    """Use only the caller's visible snapshot. The agent cannot select a checkout or revision."""
    from contextvoyage import change_report, graph

    if paths == [] or (not paths and not requirement):
        raise ValueError("Choose indexed paths or a business requirement.")
    plan = proposal(db, requirement, conditions, capability, remove)
    derived = paths is None
    if derived:
        paths = sorted(
            {
                row["path"]
                for row in plan["evidence"]
                if row["relation"] in ("handles", "publishes", "defines_operation", "declares_field")
            }
        )
    if derived and len(paths) > 100:
        plan["truncated"] = True
        paths = paths[:100]
    if paths:
        result = dict(change_report.build(db, paths))
    else:
        # No manufactured source paths when a requirement has no implementation.
        from contextvoyage.impact import from_paths

        impact = from_paths(db, [], suggest=True)
        impact.update(unknown_paths=[], changed_services=[], changed_owners=[])
        result = dict(
            product="Team",
            advisory=True,
            paths=[],
            impact=impact,
            publication=None,
            skipped=graph.skipped_inputs(db),
            removed_contracts=[],
            gaps=["no_mapped_implementation"],
        )
        from contextvoyage import workspace_coverage

        if local_scope := workspace_coverage.scope(db):
            result["workspace_coverage"] = local_scope
    result.update(
        mode="indexed",
        analysis_mode=analysis_mode or ("proposed" if requirement else "before"),
        derived_paths=derived,
    )
    if result["analysis_mode"] == "compare" and "comparison_baseline" not in result:
        review_service.compare_saved(db, result)
    review_service.enrich(db, result, tuple(conditions))
    attach_policy(db, result, plan)
    return result


def attach_policy(db, result, plan):
    if plan:
        if plan["truncated"] or len(plan["evidence"]) > 50:
            result["gaps"].append("mapping_evidence_truncated")
        result["mapping_evidence"] = [
            {k: f[k] for k in ("path", "line", "digest", "source", "relation", "target", "quality") if k in f}
            for f in plan["evidence"][:50]
        ]
        result["policy"] = {
            key: plan[key]
            for key in (
                "requirement",
                "intent",
                "conditions",
                "assessment",
                "actions",
                "alternatives",
                "truncated",
            )
        }
        if "removal" in plan:
            result["removal"] = plan["removal"]
            result["gaps"].extend("removal_" + gap for gap in plan["removal"]["gaps"])
        checks = []
        for item in plan["external_systems"]:
            proofs = []
            for indices in item["citations"].values():
                for index in indices:
                    fact = plan["evidence"][index]
                    proofs.append({k: fact[k] for k in ("path", "line", "digest", "relation")})
            checks.append(
                dict(
                    evidence=proofs,
                    **{key: item[key] for key in ("endpoint", "status", "reason", "rules", "owners")},
                )
            )
        result["policy"]["checks"] = checks
        if plan["assessment"] != "review_required":
            result["gaps"].append("policy_" + plan["assessment"])
    if "consumer_comparison" not in result:
        review_service.attach_comparison(db, result)
    result["summary"] = review_service.decision(result)
    result["next_steps"] = next_steps(result)


def next_steps(report):
    report["warning_actions"] = review_service.guidance(report["gaps"])
    steps = []
    if report.get("removed_contracts") or report.get("changes"):
        steps.append("Check removed or modified contracts against prior callers and verify possible moves.")
    if report["gaps"]:
        steps.extend(row["action"] for row in report["warning_actions"])
    if any(report["summary"].get("selected_consumers", {}).values()):
        steps.append("Verify consumers already included in this change against both revisions.")
    if report["summary"]["services"]:
        steps.append("Verify the cited caller lines and confirm compatibility with the affected owners.")
    elif not any(report["summary"].get("selected_consumers", {}).values()):
        steps.append("Check for omitted repositories and runtime callers even when no services were found.")
    if not report.get("policy"):
        steps.append("Supply a business requirement to check declared partner policies.")
    steps.append("Run the relevant tests separately. No tests were executed.")
    return steps


def register(actions, workspace_options):
    cmd = actions.add_parser(
        "review", help="Review Git edits or selected files without changing the saved index"
    )
    workspace_options(cmd)
    cmd.set_defaults(project_command=True)
    cmd.add_argument(
        "--mode",
        choices=["before", "proposed", "compare"],
        default="compare",
        help="Analyze the Git base, proposed files, or both",
    )
    cmd.add_argument("--root", type=Path)
    cmd.add_argument("--repo", help="Limit Git changes to one active checkout")
    cmd.add_argument("--base", help="Local branch or full commit instead of HEAD")
    cmd.add_argument(
        "--published-evidence", type=Path, help="Compare a scoped portal download offline in compare mode"
    )
    cmd.add_argument(
        "--evidence-sha256", help="Expected SHA-256 shown separately by the authenticated portal"
    )
    cmd.add_argument(
        "--live-topics",
        type=Path,
        metavar="CONFIG",
        help="Check all changed Python topic sites against an authorized HTTPS release (compare mode)",
    )
    cmd.add_argument("--staged", action="store_true", help="Use staged Git blobs and omit unstaged edits")
    cmd.add_argument("--file", action="append", help="Workspace-relative path to inspect (repeatable)")
    cmd.add_argument("--requirement", help="Evaluate declared policies for this business requirement")
    cmd.add_argument("--capability", help="Confirm an exact visible capability: node for --requirement")
    cmd.add_argument(
        "--remove",
        help="Preview removal of a route, topic or field in the selected result with --requirement",
    )
    cmd.add_argument("--conditions", action="append", default=[])
    cmd.add_argument(
        "--explain", action="store_true", help="Include evidence relationships and analysis scope"
    )
    cmd.add_argument("--json", action="store_true", help="Print the structured report")


def git_bytes(directory, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    return subprocess.check_output(
        ["git", "-C", str(directory), "--literal-pathspecs", "-c", "core.fsmonitor=false", *args],
        env=env,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )


def tracked(directory, path, commit=None):
    args = ("ls-tree", "-z", commit) if commit else ("ls-files", "--stage", "-z")
    records = git_bytes(directory, *args, "--", path).split(b"\0")[:-1]
    if not records:
        return None
    if len(records) != 1:
        raise ValueError("Resolve conflicts and choose individual files before review.")
    head, filename = records[0].split(b"\t", 1)
    mode, middle, last = head.split()
    if filename.decode() != path or not mode.startswith(b"100") or (not commit and last != b"0"):
        raise ValueError("Choose regular Git files without merge conflicts.")
    return git_bytes(directory, "cat-file", "blob", (last if commit else middle).decode())


def working_file(root, path):
    from contextlib import ExitStack

    parts = path.split("/")
    try:
        with ExitStack() as stack:
            parent = None
            for part in (root, *parts[:-1]):
                parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                stack.callback(os.close, parent)
            if not stat.S_ISREG(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False).st_mode):
                raise ValueError("Choose regular files only.")
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError("File changed during review.")
                return stream.read()
    except FileNotFoundError:
        return None


def select(db, root, args, *, report_exclusions=False, bases=None):
    from contextvoyage import engine, folders, worktrees

    scope = folders.saved(db) or {}
    only = folders.selected(root, scope)
    skip = engine.SKIP.union(scope.get("exclude", ()))
    groups = worktrees.load(db)
    if bases is not None and (groups.keys() != bases.keys() or any(not g["active"] for g in groups.values())):
        raise ValueError("Match every active checkout to one published commit in the live topic settings.")
    members = {Path(p) for g in groups.values() for p in g["members"]}
    requested = set(args.file or ())
    if any(
        not p or Path(p).is_absolute() or any(c in ("", ".", "..") for c in p.split("/")) for p in requested
    ):
        raise ValueError("Choose workspace-relative file paths.")
    if args.base and not args.repo and len(groups) > 1:
        raise ValueError("Select --repo for a base comparison in a multi-checkout workspace.")
    selections, revisions, skipped = {}, {}, []
    for name, group in groups.items():
        if not group["active"] or args.repo and args.repo != name:
            continue
        active = Path(group["active"])
        directory = root / active
        if directory.resolve() != directory or not directory.is_relative_to(root):
            raise ValueError("Checkout changed. Refresh the workspace.")
        identity, status = worktrees.describe(directory)
        if identity != group["id"]:
            raise ValueError("Checkout changed. Refresh the workspace.")
        if requested and not any(Path(p).is_relative_to(active) for p in requested):
            continue
        if not status["commit"]:
            raise ValueError("Review requires a Git commit. Select a committed checkout with --repo.")
        ref = worktrees.revision(directory, bases[name] if bases is not None else args.base or "HEAD")
        revisions[name] = ref
        if requested:
            names = [str(Path(p).relative_to(active)) for p in requested if Path(p).is_relative_to(active)]
        else:
            opts = ["--cached"] if args.staged else []
            raw = git_bytes(
                directory,
                "diff",
                "--name-only",
                "--no-renames",
                "--no-ext-diff",
                "--no-textconv",
                "-z",
                *opts,
                ref,
                "--",
            )
            if not args.staged:
                raw += git_bytes(directory, "ls-files", "-z", "--others", "--exclude-standard")
            names = [n.decode() for n in raw.split(b"\0") if n]
        for filename in names:
            path = active / filename
            if (
                any(p in members and p != active and p.is_relative_to(active) for p in (path, *path.parents))
                or (only is not None and (path.parts[0] if len(path.parts) > 1 else ".") not in only)
                or skip.intersection(path.parts[:-1])
            ):
                # Keep excluded names out of reports. A live overlay still
                # needs to know when it cannot replace the whole Git delta.
                if report_exclusions:
                    skipped.append("")
                continue
            if not engine.supported(str(path)):
                skipped.append(str(path))
                continue
            selections[str(path)] = directory, filename, ref
    if requested - selections.keys():
        raise ValueError("One or more files are unsupported or outside the selected active checkouts.")
    if not revisions:
        raise ValueError("Choose an active Git checkout. For indexed files use team-review.")
    if len(selections) > 100:
        raise ValueError("More than 100 changed files. Narrow the review with --repo or --file.")
    return selections, revisions, sorted(skipped)


def apply(db, paths, root, side):
    from contextvoyage import engine, change_evidence, java_routes

    overlay = {}
    for path, (directory, filename, ref) in paths.items():
        if side == "working":
            data = working_file(root, path)
        else:
            data = tracked(directory, filename, ref if side == "base" else None)
        if path.endswith(".java"):
            overlay[path] = data
        if data is None:
            engine.clear(db, path)
        else:
            engine.store_file(db, path, data, hashlib.sha256(data).hexdigest())
    if overlay:
        java_routes.refresh(db, root, overlay=overlay)
    for _, resolve in engine.RESOLVERS:
        resolve(db)
    db.execute("INSERT OR REPLACE INTO metadata VALUES('generation',?)", (change_evidence.generation(),))


def local(source, root, args, *, published=None, live=None):
    from contextvoyage import graph, review

    paths, revisions, skipped = select(source, root, args, bases=live.bases if live else None)
    mode = "staged" if args.staged else "working"
    if not paths:
        from contextvoyage import workspace_coverage

        if live:
            raise ValueError("No supported Git changes to compare with live topics.")
        if published:
            raise ValueError("Select the original published path with --file to compare offline.")
        info = evidence.snapshot(source, {})
        info["baseline"] = revisions
        info["limitations"].append("unsupported_paths" if skipped else "no_changed_paths")
        return dict(
            mode=mode,
            analysis_mode=args.mode,
            paths=[],
            snapshot_info=info,
            workspace_coverage=workspace_coverage.scope(source),
            skipped_paths=skipped,
            base_revisions=revisions,
            advisory=True,
        )
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(Path(tmp) / "review.sqlite")) as db:
        source.backup(db)
        db.execute("DROP TABLE IF EXISTS previous_contracts")
        db.execute("DROP TABLE IF EXISTS review_baseline")
        apply(db, paths, root, "base")

        def files():
            return {
                p: r
                for p in paths
                if (r := db.execute("SELECT digest,error FROM files WHERE path=?", (p,)).fetchone())
            }

        base = files()
        if live:
            from contextvoyage import live_topics

            live.prior = live_topics.sites(db, paths)
        previous = {p: review.facts(db, p) for p in base}
        prior_routes = route_changes.snapshot(db, paths)[0] if args.mode == "compare" else {}
        routes = (
            review.unique_routes(db, base)
            if args.mode == "compare"
            and any(rel == "handles" for facts in previous.values() for _, rel, _ in facts)
            else {}
        )
        prior_policies = (
            review_service.mapped_policies(db, sorted(base), args.conditions or ())
            if args.mode == "compare"
            else []
        )
        before = (
            graph.run(db, "impact_summary", paths=sorted(base), limit=200)
            if base and args.mode == "compare"
            else None
        )
        if args.mode != "before":
            apply(db, paths, root, mode)
        head = files()
        if live:
            live.current = live_topics.sites(db, paths)
        if set(paths) - base.keys() - head.keys() and args.mode != "before":
            raise ValueError("Selected path missing on both sides. Check the filename and review mode.")
        result = graph.run(
            db,
            "review_change",
            paths=sorted(paths),
            **({"remove": args.remove} if args.remove else {}),
            **({"capability": args.capability} if getattr(args, "capability", None) is not None else {}),
            **(dict(requirement=args.requirement, conditions=args.conditions) if args.requirement else {}),
        )
        changes = []
        for path in sorted(paths):
            if args.mode != "compare":
                continue
            if (base.get(path) or head[path])[1] or (head.get(path) or base[path])[1]:
                continue
            changes.extend(
                review_service.differences(
                    db,
                    path,
                    previous.get(path, {}),
                    review.facts(db, path),
                    base.get(path, (None,))[0],
                    head.get(path, (None,))[0],
                )
            )
        moves = review.reconcile_routes(routes, db, changes)
        if args.mode == "compare":
            effective, gaps = route_changes.compare(
                prior_routes, route_changes.snapshot(db, paths)[0], changes
            )
            result["effective_routes"] = effective
            result["gaps"].extend(gaps)
        for item in changes:
            if item["category"] in ("removed_publisher", "removed_export") and before:
                item["consumers"] = [
                    e
                    for e in before["own_service_evidence"]
                    + [f for g in before["groups"] for f in g["evidence"]]
                    if e["relation"] in ("consumes", "reads_artifact", "reads_resource", "declared_import")
                    and e["target"] == item["target"]
                ]
        result["scope_note"] = (
            "Selected Git files were parsed without compiler enrichment. JAX-RS constants may also use digest-checked Java files in the same folder. Other files and compiler settings reflect the saved index."
        )
        result["impact"]["analysis"]["working_tree"] = (
            "unchecked"
            if args.mode == "before"
            else "selected_files_checked"
            if mode == "working"
            else "staged_only"
        )
        result.update(
            mode=mode,
            base_revisions=revisions,
            analysis_mode=args.mode,
            before=before if args.mode == "compare" else None,
            changes=changes,
            route_moves=moves,
            skipped_paths=skipped,
            deleted_paths=sorted(base.keys() - head.keys()),
            added_paths=sorted(head.keys() - base.keys()),
        )
        if result["impact"]["analysis"]["enabled_compilers"]:
            result["gaps"].append("selected_files_without_compiler")
        if result["before"]:
            before["snapshot_info"]["baseline"] = revisions
            for policy in prior_policies:
                if policy not in result["related_policies"]:
                    result["related_policies"].append(dict(policy, side="base"))
            result["gaps"].extend("base_" + gap for gap in before["analysis"]["warnings"])
            if before["next_offset"] is not None:
                result["gaps"].append("more_base_services")
        if skipped:
            result["gaps"].append("unsupported_paths")
        review_service.attach_comparison(db, result, (before or {}) if args.mode == "compare" else None)
        review_service.check_callers(db, root, result)
        if published:
            from contextvoyage import published_review

            published_review.attach(result, source, base, *published)
        if live:
            live.attach(source, result, base, head)
        for info in (result["snapshot_info"], result["impact"]["snapshot_info"]):
            info.update(
                baseline=revisions,
                working_tree=result["impact"]["analysis"]["working_tree"],
                limitations=list(
                    dict.fromkeys(info["limitations"] + result["gaps"] + ["selected_git_overlay"])
                ),
            )
        result["summary"] = review_service.decision(result)
        result["next_steps"] = next_steps(result)
        return result


def render(result, explain):
    from contextvoyage.change_report import markdown, code, names

    lines = [
        "# Local change review",
        "",
        "Input · "
        + result["analysis_mode"]
        + " · "
        + ("Git base" if result["analysis_mode"] == "before" else result["mode"] + " files"),
        "Other files use the last workspace index. Verify their freshness before acting.",
    ]
    for repo, rev in result["base_revisions"].items():
        lines.append(f"- {code(repo)} · {code(rev)}")
    if result["skipped_paths"]:
        lines.append("Unsupported files omitted · " + names(result["skipped_paths"][:20]))
    if not result["paths"]:
        from contextvoyage import workspace_coverage

        if local_scope := result.get("workspace_coverage"):
            lines.extend(workspace_coverage.describe(local_scope, code))
        return "\n".join(lines + ["No supported changes selected."])
    summary = result["summary"]
    policy = f"{len(summary['blockers'])} blockers" if summary["policy_checked"] else "Policy not checked"
    lines.extend(
        [
            "",
            f"**{summary['state']}** · {summary['paths']} selected files · {summary['services']} other services · {summary['teams']} teams · {policy} · {len(summary['tests'])} suggested tests · {len(summary['gaps'])} coverage flags",
        ]
    )
    if summary["partial"]:
        lines.append("Evidence is incomplete. Verify coverage before interpreting missing callers.")
    if comparison := result.get("published_comparison"):
        from contextvoyage import published_review

        lines.extend(published_review.markdown(comparison))
    if comparison := result.get("live_topics"):
        from contextvoyage import live_topics

        lines.extend(live_topics.markdown(comparison))
    for label, values in (
        ("BLOCKED", summary["blockers"]),
        ("UNKNOWN", summary["unknowns"]),
        ("UNKNOWN", summary["gaps"]),
    ):
        lines.extend(f"- {label} · {code(value)}" for value in values)
    for item in result["related_policies"]:
        lines.append(
            f"- REVIEW · {code(item['capability'])} · {code(item['applicability'])} · missing conditions {names(item.get('missing_conditions', []))} · check conditions at {code(item['path'])} line {item['line']}"
        )
    for item in result["mapping_suggestions"]:
        lines.append(
            f"- Verify a capability mapping for {code(item['target'])} at {code(item['path'])} line {item['line']}."
        )
    for item in result["test_commands"]:
        lines.append(
            f"- Inspect the test configuration in {code(item['path'])} before running {code(item['command'])} in {code(item['directory'])}."
        )
    if result["analysis_mode"] == "compare":
        lines.extend(["", "## Contract changes", ""])
    for move in result.get("route_moves", []):
        lines.append(
            f"- Moved {code(move['route'])} from {code(move['before'])} to {code(move['after'])} line {move['line']}."
        )
    for item in result["changes"]:
        lines.append(
            f"- {item['category'].replace('_', ' ')} · {code(item['target'])} · {item['side']} {code(item['path'] + ':' + str(item['line']))}"
        )
        if item.get("consumers"):
            lines.append("  - Removed event publication. Verify these sampled subscribers before merging.")
            lines.extend(f"    - {code(f['path'])} line {f['line']}" for f in item["consumers"])
    if (
        result["analysis_mode"] == "compare"
        and not result["changes"]
        and not result.get("route_moves")
        and not result["gaps"]
    ):
        lines.append("No supported contract differences detected. Check coverage and unknown files.")
    before = result["before"]
    if before:
        lines.extend(["", "## Callers on the base revision", ""])
        if before["own_service_evidence"]:
            lines.append("Within changed services")
            for fact in before["own_service_evidence"]:
                location = fact["path"] + ":" + str(fact["line"])
                lines.append(f"- {code(location)} · {code(fact['relation'])}")
            lines.append("")
        for group in before["groups"]:
            if group["citations"]["sampled"]:
                lines.append(f"Sampled callers · {group['citations']['omitted']} citations omitted.")
            lines.append(f"- {code(group['service'])} · {names(group['owners'])}")
            for fact in group["evidence"]:
                lines.append(f"  - {code(fact['path'] + ':' + str(fact['line']))} · {code(fact['relation'])}")
        if (
            not before["groups"]
            and result["summary"].get("previous_consumers") == 0
            and not summary["selected_consumers"]["previous"]
        ):
            lines.append("No linked callers in the selected base files.")
    if result.get("removal"):
        preview = result["removal"]
        lines.extend(["", "## Proposed removal", code(preview["node"]), preview["status"], preview["scope"]])
        for kind, label in (("providers", "Declaration"), ("required_by", "Required by")):
            for fact in preview[kind]:
                lines.append(f"- {label} · {code(fact['path'] + ':' + str(fact['line']))}")
        for fact in preview["impact"]["own_service_evidence"]:
            lines.append("- Local evidence · " + code(fact["path"] + ":" + str(fact["line"])))
        for group in preview["impact"]["groups"]:
            lines.append(f"- Review with {code(group['service'])} · {names(group['owners'])}")
            for fact in group["evidence"]:
                lines.append("  - " + code(fact["path"] + ":" + str(fact["line"])))
    lines.extend(
        [
            "",
            markdown(result, scope_note=result["scope_note"]),
            "",
            "## Next steps",
            "",
            *("- " + s for s in result["next_steps"]),
        ]
    )
    if explain:
        lines.extend(["", "## Why these services appear", ""])
        for group in result["impact"]["groups"]:
            for fact in group["evidence"]:
                lines.append(
                    f"- {code(fact['source'])} → {code(fact['relation'])} → {code(fact['target'])} · {fact['provenance']}"
                )
        lines.append(result["impact"]["scope"])
    return "\n".join(lines)


def command(workspace, key, root, args):
    from contextvoyage import engine, jobs

    if not key:
        raise ValueError("Run contextvoyage init before review.")
    if (args.conditions or args.remove or args.capability is not None) and not args.requirement:
        raise ValueError("Supply --requirement with --conditions, --capability or --remove.")
    published = None
    if args.published_evidence is not None or args.evidence_sha256 is not None:
        if not (args.mode == "compare" and args.published_evidence and args.evidence_sha256):
            raise ValueError("Use --published-evidence and --evidence-sha256 together with --mode compare.")
        published = args.published_evidence, args.evidence_sha256
    live = None
    if args.live_topics is not None:
        from contextvoyage import live_topics
        from contextvoyage.published_review import REVISION

        if args.mode != "compare" or published or args.file or args.repo:
            raise ValueError(
                "Use --live-topics with all Git changes and --mode compare. "
                "Omit --file, --repo and offline evidence options."
            )
        if args.base is not None and not REVISION.fullmatch(args.base):
            raise ValueError("For a committed proposal use the full published Git revision as --base.")
        live = live_topics.Comparison(args.live_topics, root, args)
    path = workspace.home / (key + ".sqlite")
    try:
        with (
            jobs.acquire(workspace.home, root),
            closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db,
        ):
            engine.require_current_index(db)
            result = local(db, root, args, published=published, live=live)
    except subprocess.SubprocessError as exc:
        raise ValueError("Cannot read Git inputs. Check the baseline and resolve conflicts.") from exc
    print(json.dumps(result, indent=2) if args.json else render(result, args.explain))
