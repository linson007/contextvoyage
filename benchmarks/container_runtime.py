"""Prepare explicit, pinned Docker build contexts. Never mount a checkout into a running application."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import benchmark_injections
from benchmarks.benchmark_spring_runtime import verify
from contextvoyage.git_sources import git

HERE = Path(__file__).resolve().parent
INPUTS = "90fdbda555e6a211a8e7eceb8713e19c1ae947eeb685baa4140c6d51e324d0e1"
SOURCE_CASES = "2f4905234cd8d7d1c242e2395b2b8d54d253674a32381729abaa7b3a39d80618"
JAR = "spring-cloud-dataflow-server-2.11.5.jar"
JAR_SHA = "c425e748824ac3c62af1e4174919110777fc6d1a4ad1ffc4ac63b311b6780cad"


def manifest():
    verify(Path(benchmark_injections.__file__).read_bytes(), SOURCE_CASES)
    return json.loads(verify((HERE / "container_sites.json").read_bytes(), INPUTS))


def copy_inputs(repo, spec, dest):
    paths = spec.get("sources") or [m + "/src/main/java" for m in spec["modules"]]
    names = git(repo, "ls-files", "-z", "--", *paths).decode().rstrip("\0").split("\0")
    digest = hashlib.sha256()
    for name in names:
        source = repo / name
        if not source.is_file() or source.resolve() != source:
            raise ValueError("Expected a regular file in the pinned checkout")
        data = source.read_bytes()
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    if digest.hexdigest() != spec["source_sha256"]:
        raise ValueError("Source snapshot changed")


def dataflow_jar(cache, fetch):
    path = cache / JAR
    if fetch and not path.exists():
        url = "https://repo.maven.apache.org/maven2/org/springframework/cloud/spring-cloud-dataflow-server/"
        with urlopen(url + "2.11.5/" + JAR, timeout=180) as response:
            data = verify(response.read(140_000_000), JAR_SHA)
        with path.open("xb") as out:
            out.write(data)
    return verify(path.read_bytes(), JAR_SHA)


def prepare(cache, name, spec, work, fetch):
    repo = cache / name
    if fetch and not repo.exists():
        enterprise.fetch(cache, name, spec)
    repo = repo.resolve()
    enterprise.verify(repo, dict(spec, files={}))
    build = work / "build"
    build.mkdir()
    if "modules" in spec:
        copy_inputs(repo, spec, work / "source" / name)
    else:
        copy_inputs(repo, spec, build / "source")
    if name == "dataflow":
        (build / "server.jar").write_bytes(dataflow_jar(cache, fetch))
    for file in [spec.get("recipe", name) + ".Dockerfile", *spec["helpers"]]:
        dest = "Dockerfile" if file.endswith(".Dockerfile") else file
        shutil.copyfile(HERE / "containers" / file, build / dest)
    options = ["--build-arg", "AppProject=" + spec["app"]] if "app" in spec else []
    subprocess.run(
        ["docker", "build", *options, "--iidfile", str(work / "image"), "."],
        cwd=build,
        stdout=sys.stderr,
        check=True,
        timeout=1200,
    )
    return repo, (work / "image").read_text().strip()


def arguments(spec, case):
    return [
        ",".join([*spec["sites"], *spec.get("controls", [])]),
        "--server.address=127.0.0.1",
        "--server.port=0",
        "--spring.cloud.config.enabled=false",
        "--spring.profiles.active=" + case["profile"],
        *spec["args"],
        *["--" + key + "=" + str(value).lower() for key, value in case["properties"].items()],
    ]


def observe(image, args=()):
    with TemporaryDirectory() as temp:
        cid = Path(temp) / "cid"
        command = [
            "docker",
            "run",
            "--rm",
            "--cidfile",
            str(cid),
            "--network=none",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=384m",
            "-e",
            "HOME=/tmp",
            "--user",
            "10001:10001",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit",
            "384",
            "--memory",
            "2304m",
            "--cpus=2",
            image,
            *args,
        ]
        try:
            output = subprocess.check_output(command, text=True, timeout=180)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            if cid.exists():
                subprocess.run(
                    ["docker", "stop", "--time=2", cid.read_text().strip()], stdout=sys.stderr, check=False
                )
            raise
    return [
        line.split("\t")
        for line in output.splitlines()
        if line.startswith(("BOOT\t", "FACTORY\t", "DV\t", "ABSENT\t", "PRESENT\t"))
    ]
