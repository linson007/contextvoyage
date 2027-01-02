"""CLI-only advisory comparison. Never send private selection, arguments or hashes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import subprocess
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from contextvoyage import change_review, json_util, topic_projection as protocol, worktrees
from contextvoyage.published_review import REPOSITORY, REVISION, instant, label, relative

REQUEST = b'{"jsonrpc":"2.0","method":"topic_snapshot","params":{}}'
OPEN_ERRORS = (OSError, ValueError, OverflowError, RecursionError, TypeError, HTTPException)
LIMIT = 65536


class Unavailable(Exception):
    """Reason codes are local constants, never exceptions or messages from the peer."""


def check(ok, reason):
    if not ok:
        raise Unavailable(reason)


def private(path, root):
    from contextvoyage.gateway import check_file

    if not path.is_absolute() or path.is_symlink() or path.resolve(strict=True).is_relative_to(root):
        raise ValueError
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        check_file(os.fstat(stream.fileno()), private=True)
        raw = stream.read(LIMIT + 1)
    if not raw or len(raw) > LIMIT:
        raise ValueError
    return raw.decode("utf-8")


def read_settings(path, root):
    """No repository settings, discovered URLs, bearer arguments or redirects."""
    try:
        data = json.loads(private(path, root), object_pairs_hook=json_util.unique)
        required = {"origin", "token_file", "version", "environment", "repositories", "checkouts"}
        if not isinstance(data, dict) or not required <= data.keys() <= required | {"ca_file", "bases"}:
            raise ValueError
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?", label(data["origin"])):
            raise ValueError
        if type(data["version"]) is not int or data["version"] < 1:
            raise ValueError
        label(data["environment"], empty=True)
        repos = data["repositories"]
        checks = data["checkouts"]
        if (
            not isinstance(repos, list)
            or not repos
            or len(repos) != len(set(repos))
            or any(not REPOSITORY.fullmatch(n) for n in repos)
            or not isinstance(checks, dict)
            or not checks
            or not checks.keys() <= set(repos)
        ):
            raise ValueError
        for branch in checks.values():
            label(branch)
        if "bases" in data:
            bases = data["bases"]
            if (
                not isinstance(bases, dict)
                or bases.keys() != checks.keys()
                or any(not REVISION.fullmatch(rev) for rev in bases.values())
            ):
                raise ValueError
        if "ca_file" in data:
            data["ca_pem"] = private(Path(data["ca_file"]), root)
        token = private(Path(data["token_file"]), root).strip()
        if not re.fullmatch(r"[A-Za-z0-9._~-]+", token):
            raise ValueError
        return data, token
    except OPEN_ERRORS:
        raise ValueError(
            "Check the live topic settings, server address, token and permissions. "
            "Use absolute, owner-only files outside the workspace."
        ) from None


def request(settings, token):
    origin = settings["origin"]
    context = ssl.create_default_context(cadata=settings.get("ca_pem"))
    with closing(HTTPSConnection(urlsplit(origin).netloc, timeout=5, context=context)) as client:
        client.request(
            "POST",
            "/review/api",
            REQUEST,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Origin": origin,
            },
        )
        response = client.getresponse()
        check(
            response.status == 200 and response.getheader("Content-Type", "") == "application/json",
            "access_or_snapshot_unavailable",
        )
        raw = response.read(protocol.MAX_BYTES + 1)
        check(len(raw) <= protocol.MAX_BYTES, "limit")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=json_util.unique)
    protocol.validate(data, datetime.now(timezone.utc))
    check(
        data["version"] == settings["version"]
        and data["environment"] == settings["environment"]
        and set(data["repositories"]) == set(settings["repositories"]),
        "release_or_grant_changed",
    )
    return data


def same_snapshot(first, second, now):
    """A no-op hub sync advances both clocks but leaves the authorized data intact."""
    # Never extend a result's lifetime, even if a sync advanced between reads.
    protocol.validate(first, now)
    protocol.validate(second, now)
    earlier = instant(first["synced"])
    later = instant(second["synced"])
    return (
        later >= earlier
        and later - earlier == instant(second["valid_until"]) - instant(first["valid_until"])
        and dict(first, synced=second["synced"], valid_until=second["valid_until"]) == second
    )


def sites(db, paths):
    """Read the exact selected files from each temporary review state."""
    rows = []
    for path in paths:
        rows.extend(
            db.execute(
                """SELECT DISTINCT path,line,rel,dst,digest FROM edges JOIN files USING(path)
            WHERE path=? AND rel IN ('publishes','consumes') LIMIT ?""",
                (path, protocol.MAX_SITES + 1),
            )
        )
        if len(rows) > protocol.MAX_SITES:
            break
    return rows


def coordinates(data, paths, prior, current):
    generation = data["generation"]
    names = {}

    def local(rows):
        result = []
        for path, line, role, target, digest in rows:
            check(target.startswith("topic:") and target[6:].strip(), "unresolved_topic")
            key = protocol.tag(generation, target)
            names[key] = target
            result.append(dict(path=path, line=line, relation=role, tag=key, digest=digest))
        return result

    def ordered(rows):
        return sorted(rows, key=lambda r: (r["path"], r["line"], r["relation"], r["tag"]))

    before = data["sites"]
    old = local(prior)
    added = local(current)
    check(names, "no_topic_sites")
    check(ordered(old) == ordered([r for r in before if r["path"] in paths]), "base_sites_differ")
    after = [r for r in before if r["path"] not in paths] + added
    check(max(len(after), len(old), len(added)) <= protocol.MAX_SITES, "limit")

    def summarize(rows, proposal):
        # A changed file replaces all its old sites. Do not resurrect
        # removed publishers or count subscriptions as active links on their own.
        publishers = Counter(r["tag"] for r in rows if r["relation"] == "publishes")
        check(all(publishers[k] <= 1 for k in names), "ambiguous_publisher")
        items = []
        for row in ordered(rows):
            if row["tag"] not in names:
                continue
            site = row.copy()
            key = site.pop("tag")
            site["topic"] = names[key]
            site["origin"] = "local" if proposal and row["path"] in paths else "published"
            if site["relation"] == "consumes":
                site["linked"] = publishers[key] == 1
            items.append(site)
        return dict(sites=items, linked_subscribers=sum(bool(row.get("linked")) for row in items))

    return dict(previous=summarize(before, False), proposed=summarize(after, True))


class Comparison:
    def __init__(self, config, root, args):
        self.path = config
        self.root = root
        self.args = args
        self.settings, self.token = read_settings(config, root)
        self.bases = self.settings.get("bases")
        if self.bases is not None and args.base is not None:
            raise ValueError("Choose either --base or the bases in the live topic settings.")

    def check_checkout(self, source, paths, heads):
        groups = worktrees.load(source)
        checks = self.settings["checkouts"]
        check(groups.keys() == checks.keys() == heads.keys(), "ambiguous_checkout")
        for name, group in groups.items():
            identity, status = worktrees.describe(self.root / name)
            check(
                identity == group["id"]
                and group["active"] == name
                and set(group["members"]) == {name}
                and status["primary"]
                and status["branch"] == checks[name] == group["members"][name]["branch"]
                and status["commit"] == group["members"][name]["commit"],
                "checkout_moved",
            )
            if self.args.base or self.bases is not None:
                expected = self.bases[name] if self.bases is not None else self.args.base
                check(heads[name] == expected, "different_base")
                try:
                    change_review.git_bytes(
                        self.root / name, "merge-base", "--is-ancestor", heads[name], status["commit"]
                    )
                except subprocess.CalledProcessError:
                    raise Unavailable("diverged_checkout") from None
            else:
                check(heads[name] == status["commit"], "checkout_moved")
        for path, (folder, filename, ref) in paths.items():
            repo = relative(path, checks).partition("/")[0]
            check(
                path.endswith(".py")
                and folder == self.root / repo
                and path == repo + "/" + filename
                and ref == heads[repo],
                "unsupported_selection",
            )

    def compare(self, source, result, base, head):
        def selection():
            return change_review.select(
                source, self.root, self.args, report_exclusions=True, bases=self.bases
            )

        paths, heads, skipped = selection()
        check(not skipped and not result["skipped_paths"], "unsupported_selection")
        check(set(paths) == set(result["paths"]) and heads == result["base_revisions"], "selection_changed")
        check(not any(error for _, error in [*base.values(), *head.values()]), "parse_error")
        self.check_checkout(source, paths, heads)
        start = time.monotonic()
        first = request(self.settings, self.token)
        check(all(first["repositories"][k]["revision"] == rev for k, rev in heads.items()), "different_base")
        for site in first["sites"]:
            if site["path"] in paths:
                check(base.get(site["path"]) == (site["digest"], None), "base_file_changed")
        comparison = coordinates(first, paths, self.prior, self.current)
        check(read_settings(self.path, self.root) == (self.settings, self.token), "access_changed")
        second = request(self.settings, self.token)
        check(read_settings(self.path, self.root) == (self.settings, self.token), "access_changed")
        check(selection() == (paths, heads, skipped), "selection_changed")
        self.check_checkout(source, paths, heads)
        for path, (folder, filename, _) in paths.items():
            raw = (
                change_review.tracked(folder, filename)
                if self.args.staged
                else change_review.working_file(self.root, path)
            )
            digest = hashlib.sha256(raw).hexdigest() if raw is not None else None
            check(head.get(path, (None,))[0] == digest, "selection_changed")
        now = datetime.now(timezone.utc)
        check(same_snapshot(first, second, now), "snapshot_changed")
        check(time.monotonic() - start <= 30, "expired")
        return dict(
            status="compared",
            advisory=True,
            scope="visible_indexed_topic_sites",
            mode=result["mode"],
            origin=self.settings["origin"],
            local_heads={
                name: group["members"][name]["commit"] for name, group in worktrees.load(source).items()
            },
            branches=self.settings["checkouts"],
            checked_at=now.isoformat(),
            deleted=result["deleted_paths"],
            **{
                k: first[k]
                for k in ("repositories", "generation", "environment", "version", "synced", "valid_until")
            },
            **comparison,
        )

    def attach(self, source, result, base, head):
        try:
            result["live_topics"] = self.compare(source, result, base, head)
            return
        except Unavailable as exc:
            reason = str(exc)
        except (*OPEN_ERRORS, subprocess.SubprocessError, KeyError):
            reason = "access_or_snapshot_unavailable"
        result["live_topics"] = dict(status="local_only", reason=reason)
        result["gaps"].append("live_topics_unavailable")


def markdown(data):
    from contextvoyage.pr_report import code

    yield ""
    yield "## Shared release and local topic changes"
    yield ""
    if data["status"] != "compared":
        yield f"Local only · {code(data['reason'])}. Check access, release pins and the active checkout."
        return
    yield f"Advisory · visible indexed topics only · {code(data['origin'])} · policy {data['version']}"
    yield f"Checked {code(data['checked_at'])} · generation {code(data['generation'])}"
    for name, pin in data["repositories"].items():
        yield f"- {code(name)} · {code(pin['revision'])} · publication {code(pin['publication'])}"
    for name, head in data["local_heads"].items():
        yield f"- Local {code(name)} · {code(data['branches'][name])} · {code(head)}"
    for key, title in (("previous", "Published"), ("proposed", "With selected " + data["mode"] + " files")):
        side = data[key]
        yield ""
        yield f"**{title}** · {side['linked_subscribers']} linked subscriber sites"
        for row in side["sites"]:
            role = row["relation"] if row.get("linked", True) else "subscriber without a visible publisher"
            location = row["path"] + ":" + str(row["line"])
            yield f"- {code(row['topic'])} · {role} · {code(location, 540)} · {row['origin']} · {code(row['digest'])}"
    yield ""
    yield "Check runtime routing and omitted repositories separately. The local review below keeps its own scope."
