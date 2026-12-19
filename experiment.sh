#!/bin/bash
set -euo pipefail
: "${LAB_CONTEXT:?Set LAB_CONTEXT to the isolated context}"
k(){ kubectl --context "$LAB_CONTEXT" -n or-lab "$@"; }
run_load(){
    k exec -i deploy/client -- python - "$2" "$3" < lab/load.py > "evidence/$1.jsonl"
    python3 lab/summarize.py "evidence/$1.jsonl" | tee "evidence/$1.json"
    python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["seconds"]==int(sys.argv[2])' "evidence/$1.json" "$3"
    k exec deploy/db -- psql -U postgres -Atc 'select count(*),count(*) filter(where not processed) from transfers' > "evidence/$1.backlog"
}
run_load "$@"
