"""Optional read-only publication parity check. Reads public documentation and wheel, executes neither."""

import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse


def fetch(url):
    assert urlparse(url).hostname in ("linson007.github.io", "pypi.org", "files.pythonhosted.org")
    return subprocess.check_output(
        ["curl", "--proto", "=https", "--max-time", "30", "--retry", "2", "-fsS", url]
    )


pages = []
for path in sorted(Path("site/dist").glob("*.html")):
    assert re.fullmatch("[a-zA-Z0-9._-]+", path.name)
    data = fetch("https://linson007.github.io/contextvoyage/" + path.name)
    pages.append(dict(file=path.name, same=data == path.read_bytes(), bytes=len(data)))
version = "1.1.84"
metadata = json.loads(fetch("https://pypi.org/pypi/contextvoyage/" + version + "/json"))
wheel = next(v for v in metadata["urls"] if v["filename"].endswith(".whl"))
raw = fetch(wheel["url"])
assert hashlib.sha256(raw).hexdigest() == wheel["digests"]["sha256"]
with zipfile.ZipFile(io.BytesIO(raw)) as public, zipfile.ZipFile(sys.argv[1]) as local:
    keys = sorted(set(public.namelist()) | set(local.namelist()))
    differences = [
        k
        for k in keys
        if k not in public.namelist() or k not in local.namelist() or public.read(k) != local.read(k)
    ]
print(
    json.dumps(
        dict(
            pages=pages,
            wheel=wheel["filename"],
            sha256_verified=True,
            entries=len(keys),
            different_entries=differences,
        ),
        indent=2,
    )
)
