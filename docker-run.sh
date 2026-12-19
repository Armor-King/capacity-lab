#!/bin/sh
set -eu
docker build -t capacity-lab:v1 .
net=$(docker network create "capacity-$$")
trap 'docker rm -f "api-$$" >/dev/null; docker network rm "$net" >/dev/null' EXIT
docker run -d --name "api-$$" --network "$net" --network-alias api --cpus 1 --memory 128m capacity-lab:v1
sleep 2
docker run --rm --network "$net" --entrypoint python capacity-lab:v1 external.py api > results/docker.csv
