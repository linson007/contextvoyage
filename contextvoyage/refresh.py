"""Filesystem refresh helpers. Preserve the full linking path unless the delta is proven local."""

import io
import os
import stat
from collections import Counter
from time import perf_counter


def regular_file(directory, name):
    """Describe one entry in the walked directory. Never follow a link."""
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return info if stat.S_ISREG(info.st_mode) else None


def read_source(directory, name):
    """Open relative to the directory walked, rejecting links even after a rename."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Source type changed during indexing. Retry the refresh.")
        # One whole-file read per descriptor. FileIO reads to EOF without
        # allocating an extra buffered reader for every unchanged file.
        with io.FileIO(fd, "rb", closefd=False) as stream:
            data = stream.readall()
            if data is None:
                raise BlockingIOError("Source was not ready to read")
            return data
    finally:
        os.close(fd)


def local_edit(db, path, parsed):
    """A content edit can keep exactly the same set of graph inputs.

    Restrict the shortcut to plain Python functions. A derived row on the
    changed path, an import, contract, error or a coordinate change forces
    the usual recomputation. Compare multisets, including duplicate sites.
    """
    if (
        not path.endswith(".py")
        or parsed.error
        or parsed.settings
        or parsed.records
        or not parsed.ports
        or any(role != "definition" for _, role, _, _ in parsed.ports)
        or any(
            rel not in {"calls", "flows_to", "call_flows_to", "returns_to"} for _, rel, _, _ in parsed.edges
        )
    ):
        return False
    ports = db.execute("SELECT symbol,role,node,line FROM bindings WHERE path=?", (path,))
    if Counter(ports) != Counter(parsed.ports):
        return False
    edges = db.execute("SELECT src,rel,dst,line FROM edges WHERE path=?", (path,))
    return Counter(edges) == Counter(parsed.edges)


class Metrics:
    """Optional timings for one transaction. Do not log paths, terms or source."""

    def __init__(self):
        self.start = perf_counter()
        self.durations = Counter()

    def add(self, phase, start):
        self.durations[phase] += perf_counter() - start

    def report(self):
        elapsed = perf_counter() - self.start
        values = {key: round(value * 1000, 3) for key, value in self.durations.items()}
        values["total"] = round(elapsed * 1000, 3)
        return values
