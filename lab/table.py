"""Render a reviewable report using the same thresholds as the release gate."""

import json
from pathlib import Path

from summarize import summary

print(
    "| Scenario | Seconds | Offered | Accepted | Errors | p50 ms | p99 ms | Pending at end |"
)
print("|---|---:|---:|---:|---:|---:|---:|---:|")
for path in sorted(Path("evidence").glob("*.backlog")):
    with path.with_suffix(".jsonl").open() as source:
        data = summary(source)
    if data != json.loads(path.with_suffix(".json").read_text()):
        raise ValueError(path.name)
    pending = int(path.read_text().strip().split("|")[1])
    values = [
        data[key]
        for key in ("seconds", "requests", "accepted", "errors", "p50_ms", "p99_ms")
    ]
    print(
        "| ["
        + path.stem
        + "]("
        + path.stem
        + ".jsonl) | "
        + " | ".join(map(str, values + [pending]))
        + " |"
    )
