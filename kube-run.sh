#!/bin/sh
set -eu
context=${1:?Pass a disposable local Kubernetes context}
namespace="capacity-bench-$$"
cluster() {
    kubectl --context "$context" -n "$namespace" "$@"
}
cluster create namespace "$namespace"
trap 'cluster delete namespace "$namespace" --wait=false' EXIT
cluster apply -f cluster.yaml
cluster run client --image=capacity-lab:v1 --image-pull-policy=Never --restart=Never --command -- sleep 600
cluster wait --for=condition=Ready pod/client --timeout=90s
for replicas in 1 2; do
    cluster scale deployment/capacity --replicas="$replicas"
    cluster rollout status deployment/capacity --timeout=90s
    cluster get pods
    sleep 3
    cluster exec client -- python external.py capacity > "results/kube-$replicas.csv"
done
