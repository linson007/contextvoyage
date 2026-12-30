"""Replay recorded coding-agent fixes against upstream examples and independent generated cases."""

import argparse
import itertools
import json
import math
import random
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.benchmark_mutations import index_programs, passes, select
from benchmarks.benchmark_repairs import PIN, executable, git

FIXES = {
    "bucketsort": ("bucket sort integer values", "enumerate(arr)", "enumerate(counts)"),
    "get_factors": ("get prime factors", "\n    return []", "\n    return [n]"),
    "kth": ("kth smallest element", "kth(above, k)", "kth(above, k - num_lessoreq)"),
    "pascal": ("pascal triangle", "range(0, r)", "range(0, r + 1)"),
    "possible_change": ("possible change coins", "if total < 0:", "if total < 0 or not coins:"),
}


ADDITIONAL = {
    "next_permutation": ("next lexicographic permutation", "if perm[j] < perm[i]:", "if perm[j] > perm[i]:"),
    "next_palindrome": ("next palindrome", "(len(digit_list)) * [0]", "(len(digit_list)-1) * [0]"),
    "lcs_length": ("longest common substring length", "dp[i - 1, j]", "dp[i - 1, j - 1]"),
    "subsequences": ("increasing subsequences", "return []", "return [[]]"),
    "kheapsort": ("heap sort almost sorted list", "for x in arr:", "for x in arr[k:]:"),
    "rpn_eval": ("reverse polish notation evaluation", "op(token, a, b)", "op(token, b, a)"),
    "wrap": ("wrap text into lines", "return lines", "return lines + [text]"),
}


def extra_cases():
    rng = random.Random(120)
    tests = {name: [] for name in ADDITIONAL}
    for i in range(50):
        seq = rng.sample(range(7), 5)
        perms = sorted(itertools.permutations(seq))
        where = perms.index(tuple(seq))
        after = list(perms[where + 1]) if where + 1 < len(perms) else None
        tests["next_permutation"].append(([seq], after))
        part = str(rng.randrange(1, 100)) if i else "99"
        num = int(part + part[::-1])
        value = num + 1
        while str(value) != str(value)[::-1]:
            value += 1
        tests["next_palindrome"].append(([[int(c) for c in str(num)]], [int(c) for c in str(value)]))
        a, b = ["".join(rng.choices("abc", k=8)) for _ in range(2)]
        size = max(j - i for i in range(9) for j in range(i, 9) if a[i:j] in b)
        tests["lcs_length"].append(([a, b], size))
        k = rng.randrange(6)
        tests["subsequences"].append(([1, 7, k], list(map(list, itertools.combinations(range(1, 7), k)))))
        arr = sorted(rng.choices(range(20), k=12))
        swap = rng.randrange(11)
        arr[swap], arr[swap + 1] = arr[swap + 1], arr[swap]
        tests["kheapsort"].append(([arr, 1], sorted(arr)))
        x, y = map(float, rng.sample(range(1, 30), 2))
        tests["rpn_eval"].append(([[x, y, "-", 2.0, "*"]], (x - y) * 2))
        text = "x" * rng.randrange(1, 50)
        cols = rng.randrange(1, 10)
        tests["wrap"].append(([text, cols], [text[j : j + cols] for j in range(0, len(text), cols)]))
    tests["wrap"].extend([([" abcdef", 3], [" ab", "cde", "f"]), (["x abc", 2], ["x", " a", "bc"])])
    return tests


def generated():
    rng = random.Random(107)
    tests = {name: [] for name in FIXES}
    for _ in range(50):
        k = rng.randint(1, 18)
        arr = [rng.randrange(k) for _ in range(rng.randint(1, 35))]
        i = rng.randrange(len(arr))
        tests["bucketsort"].append(([arr, k], sorted(arr)))
        tests["kth"].append(([arr, i], sorted(arr)[i]))
        n = rng.randint(1, 1500)
        factors = []
        left = n
        for candidate in range(2, n + 1):
            while left % candidate == 0:
                left //= candidate
                factors.append(candidate)
        tests["get_factors"].append(([n], factors))
        height = rng.randint(1, 18)
        tests["pascal"].append(([height], [[math.comb(r, c) for c in range(r + 1)] for r in range(height)]))
        coins = rng.sample(range(1, 10), rng.randrange(1, 6))
        total = rng.randrange(21)
        ways = [1] + [0] * total
        for coin in coins:
            for amount in range(coin, total + 1):
                ways[amount] += ways[amount - coin]
        tests["possible_change"].append(([coins, total], ways[total]))
    return tests


REMAINING = {
    "flatten": ("flatten nested lists", "yield flatten(x)", "yield x"),
    "hanoi": ("towers of hanoi", "steps.append((start, helper))", "steps.append((start, end))"),
    "shunting_yard": (
        "shunting yard postfix conversion",
        "                rpntokens.append(opstack.pop())",
        "                rpntokens.append(opstack.pop())\n            opstack.append(token)",
    ),
    "sqrt": ("square root", "abs(x - approx)", "abs(x - approx * approx)"),
    "knapsack": ("knapsack capacity items", "if weight < j:", "if weight <= j:"),
}


def remaining_cases():
    rng = random.Random(40)
    tests = {k: [] for k in REMAINING}
    for i in range(50):
        a, b, c = rng.sample(range(1, 100), 3)
        tests["flatten"].append(([[[], [a, [[b]]], c]], [a, b, c]))
        tests["sqrt"].append(([i + 1, 1e-7], math.sqrt(i + 1)))
        op, high = rng.choice("+-"), rng.choice("*/")
        tokens, out = (
            ([a, op, b, high, c], [a, b, c, high, op])
            if i % 2
            else ([a, high, b, op, c], [a, b, high, c, op])
        )
        tests["shunting_yard"].append(([tokens], out))
        items = [(rng.randint(1, 8), rng.randint(1, 20)) for _ in range(6)]
        cap = rng.randrange(1, 20)
        value = max(
            sum(v for _, v in subset)
            for size in range(7)
            for subset in itertools.combinations(items, size)
            if sum(w for w, _ in subset) <= cap
        )
        tests["knapsack"].append(([cap, items], value))
    # Derive disk positions from the binary move number.
    for n, start, end in itertools.product(range(9), range(1, 4), range(1, 4)):
        if start == end:
            continue
        pegs = [start, end, 6 - start - end]
        moves = []
        for t in range(1, 2**n):
            disk = (t & -t).bit_length()
            direction = 1 if (n - disk) % 2 == 0 else -1
            pos = t >> disk
            moves.append([pegs[(direction * j) % 3] for j in (pos, pos + 1)])
        tests["hanoi"].append(([n, start, end], moves))
    return tests


def replay(repo, additional=False, remaining=False):
    results = {}
    tasks = REMAINING if remaining else ADDITIONAL if additional else FIXES
    controls = remaining_cases() if remaining else extra_cases() if additional else generated()
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        root = Path(tmp)
        index_programs(repo, root, db)
        for name, (prompt, old, new) in tasks.items():
            path = name + ".py"
            snippets, calls = select(db, prompt, True)
            row = results[name] = {"calls": calls, "paths": list(snippets), "accepted_by_tests": False}
            if (additional or remaining) and path not in snippets:
                snippets, retry = select(db, name, True)
                row["retry_with_identifier"] = retry
                row["retry_paths"] = list(snippets)
            if path not in snippets:
                continue
            original = (root / path).read_text()
            snippet = snippets[path]
            if not original.startswith(snippet) or snippet.count(old) != 1:
                raise ValueError("Edit must match exactly one visible site")
            patch = snippet.replace(old, new, 1)
            if name == "wrap":
                # A space at position zero must not leave the loop input unchanged.
                patch = patch.replace("if end == -1:", "if end <= 0:")
            edited = patch + original[len(snippet) :]
            cases = list(
                map(
                    json.loads,
                    git(
                        repo, "--no-replace-objects", "show", PIN + ":json_testcases/" + name + ".json"
                    ).splitlines(),
                )
            )
            if name == "knapsack":
                bounded = [c for c in cases if c[0][0] * len(c[0][1]) <= 100000]
                row["skipped_large"] = len(cases) - len(bounded)
                cases = bounded
            if not cases:
                raise ValueError("No upstream cases")
            row.update(
                upstream=len(cases),
                generated=len(controls[name]),
                baseline_failed=not passes(original, name, cases),
                upstream_passed=passes(edited, name, cases),
                generated_passed=passes(edited, name, controls[name]),
            )
            row["accepted_by_tests"] = all(
                row[k] for k in ("baseline_failed", "upstream_passed", "generated_passed")
            )
            reference = git(
                repo, "--no-replace-objects", "show", PIN + ":correct_python_programs/" + path
            ).decode()
            row["reference_ast"] = executable(edited) == executable(reference)
    return {"revision": PIN, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument(
        "--run",
        required=True,
        action="store_true",
        help="Execute pinned Python on an isolated disposable worker",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--remaining", action="store_true")
    group.add_argument("--additional", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.repo, args.additional, args.remaining), indent=2))
