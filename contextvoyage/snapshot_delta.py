"""Create and restore block deltas between trusted, closed ContextVoyage Git indexes."""

import argparse
import hashlib
import json
import os
import sqlite3
import struct
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine, views

BLOCK = 4096
HEADER = struct.Struct(">8s32s32sQ")
MAGIC = b"DVDELTA1"
POSITION = struct.Struct(">Q")


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.digest()


def standalone(path):
    if any(os.path.lexists(str(path) + s) for s in ("-wal", "-shm", "-journal")):
        raise ValueError("Expected a closed snapshot without sidecars")


def validate(path):
    standalone(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular snapshot")
    with path.open("rb") as source:
        header = source.read(20)
        if header[:16] != b"SQLite format 3\0" or header[18:] != b"\x01\x01":
            raise ValueError("Expected a rollback-journal SQLite snapshot")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        engine.require_current_index(db)
        views.verify(db, dict(db.execute("SELECT prefix,head FROM revisions")))
        if not db.execute("SELECT value FROM metadata WHERE key='generation' AND length(value)>0").fetchone():
            raise ValueError("Missing index generation")
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Snapshot integrity check failed")


@contextmanager
def publish(target):
    """Hard-link only a completed private file. Never replace a serving generation."""
    standalone(target)
    if os.path.lexists(target):
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "candidate"
        staged.touch(mode=0o600, exist_ok=False)
        yield staged
        standalone(target)
        os.link(staged, target)


def create(base, head, delta):
    for path in (base, head):
        validate(path)
    before, after = fingerprint(base), fingerprint(head)
    size = head.stat().st_size
    changed = 0
    with publish(delta) as staged:
        with base.open("rb") as old, head.open("rb") as new, staged.open("wb") as out:
            out.write(HEADER.pack(MAGIC, before, after, size))
            for position in range(0, size, BLOCK):
                data = new.read(BLOCK)
                if data != old.read(BLOCK):
                    out.write(POSITION.pack(position))
                    out.write(data)
                    changed += 1
            out.flush()
            os.fsync(out.fileno())
        for path, digest in ((base, before), (head, after)):
            standalone(path)
            if fingerprint(path) != digest:
                raise ValueError("Snapshot changed during capture")
    return {
        "base_sha256": before.hex(),
        "head_sha256": after.hex(),
        "head_bytes": size,
        "changed_blocks": changed,
        "delta_bytes": delta.stat().st_size,
    }


def restore(base, delta, target, expected):
    validate(base)
    if delta.is_symlink() or not delta.is_file():
        raise ValueError("Expected a regular delta file")
    with delta.open("rb") as stream, publish(target) as staged:
        raw = stream.read(HEADER.size)
        if len(raw) != HEADER.size:
            raise ValueError("Truncated delta")
        magic, before, after, size = HEADER.unpack(raw)
        if magic != MAGIC or after.hex() != expected or fingerprint(base) != before:
            raise ValueError("Snapshot mismatch")
        if size < 512 or size > base.stat().st_size + delta.stat().st_size:
            raise ValueError("Invalid snapshot length")
        with base.open("rb") as old, staged.open("wb") as out:
            offset = stream.read(POSITION.size)
            for position in range(0, size, BLOCK):
                count = min(BLOCK, size - position)
                data = old.read(count)
                if offset:
                    if len(offset) != POSITION.size:
                        raise ValueError("Truncated block offset")
                    start = POSITION.unpack(offset)[0]
                    if start < position or start >= size or start % BLOCK:
                        raise ValueError("Invalid block offset")
                    if start == position:
                        data = stream.read(count)
                        offset = stream.read(POSITION.size)
                if len(data) != count:
                    raise ValueError("Missing block data")
                out.write(data)
            if offset:
                raise ValueError("Trailing delta data")
            out.flush()
            os.fsync(out.fileno())
        standalone(base)
        if fingerprint(staged) != after:
            raise ValueError("Restored digest mismatch")
        validate(staged)
    return {"head_sha256": after.hex(), "head_bytes": size}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create")
    apply = commands.add_parser("restore")
    for cmd, names in ((make, ("base", "head", "delta")), (apply, ("base", "delta", "output"))):
        for name in names:
            cmd.add_argument(name, type=Path)
    apply.add_argument("--expected", required=True, help="Head SHA-256 from a separate trusted record")
    args = parser.parse_args()
    report = (
        create(args.base, args.head, args.delta)
        if args.command == "create"
        else restore(args.base, args.delta, args.output, args.expected)
    )
    print(json.dumps(report, indent=2))
