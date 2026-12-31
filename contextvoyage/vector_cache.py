"""Optional, bounded exact ranking for read-only gateway snapshots."""

import os
import sys
import threading
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar

from contextvoyage import semantic

_active = ContextVar("vector_cache", default=None)
SQL = """SELECT path,start,digest,vector FROM chunks JOIN files USING(path)
       WHERE vector IS NOT NULL"""


class Cache:
    def __init__(self, limit):
        self.limit = limit
        self.size = 0
        self.entries = OrderedDict()
        self.lock = threading.Lock()
        self.build_lock = threading.Lock()
        self.oversized = OrderedDict()

    @contextmanager
    def use(self, db):
        state = _active.set((self, db))
        try:
            yield
        finally:
            _active.reset(state)

    def matrix(self, db, width):
        from contextvoyage.evidence import token

        generation = token(db)
        if not generation:
            return None
        key = (db.execute("PRAGMA database_list").fetchone()[2], generation, semantic.REVISION, width)

        def lookup():
            with self.lock:
                if key in self.entries:
                    self.entries.move_to_end(key)
                    return self.entries[key][0]
                if key in self.oversized:
                    self.oversized.move_to_end(key)
                    return None
                return missing

        missing = object()
        entry = lookup()
        if entry is not missing:
            return entry
        # Bound simultaneous allocations without blocking hits for other grants.
        with self.build_lock:
            entry = lookup()
            if entry is not missing:
                return entry
            np, _, _ = semantic.model()
            keys = []
            data = bytearray()
            size = 0
            # Same ordering as heapq.nlargest on (score, (path, start, digest)).
            for path, line, digest, blob in db.execute(SQL + " ORDER BY path DESC,start DESC,digest DESC"):
                if len(blob) != 4 * width:
                    raise ValueError("Incompatible semantic vector. Rebuild the index with --semantic.")
                # Adjacent chunks of one file share immutable path and digest strings.
                # Keep sharing local to this authorized matrix, never a process-wide pool.
                if keys and keys[-1][0] == path and keys[-1][2] == digest:
                    path, _, digest = keys[-1]
                else:
                    size += sys.getsizeof(path) + sys.getsizeof(digest)
                row = path, line, digest
                size += len(blob) + sys.getsizeof(row) + sys.getsizeof(line) + 16
                if size > self.limit:
                    with self.lock:
                        self.oversized[key] = None
                        if len(self.oversized) > 256:
                            self.oversized.popitem(last=False)
                    return None
                keys.append(row)
                data.extend(blob)
            if not keys:
                return None
            matrix = np.frombuffer(data, dtype="<f4").reshape(len(keys), width)
            matrix.setflags(write=False)
            with self.lock:
                while self.size + size > self.limit:
                    self.size -= self.entries.popitem(last=False)[1][1]
                self.entries[key] = ((keys, matrix), size)
                self.size += size
            return keys, matrix


def top(db, query, count):
    """Return None to use the streaming path for disabled or oversized snapshots."""
    state = _active.get()
    if state is None or state[1] is not db or not db.in_transaction:
        return None
    entry = state[0].matrix(db, len(query))
    if entry is None:
        return None
    keys, matrix = entry
    np, _, _ = semantic.model()
    scores = np.einsum("ij,j->i", matrix, query)
    return [(float(scores[i]), keys[i]) for i in np.argsort(-scores, kind="stable")[:count]]


def configured():
    mib = int(os.environ.get("CONTEXTVOYAGE_VECTOR_CACHE_MIB", "0"))
    if not 0 <= mib <= 4096:
        raise ValueError("Expected a vector cache size between 0 and 4096 MiB")
    return Cache(mib * 1024 * 1024) if mib else None
