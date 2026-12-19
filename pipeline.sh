#!/bin/bash
# Check out the three repositories as siblings and install the scheduler.
set -euo pipefail
cd "$(dirname "$0")"
: "${LAB_URL:?Use a loopback port-forward to the isolated deployment}"
trace=${1:-evidence/smoke.jsonl}
out=${2:-pipeline-output}
mkdir -p "$out"
python -m fleet.demo test_contract.py "$out" --workers 3
python lab/summarize.py "$trace" > "$out/metrics.json"
python ../release-ledger/gate.py ../release-ledger/examples/integration.json "$out/metrics.json" "$out/suite.xml" > "$out/decision.json"
cat "$out/decision.json"
