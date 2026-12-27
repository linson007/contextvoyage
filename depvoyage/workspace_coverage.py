"""Private workspace scope. Never derive an expected inventory from disk discovery."""

import json
from collections import Counter

from depvoyage.test_selection import CODE

LANGUAGES = {
    ".py": "Python",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".jsx": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
}

LIMIT = 100


def measure(db):
    """Count source inputs at refresh time, including files that failed to parse."""
    counts = Counter()
    failed = 0
    # The extension vocabulary is fixed. Do not pass paths or identifiers into SQL.
    types = " ".join(f"WHEN path GLOB '*{suffix}' THEN '{suffix}'" for suffix in CODE)
    for suffix, count, errors in db.execute(
        f"SELECT CASE {types} END AS suffix, count(*), count(error) FROM files GROUP BY 1"
    ):
        if suffix:
            counts[LANGUAGES[suffix]] += count
            failed += errors
    return dict(languages=dict(sorted(counts.items())), code_files=sum(counts.values()), failed=failed)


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
    trees = json.loads(metadata.get("worktrees", "{}"))
    repositories = sorted(item["active"] for item in trees.values() if item.get("active"))
    if not trees:
        repositories = sorted(json.loads(metadata.get("checkout_stats", "{}")) or {})
    folders = sorted(selection.get("only", []))
    expected = selection.get("team_expected", folders) if "team_hosts" in selection else None
    missing = sorted(set(expected) - set(repositories)) if expected is not None else None
    # Older local indexes can report coverage without rewriting the database.
    sources = json.loads(metadata["source_inventory"]) if "source_inventory" in metadata else measure(db)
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
        yield "Check the workspace selection and rerun depvoyage init --team-config with the intended file."
    else:
        yield "All configured team checkouts were present at the last refresh."
    if info["code_files"]:
        languages = ", ".join(f"{name} ({count})" for name, count in info["languages"].items())
        yield f"Supported source files · {info['code_files']} · {languages} · {info['failed']} parse errors"
    else:
        yield "No supported source files. Check skipped extensions and use depvoyage init to select a supported project."
    yield "Compilers · " + (", ".join(info["compilers"]) or "none enabled")
    yield "Last refresh · " + (info["refreshed_at"] or "unknown")
    if info["refreshed_at"] != info["full_refresh"]:
        yield "Last full refresh · " + (info["full_refresh"] or "unknown")
