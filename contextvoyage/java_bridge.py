"""Join javac method nodes to the tree-sitter scopes inside them.

The tree-sitter pass records HTTP, messaging and table facts on a scope such as
`java:<file>.Repo.fetch.response`. The javac pass records the call graph on methods named
`java:<file>.Repo.fetch`, with a parameter list only when the method is overloaded.
Without a link, impact stops at the first class that makes a call.

For each tree-sitter scope inside a production Java method this adds

    java:<file>.Repo.fetch(...)  --java_calls-->  java:<file>.Repo.fetch.response

so the javac method becomes a caller of the scope and impact climbs the call graph.
A scope joins only when exactly one javac method matches, and for
overloads only when the call line lies inside one method's line span and every call
site javac recorded for that overload lies inside the same span.
"""

import re
from collections import defaultdict

TEST_SOURCE = re.compile(
    r"(?:^|/)(?:src/(?:test|integrationTest|intTest|functionalTest|it|testFixtures)|test)/"
)
SIGNATURE = re.compile(r"\(.*\)$")
# Facts tree-sitter attaches to a scope. Each is a dependency of the enclosing method.
SCOPE_RELATIONS = (
    "(rel GLOB 'calls_*' OR rel IN ('http_client','publishes','consumes','reads_table','writes_table'))"
)


def base(node):
    return SIGNATURE.sub("", node)


def resolve(db):
    """Recreate the bridge edges and return resolution counts."""
    from contextvoyage.engine import store_edge

    # A bridge row remembers its edge: bindings(path, symbol=scope, role, node=method, line).
    for path, scope, method, line in db.execute(
        "SELECT path,symbol,node,line FROM bindings WHERE role='java_bridge'"
    ).fetchall():
        db.execute(
            "DELETE FROM edges WHERE path=? AND src=? AND rel='java_calls' AND dst=? AND line=?",
            (path, method, scope, line),
        )
    db.execute("DELETE FROM bindings WHERE role='java_bridge'")

    methods = defaultdict(lambda: defaultdict(list))
    for path, src, dst, line in db.execute(
        "SELECT path,src,dst,line FROM edges WHERE rel IN ('java_calls','java_overrides') AND src LIKE 'java:%'"
    ):
        methods[path][src].append(line)
        # A leaf may call only external APIs. Its incoming call still names the method,
        # but a caller's line cannot disambiguate an overloaded declaration.
        if dst.startswith("java:") and not SIGNATURE.search(dst):
            file, marker, _ = dst[5:].rpartition(".java.")
            if marker:
                methods[file + ".java"].setdefault(dst, [])
    counts = {"scopes": 0, "bridged": 0, "ambiguous": 0, "no_javac": 0}
    if not methods:
        return counts
    spans = defaultdict(list)
    for path, start, end, name in db.execute(
        "SELECT path,start,end,name FROM regions WHERE kind='method' AND path LIKE '%.java'"
    ):
        spans[path].append((start, end, name))

    wanted = set()
    for path, scope, line in db.execute(
        f"SELECT DISTINCT path,src,line FROM edges WHERE {SCOPE_RELATIONS} AND src LIKE 'java:%' AND path LIKE '%.java'"
    ).fetchall():
        if TEST_SOURCE.search("/" + path):
            continue
        counts["scopes"] += 1
        known = methods.get(path)
        if not known:
            counts["no_javac"] += 1
            continue
        matches = [m for m in known if scope == base(m) or scope.startswith(base(m) + ".")]
        if not matches:
            counts["no_javac"] += 1
            continue
        longest = max(len(base(m)) for m in matches)
        matches = [m for m in matches if len(base(m)) == longest]
        if len(matches) > 1 or SIGNATURE.search(matches[0]):
            name = base(matches[0]).rpartition(".")[2]
            inside = [(a, b) for a, b, n in spans[path] if n == name and a <= line <= b]
            matches = (
                [m for m in matches if all(inside[0][0] <= n <= inside[0][1] for n in known[m])]
                if len(inside) == 1
                else []
            )
        if len(matches) != 1:
            counts["ambiguous"] += 1
            continue
        method = matches[0]
        if method != scope:
            wanted.add((path, method, scope, line))
    for path, method, scope, line in sorted(wanted):
        store_edge(db, path, method, "java_calls", scope, line)
        db.execute("INSERT INTO bindings VALUES(?,?,?,?,?)", (path, scope, "java_bridge", method, line))
        counts["bridged"] += 1
    return counts
