"""Private workspace scope. Never derive an expected inventory from disk discovery."""

import json
from collections import Counter

from contextvoyage.test_selection import CODE

LANGUAGES = {
    ".py": "Python",
    ".java": "Java",
    ".kt": "Kotlin",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".jsx": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
}

LIMIT = 100


def checkouts(metadata):
    trees = json.loads(metadata.get("worktrees", "{}"))
    if trees:
        return sorted(item["active"] for item in trees.values() if item.get("active"))
    return sorted(json.loads(metadata.get("checkout_stats", "{}")) or {})


def measure(db, repositories=None):
    """Count supported inputs per active checkout, including failed source files."""
    from contextvoyage import analysis_health

    if repositories is None:
        repositories = checkouts(
            dict(db.execute("SELECT key,value FROM metadata WHERE key IN ('worktrees','checkout_stats')"))
        )
    roots = set(repositories)

    def checkout(path):
        directory = path.rpartition("/")[0]
        while directory:
            if directory in roots:
                return directory
            directory = directory.rpartition("/")[0]
        return "."

    counts = Counter()
    failed = 0
    populated = set()
    source = set()
    for path, error in db.execute("SELECT path,error IS NOT NULL FROM files WHERE path NOT GLOB '@*'"):
        root = checkout(path)
        populated.add(root)
        if path.endswith(CODE):
            source.add(root)
            counts[LANGUAGES["." + path.rsplit(".", 1)[1]]] += 1
            failed += error
    other = (roots & populated) - source
    contracts = other & {checkout(p) for (p,) in analysis_health.contract_paths(db)} if other else set()
    return dict(
        languages=dict(sorted(counts.items())),
        code_files=sum(counts.values()),
        failed=failed,
        source_repositories=sorted(source & roots)[:LIMIT],
        no_indexed_inputs=sorted(roots - populated)[:LIMIT],
        metadata_only=sorted(other - contracts)[:LIMIT],
        contract_only=sorted(contracts)[:LIMIT],
    )


def scope(db, metadata=None):
    """Describe the last saved local selection, never a server's unrestricted metadata."""
    if db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='permitted'").fetchone():
        return None
    if metadata is None:
        metadata = dict(
            db.execute(
                """SELECT key,value FROM metadata WHERE key IN
                ('mode','source_inventory','folder_selection','worktrees','checkout_stats','compilers',
                 'refreshed_at','full_refresh','skipped')"""
            )
        )
    if metadata.get("mode") != "filesystem":
        return None
    selection = json.loads(metadata.get("folder_selection", "{}"))
    repositories = checkouts(metadata)
    folders = sorted(selection.get("only", []))
    expected = selection.get("team_expected", folders) if "team_hosts" in selection else None
    missing = sorted(set(expected) - set(repositories)) if expected is not None else None
    # Older local indexes can report coverage without rewriting the database.
    sources = json.loads(metadata.get("source_inventory", "{}"))
    if "metadata_only" not in sources:
        sources = measure(db, repositories)
    skipped = json.loads(metadata.get("skipped", "{}"))
    extensions = skipped.get("unsupported_files_by_extension", {})
    most_common = sorted(extensions, key=lambda ext: (-extensions[ext], ext))[:8]
    return dict(
        **sources,
        index_readable=True,
        repositories=repositories[:LIMIT],
        repository_count=len(repositories),
        folders=folders[:LIMIT],
        expected=expected[:LIMIT] if expected is not None else None,
        missing=missing[:LIMIT] if missing is not None else None,
        truncated=max(len(folders), len(repositories), len(expected or [])) > LIMIT,
        unsupported_extensions={ext: extensions[ext] for ext in most_common},
        compilers=[LANGUAGES.get(s, s) for s in json.loads(metadata.get("compilers", "[]"))],
        refreshed_at=metadata.get("refreshed_at"),
        full_refresh=metadata.get("full_refresh", metadata.get("refreshed_at")),
    )


def describe(info, quote=repr):
    """Shared language for init, doctor and Markdown drafts."""

    def names(items):
        return ", ".join(quote(name) for name in items)

    names_of_repos = names(info["repositories"]) or "no Git checkouts recorded"
    yield f"Selected repositories ({info['repository_count']}) · {names_of_repos}"
    if info["folders"] and info["folders"] != info["repositories"]:
        yield "Selected folders · " + names(info["folders"])
    if info["truncated"]:
        yield f"Showing at most {LIMIT} names per list."
    if info["expected"] is None:
        yield "Wider coverage unknown. Check the selection against the repositories you expect."
    elif info["missing"]:
        yield "Configured checkouts absent from the index at last refresh · " + names(info["missing"])
        yield "Check the workspace selection and rerun contextvoyage init --team-config with the intended file."
    else:
        yield "All configured team checkouts were present at the last refresh."
    if info.get("no_indexed_inputs"):
        yield (
            "No indexed files · " + names(info["no_indexed_inputs"]) + " · check empty or unsupported inputs"
        )
    if info.get("metadata_only"):
        yield "Metadata only · " + names(info["metadata_only"]) + " · check skipped inputs and refresh"
    if info.get("contract_only"):
        yield "Contract only · " + names(info["contract_only"])
    if info["code_files"]:
        languages = ", ".join(f"{name} ({count})" for name, count in info["languages"].items())
        yield f"Supported source files at last refresh · {info['code_files']} · {languages} · {info['failed']} parse errors"
    else:
        yield "No supported source files. Check skipped extensions and use contextvoyage init to select a supported project."
    yield "Compilers · " + (", ".join(info["compilers"]) or "none enabled")
    yield "Last refresh · " + (info["refreshed_at"] or "unknown")
    if info["refreshed_at"] != info["full_refresh"]:
        yield "Last full refresh · " + (info["full_refresh"] or "unknown")
