import collections
import json
import math
import sys


def summary(lines):
    times = collections.Counter()
    statuses = collections.Counter()
    seconds = set()
    lag = 0
    for line in lines:
        row = json.loads(line)
        if row["second"] in seconds:
            raise ValueError("Duplicate interval")
        seconds.add(row["second"])
        statuses.update(row["status"])
        times.update({int(k): v for k, v in row["ms"].items()})
        lag = max(lag, row["max_lag"])
    if (
        seconds != set(range(len(seconds)))
        or not seconds
        or sum(times.values()) != statuses["202"]
    ):
        raise ValueError("Incomplete trace")
    total = sum(statuses.values())

    def percentile(q):
        count = 0
        for t in sorted(times):
            count += times[t]
            if count >= math.ceil(q * statuses["202"]):
                return t

    return dict(
        seconds=len(seconds),
        requests=total,
        accepted=statuses["202"],
        errors=total - statuses["202"],
        p50_ms=percentile(0.5),
        p99_ms=percentile(0.99),
        max_lag_ms=lag,
        status=dict(statuses),
    )


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        print(json.dumps(summary(f), sort_keys=True))
