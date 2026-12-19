# Operating the isolated transaction lab

The chart runs a disposable experiment with synthetic identifiers and amounts. Keep all services inside a dedicated local cluster. The database and broker use ephemeral storage. A database pod replacement loses the data. The risk service returns a constant limit after a configurable delay. There is no payment processor.

## Start

Use an arm64 or amd64 host with Docker, K3s, Helm, kubectl, Bash and Python 3.12. The measured machine used one Colima VM with 3 vCPUs, 4 GiB RAM and a 22 GB disk. No external cloud account is required.

```sh
colima start --profile portfolio --cpu 3 --memory 4 --disk 22 --kubernetes --activate=false
export DOCKER_CONTEXT=colima-portfolio LAB_CONTEXT=colima-portfolio
docker build -t orlab:v2 lab
helm --kube-context "$LAB_CONTEXT" install lab chart -n or-lab --create-namespace --wait --timeout 5m
kubectl --context "$LAB_CONTEXT" -n or-lab get pods
bash experiment.sh local 40 60
```

The database initializes on its first container start. An early API or worker connection may fail while PostgreSQL starts. Watch restart counts and require the API and worker to become Ready. Check local image availability if a pod stays Pending. The Redpanda broker speaks Kafka protocols and uses one node. Its development settings favor a low memory footprint.

## Integrated reproduction

Clone [ShardPlan](https://github.com/Armor-King/shardplan) and [Release Ledger](https://github.com/Armor-King/release-ledger) beside this checkout. Match the three release versions. From the Capacity Lab directory, start a separate terminal with `kubectl --context colima-portfolio -n or-lab port-forward svc/api 18080:8080`.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install . ../shardplan
export LAB_URL=http://127.0.0.1:18080
bash pipeline.sh evidence/local.jsonl
```

The harness starts a coordinator and three processes. It tests validation, idempotency, health, metric exposure and trace aggregation. It writes XML, a worker dashboard, metrics and a decision under pipeline-output. The performance trace is selected by the caller. Keep its revision and environment aligned with the live service. A failed test stops execution and must block promotion. Never reuse an old decision artifact.

## Measurement protocol

Each scheduled second submits independently timed POST operations. Latency includes scheduling lag, network, validation and PostgreSQL acknowledgement. Every operation gets a fresh UUID. Each response is classified by HTTP status, with zero for transport failure. A 202 means accepted. Processing can finish later. The JSONL files contain per-second frequency tables in rounded milliseconds, individual status counts and maximum generator lag. Aggregate nearest-rank success percentiles from the merged histogram. Catch up on late starts rather than shifting the arrival schedule. Investigate high generator lag before attributing delay to the service.

```sh
bash experiment.sh baseline 40 600
bash experiment.sh sustained 110 1800
bash experiment.sh soak 25 7200
bash resilience.sh
```

These commands overwrite the corresponding evidence files. Use a fresh checkout. The last command intentionally interrupts only this lab's cache, worker and API, adds a temporary 100 ms PostgreSQL trigger and enables a CPU autoscaler. Run on a disposable cluster where no other workloads use these services. If interrupted, check the trap completed, remove the lab-only trigger and restore a single replica. The safest full reset is a new installation. The trigger targets the synthetic transfers table only.

## Observability

Forward the following endpoints one at a time with `kubectl --context colima-portfolio -n or-lab port-forward RESOURCE PORTS`. Open the corresponding localhost port.

| Resource | Ports | What to check |
|---|---|---|
| svc/prometheus | 9090:9090 | Query up and rate(cache_events_total[1m]) |
| svc/grafana | 3000:3000 | Import [dashboard.json](../dashboard.json) with the provisioned Prometheus source |
| deploy/jaeger | 16686:16686 | Look for api to risk traces and postgres.accept spans |
| svc/api | 18080:8080 | GET /backlog for total and pending rows |

Use Grafana's admin account with the generated grafana value in the lab-password Kubernetes Secret. Never put it into a report. The acceptance histogram measures the handler after admission. The external client measures end-to-end latency. A trace sampling ratio of 1% limits overhead. Stream processing is tracked by SQL state, outside the HTTP trace.

If backlog grows, compare unsent and unprocessed rows. Inspect worker logs and broker availability before raising API concurrency. Restore the worker first and watch pending rows drain. If the database is lost, this ephemeral lab must restart with fresh evidence. Remove it after experiments with `helm --kube-context colima-portfolio uninstall lab -n or-lab`.

## Continuous integration boundary

On GitHub Actions, [verify.sh](../verify.sh) checks out immutable revisions of the other two repositories. The [isolated Docker job](../ci-stack.sh) runs a 12-second transfer test against the API, PostgreSQL, Redis and the risk service. ShardPlan executes the contract suite. Release Ledger applies the absolute acceptance budgets to the resulting XML and fresh trace. This narrow check leaves out the broker and consumer. Run the Helm experiment separately to measure settlement.
