"""Bounded Spring expression handling and approved Git-only configuration imports."""

import hashlib
import re
from pathlib import PurePosixPath


def matches(selector, profile):
    """Accept alternatives of conjunctions only when separate groups are explicit."""
    if not profile or len(selector) > 512:
        return False
    active = set(profile.split(","))

    def group(text, depth=0):
        text = text.strip()
        if depth > 12 or not text:
            raise ValueError
        level = start = 0
        parts = []
        op = None
        for i, char in enumerate(text):
            if char == "(":
                level += 1
            elif char == ")":
                level -= 1
                if level < 0:
                    raise ValueError
            elif level == 0 and char in "&|":
                if op and op != char:
                    raise ValueError
                op = char
                parts.append(text[start:i])
                start = i + 1
        if level:
            raise ValueError
        if op:
            flags = [group(part, depth + 1) for part in [*parts, text[start:]]]
            return all(flags) if op == "&" else any(flags)
        if text.startswith("!"):
            return not group(text[1:], depth + 1)
        if text.startswith("(") and text.endswith(")"):
            return group(text[1:-1], depth + 1)
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", text):
            raise ValueError
        return text in active

    try:
        flags = [group(part) for part in selector.split(",")]
        return any(flags)
    except ValueError:
        return False


def approved(paths, profile, git_mode, skip):
    """Allow only explicitly named siblings of application.properties."""
    from contextvoyage.extractors import supported

    if not git_mode or not profile or len(paths) > 64:
        raise ValueError("Spring imports require Git mode, an explicit profile and at most 64 paths")
    parents = set()
    for path in paths:
        file = PurePosixPath(path)
        if (
            not re.fullmatch(r"(?:[\w.-]+/)*[\w-]+\.properties", path)
            or str(file) != path
            or ".." in file.parts
            or skip.intersection(file.parts)
            or supported(path)
            or file.parent in parents
        ):
            raise ValueError("Use one unindexed sibling properties file per directory")
        parents.add(file.parent)
    return hashlib.sha256("\n".join(sorted(paths)).encode()).hexdigest()


def load(db, root, paths, profile):
    """Read only pinned regular blobs. Never add imported bodies to text search."""
    from contextvoyage import engine, git_sources
    from contextvoyage.extractors import properties

    heads = dict(db.execute("SELECT prefix,head FROM revisions"))
    changed = 0
    for path in paths:
        prefix = "" if "" in heads else path.partition("/")[0] + "/"
        if prefix not in heads:
            raise ValueError("Import outside pinned checkout")
        repo = root / prefix
        name = path[len(prefix) :]
        importer = str(PurePosixPath(name).with_name("application.properties"))

        def read(relative, repo=repo, revision=heads[prefix]):
            entry = git_sources.git(repo, "--literal-pathspecs", "ls-tree", "-lz", revision, "--", relative)
            fields = entry.partition(b"\t")[0].split()
            if len(fields) != 4 or fields[0] not in (b"100644", b"100755") or int(fields[3]) > 262144:
                raise ValueError("Expected a regular pinned properties file under 256 KiB")
            return git_sources.git(repo, "cat-file", "blob", fields[2].decode())

        source = read(importer).decode()
        imports = [
            line.strip() for line in source.splitlines() if re.match(r"\s*spring\.config\.import\b", line)
        ]
        if (
            len(imports) != 1
            or not re.fullmatch(
                r"spring\.config\.import\s*=\s*(?:optional:)?" + re.escape(PurePosixPath(name).name),
                imports[0],
            )
            or re.search(r"(?m)^\s*(?:spring\.config\.activate|#---|!---)", source)
            or not db.execute(
                "SELECT 1 FROM files WHERE path=? AND error IS NULL", (prefix + importer,)
            ).fetchone()
        ):
            raise ValueError("Expected a single matching spring.config.import")
        data = read(name)
        digest = hashlib.sha256(data).hexdigest()
        if db.execute("SELECT digest FROM files WHERE path=?", (path,)).fetchone() == (digest,):
            continue
        text = data.decode()
        if re.search(r"(?m)^\s*(?:spring\.config\.|spring\.profiles|#---|!---)", text):
            raise ValueError("Nested imports and conditional imports are unsupported")
        facts = list(properties(path, text, profile))
        engine.clear(db, path)
        db.execute("INSERT INTO files VALUES(?,?,NULL)", (path, digest))
        db.executemany("INSERT INTO spring_settings VALUES(?,?,?,?,?)", ((path, *row) for row in facts))
        changed += 1
    return changed
