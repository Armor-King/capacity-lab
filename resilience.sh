#!/bin/bash
# Only target an isolated Helm lab. The induced outages affect synthetic traffic.
set -euo pipefail
: "${LAB_CONTEXT:?Dedicated local context required}"
k(){ kubectl --context "$LAB_CONTEXT" -n or-lab "$@"; }
[ "$(k get deploy api -o jsonpath='{.spec.template.spec.containers[0].image}')" = orlab:v2 ]
[ "$(k get deploy api -o jsonpath='{.metadata.annotations.meta\.helm\.sh/release-name}')" = lab ]
restore(){
    k delete hpa api --ignore-not-found
    k scale deploy/api deploy/cache deploy/worker --replicas=1
    k exec deploy/db -- psql -U postgres -c 'DROP TRIGGER IF EXISTS test_delay ON transfers; DROP FUNCTION IF EXISTS test_delay();'
}
trap restore EXIT
run(){ bash experiment.sh "$@"; }
wait_ready(){ k rollout status deployment/"$1" --timeout=120s; }
record(){
    for i in $(seq 1 "$1"); do
        echo "sample=$i"
        k get deploy api -o jsonpath='{.status.readyReplicas}'; echo
        k top pod --no-headers | awk '{print $1,$2,$3}'
        k exec deploy/db -- psql -U postgres -Atc 'select count(*) filter(where not processed) from transfers'
        sleep 5
    done
}
run spike 200 30
run restart 60 45 & load=$!
sleep 10
k delete pod -l app=api --wait=false
wait_ready api
wait "$load"
run cache-down 60 45 & load=$!
sleep 10
k scale deploy/cache --replicas=0
sleep 15
k scale deploy/cache --replicas=1
wait_ready cache
wait "$load"
run delay 120 45 & load=$!
sleep 10
k exec -i deploy/db -- psql -v ON_ERROR_STOP=1 -U postgres <<'SQL'
CREATE FUNCTION test_delay() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN PERFORM pg_sleep(0.1); RETURN NEW; END';
CREATE TRIGGER test_delay BEFORE INSERT ON transfers FOR EACH ROW EXECUTE FUNCTION test_delay();
SQL
sleep 15
k exec deploy/db -- psql -U postgres -c 'DROP TRIGGER test_delay ON transfers; DROP FUNCTION test_delay();'
wait "$load"
record 10 > evidence/replay-resources.txt & metrics=$!
run replay 50 45 & load=$!
sleep 8
k scale deploy/worker --replicas=0
sleep 15
k scale deploy/worker --replicas=1
wait_ready worker
wait "$load"; wait "$metrics"
k scale deploy/api --replicas=2
wait_ready api
run rollout 100 40 & load=$!
sleep 8
k rollout restart deployment/api
wait_ready api
wait "$load"
k scale deploy/api --replicas=1
k apply -f hpa.yaml
record 23 > evidence/autoscale-resources.txt & metrics=$!
run autoscale 380 120
wait "$metrics"
k get hpa api > evidence/hpa.txt
