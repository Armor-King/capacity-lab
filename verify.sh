#!/bin/bash
set -euo pipefail
python -m pip install . -r dev.txt
make check package
docker build -t orlab:v2 lab
helm lint chart
python lab/summarize.py evidence/smoke.jsonl | diff - evidence/smoke.json
if [ "${GITHUB_ACTIONS:-}" = true ]; then
    for spec in shardplan:493b975e01986e46fb37fdb51ba205c44023183a release-ledger:056b4d038637d1133d40d9086d8322356674c873; do
        name="${spec%:*}"
        git clone -q "https://github.com/Armor-King/$name.git" "../$name"
        git -C "../$name" checkout -q "${spec#*:}"
    done
    python -m pip install ../shardplan
    bash ci-stack.sh
fi
