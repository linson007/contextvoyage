"""Exercise the actual Unix gateway using local, synthetic federated identities."""

import argparse
import hashlib
import json
import os
import sqlite3
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine, gateway

TOKEN_SECONDS = 3600


def subject(team, index, explore):
    if not explore:
        return [team]
    tools = ["contextvoyage_explore"]
    if index % 2:
        tools.append("file_at")
    return dict(folders=[team], tools=tools)


def credentials(root, users, teams, duration, *, explore=False):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public["kid"] = "local"
    subjects = {f"user{i}": subject(teams[i % len(teams)], i, explore) for i in range(users)}
    issuer = root / "issuer"
    pending = issuer.with_suffix(".next")
    pending.write_text(
        json.dumps(
            {
                "issuer": "https://local.example",
                "audience": "contextvoyage",
                "subjects": subjects,
                "jwks": {"keys": [public]},
            }
        )
    )
    pending.replace(issuer)
    now = int(time.time())
    tokens = []
    for sub in subjects:
        claims = {
            "iss": "https://local.example",
            "sub": sub,
            "aud": "contextvoyage",
            "iat": now,
            "exp": now + min(TOKEN_SECONDS, duration + 600),
            "scope": "contextvoyage:read",
            "client_id": "local",
            "jti": sub,
        }
        tokens.append(jwt.encode(claims, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": "local"}))
    return issuer, tokens


def rotate(issuer, names, users, round_number, *, explore=False):
    policy = json.loads(issuer.read_text())
    teams = [
        names[(i + round_number) % len(names)] if (i + round_number) % 10 else None for i in range(users)
    ]
    policy["subjects"] = {
        f"user{i}": subject(team, i + round_number, explore) for i, team in enumerate(teams) if team
    }
    pending = issuer.with_suffix(".next")
    pending.write_text(json.dumps(policy))
    pending.replace(issuer)
    return teams


def subscriber(team):
    return (
        '@broker.subscriber("order.cancelled")\ndef release(event):\n'
        f'    requests.post("https://{team}.example/release", json=event)\n'
    )


def read(address, token, team, i, gate, mixed, explore=False, source=False, sites=False):
    if gate and i < gate.parties:
        gate.wait(timeout=20)
    start = time.monotonic()
    request = {
        "jsonrpc": "2.0",
        "id": i,
        "method": "tools/call",
        "params": {"name": "expand_node", "arguments": {"node": "topic:order.cancelled", "depth": 2}},
    }
    if sites:
        request["params"] = {
            "name": "contextvoyage_explore",
            "arguments": {"query": "order.cancelled", "sites": "consumers"},
        }
    elif explore:
        question = "Who consumes order.cancelled?" if i % 3 else "Where do we release the event?"
        request["params"] = {"name": "contextvoyage_explore", "arguments": {"query": question}}
    elif mixed and team:
        name, arguments = [
            ("expand_node", {"node": "topic:order.cancelled", "depth": 2}),
            ("inspect_flow", {"path": team + "/run.py", "line": 3}),
            ("investigate_change", {"requirement": "order cancellation"}),
            ("diagnose_incident", {"trace": "a" * 32, "environment": "test"}),
        ][i % 4]
        request["params"] = {"name": name, "arguments": arguments}
    with gateway.connect(address) as conn:
        conn.sendall(f"Bearer {token}\n{json.dumps(request)}\n".encode())
        with conn.makefile("rb") as reader:
            reply = json.loads(reader.readline())
    if team is None:
        if reply != gateway.failure(request, "Access denied"):
            raise RuntimeError("Expected denied response for revoked user")
        return (time.monotonic() - start) * 1000
    if reply.get("id") != i or reply.get("result", {}).get("isError") or "error" in reply:
        raise RuntimeError("Gateway request failed")
    result = json.loads(reply["result"]["content"][0]["text"])
    if sites:
        from contextvoyage.explore_session import SiteChoices

        menu = SiteChoices.from_answer(result).message
        (site,) = menu["rows"]
        (proof,) = result["evidence"]
        if (
            site["at"] != team + "/run.py:1"
            or site["relations"] != ["consumes"]
            or proof["target"] != "topic:order.cancelled"
            or proof["digest"] != hashlib.sha256(subscriber(team).encode()).hexdigest()
            or menu["coverage"]["scope"] != "granted_index"
            or menu["working_tree"] != "unchecked"
            or menu["source"] != ("indexed" if source else "omitted")
            or bool(result["snippets"]) != source
            or ("untrusted_line" in site) != source
            or (source and site["untrusted_line"] != subscriber(team).splitlines()[0])
        ):
            raise RuntimeError("Wrong subscriber, scope or source policy")
    elif explore:
        if (
            not result["matches"]
            or not result["ownership"]
            or result["analysis"]["working_tree"] != "unchecked"
            or bool(result["snippets"]) != source
        ):
            raise RuntimeError("Wrong Explore result or source grant")
        if {owner for row in result["ownership"] for owner in row["owners"]} != {"team:shop/" + team}:
            raise RuntimeError("Unexpected Explore reviewer")
        paths = [
            row["path"]
            for group in ("matches", "ownership", "suggested_tests", "snippets")
            for row in result[group]
        ]
        paths.extend(site["path"] for row in result["ownership"] for site in row["citations"])
        if any(not path.startswith(team + "/") for path in paths):
            raise RuntimeError("Out-of-scope Explore path")
        if source and not any(
            team + ".example" in line for s in result["snippets"] for line in s["untrusted_lines"]
        ):
            raise RuntimeError("Requested team source was missing")
    if "items" in result:
        facts = [p for item in result["items"] for p in item.get("proofs", [])]
        facts.extend(item["proof"] for item in result["items"] if "proof" in item)
        if result["assessment"] != "blocked":
            raise RuntimeError("Expected team policy blocker")
    elif "nodes" in result:
        facts = [result]
    else:
        facts = result["evidence"]
        if mixed and name == "diagnose_incident":
            analysis = result["analysis"]
            (finding,) = analysis["findings"]
            if analysis["status"] != "likely" or finding["cause"] != "timeout" or finding["service"] != team:
                raise RuntimeError("Unexpected incident diagnosis or team")
        for link in result.get("reconciliation", []):
            if link["status"] != "endpoint_match":
                raise RuntimeError("Expected endpoint match")
            facts.extend(link["callers"])
    if not facts or any(not f["path"].startswith(team + "/") for f in facts):
        raise RuntimeError("Missing or out-of-scope evidence")
    return (time.monotonic() - start) * 1000


def benchmark(
    users=550,
    clients=32,
    teams=55,
    duration=0,
    interval=60,
    workers=16,
    mixed=False,
    explore=False,
    extra=0,
    rotate_grants=False,
    synchronize=False,
    sites=False,
    max_rounds=None,
):
    if min(users, clients, teams, interval) < 1 or duration < 0 or extra < 0:
        raise ValueError("Invalid load parameters")
    if max_rounds is not None and (max_rounds < 1 or duration):
        raise ValueError("Use either a positive round count or a duration")
    if sum((mixed, explore, sites)) > 1:
        raise ValueError("Choose a single workload")
    coding = explore or sites
    with TemporaryDirectory(dir="/tmp") as tmp:
        root = Path(tmp)
        db, policy, log, address = [root / name for name in ("db", "policy", "log", "socket")]
        db.touch(mode=0o600)
        names = [f"team{i}" for i in range(teams)]
        policy.write_text(json.dumps({"users": {str(os.getuid()): names}}))
        issuer, tokens = credentials(root, users, names, TOKEN_SECONDS, explore=coding)
        renew_at = time.time() + TOKEN_SECONDS - 300
        src = root / "src"
        for name in names:
            folder = src / name
            folder.mkdir(parents=True)
            if coding:
                (folder / "CODEOWNERS").write_text(f"* @shop/{name}\n")
            (folder / "run.py").write_text(subscriber(name))
            if mixed:
                url = f"https://{name}.example/release"
                cap = "capability:order cancellation"
                rules = [
                    {"source": cap, "relation": "implements", "target": "topic:order.cancelled"},
                    {"source": "url:" + url, "relation": "blocks", "target": cap},
                ]
                (folder / "rules.contextvoyage.jsonl").write_text(
                    "".join(json.dumps(r) + "\n" for r in rules)
                )
                (folder / "state.incident.jsonl").write_text(
                    json.dumps(
                        {
                            "kind": "span",
                            "trace": "a" * 32,
                            "span": "b" * 16,
                            "at": 1000000000,
                            "environment": "test",
                            "service": name,
                            "error": True,
                            "http_status": 504,
                            "url": url,
                        }
                    )
                )
            for j in range(extra):
                (folder / f"extra{j}.py").write_text(
                    f'def unrelated_{j}(event):\n    broker.publish("other.{j}",event)\n'
                )
        with closing(sqlite3.connect(db)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            engine.index(writer, src, code=coding, region_chunks=coding)
            with gateway.Gateway(address, db, policy, log, issuer, workers=workers) as server:
                thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
                thread.start()
                try:
                    begin = time.monotonic()
                    rounds = denied = renewals = 0
                    expected = Counter()
                    actors = [
                        hashlib.sha256(json.dumps(["https://local.example", f"user{i}"]).encode()).hexdigest()
                        for i in range(users)
                    ]
                    assignments = [names[i % teams] for i in range(users)]
                    with ThreadPoolExecutor(max_workers=clients) as pool:
                        while True:
                            # A long run must exercise ordinary short-lived grants. Renew
                            # and rotate only between waves, with no requests in flight.
                            if time.time() >= renew_at:
                                issuer, tokens = credentials(
                                    root, users, names, TOKEN_SECONDS, explore=coding
                                )
                                renewals += 1
                                renew_at = time.time() + TOKEN_SECONDS - 300
                            if rotate_grants:
                                assignments = rotate(issuer, names, users, rounds, explore=coding)
                                denied += assignments.count(None)
                            expected.update(
                                (actor, "ok" if team else "denied")
                                for actor, team in zip(actors, assignments)
                            )
                            start = time.monotonic()
                            gate = (
                                threading.Barrier(min(users, clients)) if synchronize or rounds == 0 else None
                            )
                            futures = [
                                pool.submit(
                                    read,
                                    address,
                                    token,
                                    assignments[i],
                                    i,
                                    gate,
                                    mixed,
                                    explore,
                                    bool((i + (rounds if rotate_grants else 0)) % 2),
                                    sites,
                                )
                                for i, token in enumerate(tokens)
                            ]
                            (src / names[0] / "version.py").write_text(f"version = {rounds}\n")
                            engine.index(writer, src, code=coding, region_chunks=coding)
                            times = sorted(f.result() for f in futures)
                            rounds += 1
                            print(
                                json.dumps(
                                    dict(
                                        round=rounds,
                                        users=users,
                                        clients=clients,
                                        teams=teams,
                                        workers=workers,
                                        mixed=mixed,
                                        explore=explore,
                                        sites=sites,
                                        synchronized=gate is not None,
                                        extra=extra,
                                        denied=assignments.count(None),
                                        seconds=round(time.monotonic() - start, 3),
                                        **{
                                            f"p{p}_ms": round(times[ceil(p * users / 100) - 1], 2)
                                            for p in (50, 95, 99, 100)
                                        },
                                    )
                                ),
                                flush=True,
                            )
                            if max_rounds is None and time.monotonic() - begin >= duration:
                                break
                            if max_rounds is not None and rounds >= max_rounds:
                                break
                            time.sleep(max(0, start + interval - time.monotonic()))
                finally:
                    server.shutdown()
                    thread.join()
        events = Counter()
        for segment in root.glob("log*"):
            with segment.open() as handle:
                for line in handle:
                    event = json.loads(line)
                    events[event.get("caller_id"), event["outcome"]] += 1
        total = rounds * users
        if sum(events.values()) != total or events != expected:
            raise RuntimeError("Audit mismatch")
        print(
            json.dumps(
                dict(verified_requests=total, denied=denied, audited_subjects=len(actors), renewals=renewals)
            ),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    workload = parser.add_mutually_exclusive_group()
    workload.add_argument("--mixed", action="store_true")
    workload.add_argument(
        "--sites", action="store_true", help="Check exact subscriber sites and source grants"
    )
    parser.add_argument(
        "--rounds", type=int, dest="max_rounds", help="Run a fixed number of waves instead of --duration"
    )
    workload.add_argument(
        "--explore",
        action="store_true",
        help="Check scoped coding answers, owners and alternating source access",
    )
    parser.add_argument(
        "--synchronize", action="store_true", help="Release the first client wave together in every round"
    )
    parser.add_argument(
        "--rotate-grants",
        action="store_true",
        help="Shift team assignments and revoke every tenth token subject between rounds",
    )
    for name, default in {
        "extra": 0,
        "users": 550,
        "clients": 32,
        "teams": 55,
        "duration": 0,
        "interval": 60,
        "workers": 16,
    }.items():
        parser.add_argument("--" + name, type=int, default=default)
    benchmark(**vars(parser.parse_args()))
