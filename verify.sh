#!/bin/bash
set -euo pipefail
python -m pip install . -r dev.txt
make check package
docker build -t orlab:v2 lab
helm lint chart
python lab/summarize.py evidence/smoke.jsonl | diff - evidence/smoke.json
