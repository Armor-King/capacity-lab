#!/bin/sh
set -eu
python service.py &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
sleep 1
locust --headless --processes 2 --master-bind-host 127.0.0.1 --host http://127.0.0.1:8080 -u 4 -r 4 -t 12s --csv results/locust
