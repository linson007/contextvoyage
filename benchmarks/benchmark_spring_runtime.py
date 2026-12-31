"""Run two reviewed Spring Boot applications and compare actual beans with static call evidence."""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from benchmarks import benchmark_enterprise as enterprise
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import __version__, graph, web

PINS = "735f469bb02781bdce466eaf6f8a7a9f61db01b8376dbe99b38f0b77a17d4e49"


def verify(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Runtime input digest mismatch")
    return data


def pins():
    return json.loads(verify(Path(__file__).with_name("runtime_sites.json").read_bytes(), PINS))


def prepare(root, work, name, spec, fetch):
    repo = root / name
    if fetch and not repo.exists():
        enterprise.fetch(root, name, spec)
    enterprise.verify(repo, dict(spec, files={}))
    sources = work / "sources"
    for path, digest in spec["sources"].items():
        target = sources / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(verify((repo / path).read_bytes(), digest))
    jars = work / "lib"
    jars.mkdir()
    cache = root / spec["boot"]
    for coord, digest in spec["jars"].items():
        group, artifact, version = coord.split(":")
        filename = f"{artifact}-{version}.jar"
        saved = cache / filename
        if fetch and not saved.exists():
            cache.mkdir(exist_ok=True)
            url = f"https://repo.maven.apache.org/maven2/{group.replace('.', '/')}/{artifact}/{version}/{filename}"
            with urlopen(url, timeout=60) as stream:
                data = verify(stream.read(16 * 1024 * 1024), digest)
            with saved.open("xb") as out:
                out.write(data)
        (jars / filename).write_bytes(verify(saved.read_bytes(), digest))
    return sources


def observe(work, spec, sources):
    # Use only reviewed sources and jars. No upstream build, processors, shell or inherited Spring settings.
    env = {"HOME": str(work), "PATH": os.environ["PATH"], "LANG": "en_US.UTF-8"}
    if "JAVA_HOME" in os.environ:
        env["JAVA_HOME"] = os.environ["JAVA_HOME"]
    classes = work / "classes"
    classes.mkdir()
    cp = os.pathsep.join(["classes", "lib/*"])
    probe = Path(__file__).resolve().with_name("ContextProbe.java")
    subprocess.run(
        [
            "javac",
            "-proc:none",
            "-parameters",
            "-cp",
            cp,
            "-d",
            "classes",
            str(probe),
            *map(str, sorted(sources.rglob("*.java"))),
        ],
        env=env,
        cwd=work,
        check=True,
        timeout=90,
    )
    args = [arg for _, owner, field, _ in spec["sites"] for arg in (owner, field)]
    output = subprocess.check_output(
        [
            "java",
            "-Duser.home=.",
            "-Djava.io.tmpdir=.",
            "-cp",
            cp,
            "ContextProbe",
            spec["boot"],
            spec["app"],
            *args,
        ],
        env=env,
        cwd=work,
        timeout=90,
        text=True,
    )
    rows = [line.split("\t")[1:] for line in output.splitlines() if line.startswith("PROBE\t")]
    if len(rows) != len(spec["sites"]):
        raise ValueError("Missing runtime observations")
    return {owner: (name, provider) for owner, name, provider in rows}


def measure(work, spec, sources, runtime, dashboard):
    workspace = web.Workspace(work / "home", demo=False)
    groups = sorted({path.split("/java/")[0] + "/java" for path in spec["sources"]})
    key = workspace.add(
        sources, {}, java_modules=True, java_groups=[",".join(groups)] if len(groups) > 1 else []
    )["key"]
    rows = []
    browser = None
    with closing(sqlite3.connect(work / "home" / (key + ".sqlite"))) as db:
        if graph.index_status(db)["parse_errors"]:
            raise ValueError("Source errors")
        for caller, owner, field, lines in spec["sites"]:
            name, provider = runtime[owner]
            (path,) = [p for p in spec["sources"] if p.endswith("/" + caller + ".java")]
            (declaration,) = [
                p for p in spec["sources"] if p.endswith("/" + provider.replace(".", "/") + ".java")
            ]
            for n in lines:
                edges = db.execute(
                    """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                    WHERE rel='java_calls' AND path=? AND line=?""",
                    (path, n),
                ).fetchall()
                fact = graph.fact(db, edges[0], {}) if len(edges) == 1 else {}
                info = fact.get("spring_injection", {})
                site = info.get("provider", {})
                match = (
                    info.get("status") == "matched"
                    and info["bean"] == name
                    and site.get("path") == declaration
                    and site.get("digest") == spec["sources"][declaration]
                )
                rows.append(
                    dict(
                        owner=owner,
                        line=n,
                        observation="field identity" if field else "bean dependencies",
                        runtime=name,
                        provider=provider,
                        predicted=info.get("bean"),
                        status=info.get("status"),
                        matched=match,
                    )
                )
                if match and browser is None:
                    browser = (
                        {"files": {path: [[n]]}},
                        dict(
                            spring=dict(
                                start=fact["source"], end=fact["target"], bean=name, dynamic=False, **site
                            )
                        ),
                    )
    widths = enterprise.dashboard(sources, work / "home", key, *browser) if dashboard and browser else []
    return dict(
        revision=spec["revision"],
        boot=spec["boot"],
        bindings=len(runtime),
        matched=sum(r["matched"] for r in rows),
        sites=len(rows),
        results=rows,
        dashboard_widths=widths,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--run",
        action="store_true",
        required=True,
        help="Execute pinned open-source Boot applications in temporary directories",
    )
    parser.add_argument("--dashboard", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    base = args.root.resolve()
    if args.fetch:
        base.mkdir(parents=True, exist_ok=True)
    before = fingerprint()
    projects = {}
    for name, spec in pins().items():
        print(name, file=sys.stderr)
        with TemporaryDirectory() as temp:
            work = Path(temp).resolve()
            sources = prepare(base, work, name, spec, args.fetch)
            runtime = observe(work, spec, sources)
            projects[name] = measure(work, spec, sources, runtime, args.dashboard)
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    print(
        json.dumps(
            dict(version=__version__, analyzer_sha256=before, inputs_sha256=PINS, projects=projects), indent=2
        )
    )
    if args.strict and any(
        r["sites"] != r["matched"] or args.dashboard and r["dashboard_widths"] != [1350, 390]
        for r in projects.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
