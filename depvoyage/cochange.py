"""Conservative cross-checkout leads from visible, retained Git metadata only."""

import re
from collections import defaultdict

TICKET = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]{1,14}-[1-9][0-9]{0,9}(?![\w-])")
WINDOW = 7 * 86400
MAX_ROWS = 50000


def related(db, path, limit):
    result = {"status": "requires_multi_repo_git_code", "matches": [], "truncated": False}
    prefixes = {p for (p,) in db.execute("SELECT prefix FROM revisions WHERE prefix!=''")}
    source = path.partition("/")[0] + "/"
    if source not in prefixes or len(prefixes) < 2:
        return result
    # Never use main.history or the unscoped checkout metadata. Require current
    # paths on both sides and discard shared commits (forks and worktrees).
    rows = db.execute(
        """SELECT h.path,commit_id,at,subject FROM history h
        JOIN files USING(path) WHERE subject IS NOT NULL LIMIT ?""",
        (MAX_ROWS + 1,),
    ).fetchall()
    if len(rows) > MAX_ROWS:
        result.update(status="history_limit", truncated=True)
        return result
    if not rows:
        return result
    commits = defaultdict(list)
    for name, commit, at, subject in rows:
        prefix = name.partition("/")[0] + "/"
        if prefix in prefixes:
            commits[commit].append((prefix, name, at, subject))
    local = defaultdict(list)
    remote = defaultdict(list)
    for commit, group in commits.items():
        if len(group) > 20 or len({r[0] for r in group}) != 1:
            continue
        prefix, _, at, subject = group[0]
        keys = set(TICKET.findall(subject))
        if len(keys) != 1:
            continue
        key = keys.pop()
        if prefix == source:
            if any(name == path for _, name, _, _ in group):
                local[key].append((commit, at))
        else:
            remote[key].extend((name, commit, at) for _, name, _, _ in group)
    matches = defaultdict(dict)
    for key, sources in local.items():
        for name, commit, at in remote[key]:
            for origin, when in sources:
                delta = abs(when - at)
                if delta <= WINDOW:
                    pair = (delta, origin, commit)
                    previous = matches[name].get(key)
                    if not previous or pair < previous:
                        matches[name][key] = pair
    ranked = sorted(
        (name for name, pairs in matches.items() if len(pairs) >= 2),
        key=lambda name: (-len(matches[name]), name),
    )
    result.update(
        status="ok",
        truncated=len(ranked) > limit,
        scope="Shared issue keys within seven days. Historical correlation only. Subjects are untrusted.",
    )
    for name in ranked[:limit]:
        pairs = matches[name]
        result["matches"].append(
            dict(
                path=name,
                distinct_issues=len(pairs),
                examples=[
                    dict(issue=key, seconds_apart=delta, commit=origin, other_commit=commit)
                    for key, (delta, origin, commit) in sorted(pairs.items())[:3]
                ],
            )
        )
    return result
