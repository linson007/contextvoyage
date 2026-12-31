"""Reconcile authenticated branch transitions with signed commit ancestry.

A publication is evidence for a commit, never an assertion about the current
remote ref. Work only with bounded, repository-local information. Unknown
ordering remains visible until a further proof or operator verification.
"""

import json

MAX_HISTORY = 64
MAX_BRANCHES = 32


def load(run, repository):
    row = run("SELECT state FROM hub_branch_heads WHERE repository=?", (repository,)).fetchone()
    if row:
        return json.loads(row[0])
    return {"parents": [], "refs": {}}


def save(run, name, state, published):
    run(
        """INSERT INTO hub_branch_heads VALUES(?,?) ON CONFLICT(repository)
           DO UPDATE SET state=excluded.state""",
        (name, json.dumps(state, sort_keys=True)),
    )
    # Keep an advisory row in the old table so a reader being rolled back
    # cannot silently lose the stale flag. The branch state is authoritative.
    pending = summary(state, published)[1]
    if pending:
        run(
            """INSERT INTO hub_pending VALUES(?,?,?) ON CONFLICT(repository) DO UPDATE SET
               revision=excluded.revision,seen_at=excluded.seen_at""",
            (name, pending["revision"] or "", pending["seen_at"]),
        )
    else:
        run("DELETE FROM hub_pending WHERE repository=?", (name,))
    return "pending" if pending else "current"


def track(state, provider, branch, published):
    key = provider + ":" + branch
    refs = state["refs"]
    if key not in refs:
        if len(refs) >= MAX_BRANCHES:
            raise ValueError("Too many tracked branches. Check repository mappings.")
        refs[key] = dict(
            provider=provider,
            branch=branch,
            anchor=published,
            targets=[],
            transitions=[],
            deliveries=[],
            blocked=False,
        )
    return refs[key]


def observe(ref, revision, before, forced, delivery, now):
    if delivery in ref["deliveries"]:
        return
    ref["deliveries"] = [*ref["deliveries"], delivery][-MAX_HISTORY:]
    ref["seen_at"] = now
    if forced:
        ref["blocked"] = True
    if revision not in ref["targets"]:
        if len(ref["targets"]) >= MAX_HISTORY:
            ref["blocked"] = True
            return
        ref["targets"].append(revision)
    if before and before != revision and not forced:
        edge = [before, revision]
        if edge not in ref["transitions"]:
            if len(ref["transitions"]) >= MAX_HISTORY:
                ref["blocked"] = True
            else:
                ref["transitions"].append(edge)


def reconcile(ref, revision, now):
    # An operator-verified ref can intentionally move backwards. Old delivery
    # IDs stay recorded so a retry cannot undo the correction.
    ref.update(anchor=revision, targets=[revision], transitions=[], blocked=False, seen_at=now)


def ancestors(revision, predecessors):
    found = set()
    stack = list(predecessors.get(revision, ()))
    while stack:
        item = stack.pop()
        if item not in found:
            found.add(item)
            stack.extend(predecessors.get(item, ()))
    return found


def resolution(ref, signed):
    predecessors = {head: set(parents) for head, parents in signed}
    for parent, head in ref["transitions"]:
        predecessors.setdefault(head, set()).add(parent)

    targets = set(ref["targets"])
    previous = {head: ancestors(head, predecessors) for head in targets}
    tips = targets.difference(*previous.values())
    candidates = sorted(tips or targets)
    head = candidates[0] if len(candidates) == 1 else None
    uncertain = (
        ref["blocked"]
        or not head
        or head in previous[head]
        or (ref["anchor"] != head and ref["anchor"] not in previous[head])
    )
    return dict(
        provider=ref["provider"],
        branch=ref["branch"],
        revision=head,
        uncertain=bool(uncertain),
        candidates=candidates,
        seen_at=ref["seen_at"],
    )


def summary(state, published):
    heads = [resolution(ref, state["parents"]) for _, ref in sorted(state["refs"].items())]
    behind = [r for r in heads if r["uncertain"] or r["revision"] != published]
    if not behind:
        return heads, None
    candidates = sorted({sha for r in behind for sha in r["candidates"]})
    return heads, dict(
        revision=candidates[0] if len(candidates) == 1 else None,
        candidates=candidates,
        uncertain=any(r["uncertain"] for r in behind),
        seen_at=max(r["seen_at"] for r in behind),
    )


def remember(run, header):
    state = load(run, header["repository"])
    parents = state["parents"]
    revision = header["revision"]
    if not any(sha == revision for sha, _ in parents):
        parents.append([revision, header["parents"]])
        del parents[:-MAX_HISTORY]
    return state


def preferred(state):
    """Only a single agreed, verified ref may break a timestamp tie."""
    heads = [resolution(ref, state["parents"]) for ref in state["refs"].values()]
    revisions = {r["revision"] for r in heads}
    if len(revisions) == 1 and not any(r["uncertain"] for r in heads):
        return revisions.pop()
    return None


def publication(run, state, name, published):
    for ref in state["refs"].values():
        result = resolution(ref, state["parents"])
        if not result["uncertain"] and result["revision"] == published:
            reconcile(ref, published, ref["seen_at"])
    save(run, name, state, published)
