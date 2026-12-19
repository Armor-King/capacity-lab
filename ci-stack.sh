#!/bin/bash
# Acceptance-path smoke test. Asynchronous settlement is covered by the Helm experiments.
set -euo pipefail
net="ci-accept-$$"
docker network create "$net" >/dev/null
temp=$(mktemp -d)
cleanup(){
    for id in $(docker ps -aq --filter "network=$net"); do docker rm -f "$id" >/dev/null; done
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
start(){
    local alias=$1
    shift
    docker run -d --network "$net" --network-alias "$alias" "$@"
}
password=$(python -c 'import secrets;print(secrets.token_hex(24))')
db=$(start db -e POSTGRES_PASSWORD="$password" postgres:16-alpine)
start cache redis:7-alpine
start risk -e ROLE=risk orlab:v2
for i in {1..60}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
    sleep 1
done
sed -n '/^    CREATE /p' chart/templates/settings.yaml | docker exec -i "$db" psql -U postgres -v ON_ERROR_STOP=1
api=$(start api -p 127.0.0.1::8080 -e "DSN=postgresql://postgres:$password@db/postgres" orlab:v2)
export LAB_URL="http://$(docker port "$api" 8080/tcp)"
curl -fsS --retry 15 --retry-all-errors --max-time 3 --retry-delay 1 "$LAB_URL/health"
docker run --rm --network "$net" orlab:v2 python load.py 15 12 > "$temp/trace.jsonl"
bash pipeline.sh "$temp/trace.jsonl" "$temp/results"
