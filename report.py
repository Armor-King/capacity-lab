"""Render the Docker and Kubernetes trials as Markdown."""

import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path


def trials(path):
    grouped = defaultdict(list)
    with path.open() as source:
        for row in csv.DictReader(source):
            grouped[int(row["rate"]), int(row["repeat"])].append(row)
    result = defaultdict(list)
    for rate in (140, 180, 240, 320, 420):
        for repeat in (1, 2, 3):
            rows = grouped[rate, repeat]
            if sorted(int(r["i"]) for r in rows) != list(range(rate * 2)):
                raise ValueError(f"Incomplete trial {path} {rate} {repeat}")
            success = sorted(
                float(r["latency_ms"]) for r in rows if r["status"] == "200"
            )
            goodput = len(success) / max(2, max(float(r["finish"]) for r in rows))
            p99 = success[math.ceil(len(success) * 0.99) - 1] if success else math.inf
            errors = 100 * (1 - len(success) / len(rows))
            result[rate].append((goodput, p99, errors, int(errors < 0.1 and p99 < 250)))
    return result


if __name__ == "__main__":
    print("| Target | Offered/s | Goodput/s | p99 ms | Errors % | SLO passes |")
    print("|---|---:|---:|---:|---:|---:|")
    for target in ("docker", "kube-1", "kube-2"):
        for rate, rows in trials(Path("results", target + ".csv")).items():
            good, p99, errors = map(statistics.median, list(zip(*rows))[:3])
            passes = sum(r[-1] for r in rows)
            print(
                f"| {target} | {rate} | {good:.1f} | {p99:.1f} | {errors:.2f} | {passes}/3 |"
            )
