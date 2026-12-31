"""Compare grouped profile decisions with beans from a real Spring application context."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage.java_compatibility import check
from contextvoyage.spring_config import matches

EXPRS = [
    "(qa | staging) & !(west | dev)",
    "prod & (east | west)",
    "!(qa & east)",
    "qa | (prod & !west)",
    "!(dev | staging) & (prod | qa)",
]
PROFILES = ["qa", "qa,east", "prod,west", "prod,east", "staging,dev", "qa,west", "staging"]
PROGRAM = """
import org.springframework.context.annotation.*;
@Configuration(proxyBeanMethods=false)
public class Probe {
    BEANS
    public static void main(String[] args) {
        for (String names : args) {
            try (var ctx=new AnnotationConfigApplicationContext()) {
                ctx.getEnvironment().setActiveProfiles(names.split(","));
                ctx.register(Probe.class);
                ctx.refresh();
                for (int i=0;i<COUNT;i++) System.out.println(ctx.containsBean("sample"+i));
            }
        }
    }
}
"""


def replay(maven, csv):
    libs = [
        maven / f"org/springframework/spring-{name}/6.2.8/spring-{name}-6.2.8.jar"
        for name in ("context", "core", "beans", "expression", "jcl", "aop")
    ]
    libs.extend(
        maven / f"io/micrometer/micrometer-{name}/1.15.1/micrometer-{name}-1.15.1.jar"
        for name in ("commons", "observation")
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "Probe.java"
        beans = [
            f'@Bean @Profile("{expr}") String sample{i}() {{ return "ok"; }}' for i, expr in enumerate(EXPRS)
        ]
        path.write_text(PROGRAM.replace("BEANS", "\n".join(beans)).replace("COUNT", str(len(beans))))
        cp = os.pathsep.join([str(root), *(str(j.resolve(strict=True)) for j in libs)])
        subprocess.run(
            ["javac", "-proc:none", "-classpath", cp, "Probe.java"], cwd=root, check=True, timeout=60
        )
        observed = subprocess.run(
            ["java", "-classpath", cp, "Probe", *PROFILES],
            cwd=root,
            check=True,
            timeout=60,
            capture_output=True,
            text=True,
        ).stdout.splitlines()
        expected = [str(matches(expr, p)).lower() for p in PROFILES for expr in EXPRS]
        if observed != expected:
            raise ValueError("Profile mismatch")
        source = root / "Consumer.java"
        source.write_text(
            "import org.apache.commons.csv.CSVRecord; import org.springframework.context.annotation.Bean; class Consumer { @Bean long position(CSVRecord row){return row.getBytePosition();} }"
        )
        args = [source], csv / "csv-1.14.1.jar", csv / "csv-1.10.0.jar"
        return {
            "decisions": len(expected),
            "active": observed.count("true"),
            "matches": len(expected),
            "libraries": {j.name: hashlib.sha256(j.read_bytes()).hexdigest() for j in libs},
            "missing": check(*args)["status"],
            "resolved": check(*args, dependencies=libs)["status"],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maven", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--run", action="store_true", required=True)
    args = parser.parse_args()
    print(json.dumps(replay(args.maven, args.csv), indent=2))
