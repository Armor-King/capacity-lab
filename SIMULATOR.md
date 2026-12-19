# Original HTTP simulator

**When does a second replica earn its cost?** At 320 offered requests per second, one Kubernetes pod rejected 36.88% of requests. Two pods served 316.4 successful requests per second with zero errors and a 48.5 ms p99. At 420 offered requests per second, even two pods missed the error target.

A reproducible performance lab for studying admission control, queueing and horizontal scaling. It uses real HTTP traffic against a simulated I/O dependency. All results are local.

## Capacity decision

For this model, use two replicas at 320 requests/s and retest before increasing traffic. The highest tested rates to pass all three runs were 180 requests/s for one replica and 320 for two. A finer sweep between 320 and 420 plus a sustained soak would be needed to estimate a safe operating limit.

| Deployment | Offered/s | Successful/s | Success p99 | Errors | Passing trials |
|---|---:|---:|---:|---:|---:|
| Docker | 180 | 178.5 | 24.1 ms | 0% | 3/3 |
| Kubernetes × 1 | 180 | 178.5 | 23.9 ms | 0% | 3/3 |
| Kubernetes × 1 | 320 | 192.7 | 106.5 ms | 36.88% | 0/3 |
| Kubernetes × 2 | 320 | 316.4 | 48.5 ms | 0% | 3/3 |
| Kubernetes × 2 | 420 | 377.8 | 104.9 ms | 5.71% | 0/3 |

[All 15 configurations](results/comparison.md) · [Docker requests](results/docker.csv) · [One pod](results/kube-1.csv) · [Two pods](results/kube-2.csv)

## Architecture

```mermaid
flowchart LR
  A[Scheduled HTTP arrivals] --> B{Network}
  B --> C[Docker bridge]
  B --> D[Kubernetes ClusterIP]
  C --> E[Single container]
  D --> F[One or two pods]
  E --> G{Queue per replica}
  F --> G
  G -->|16 waiting| H[HTTP 503]
  G -->|Admitted| I[Four async workers]
  I --> J[20 ms simulated I/O]
  J --> K[HTTP 200]
  H --> L[Client CSV]
  K --> L
  L --> M[Goodput, p99 and errors]
```

Each worker handles one request at a time. Four workers divided by 20 ms gives an ideal ceiling of 200 requests/s per replica before overhead. The queue absorbs bursts but cannot increase that ceiling.

## Reproduce the experiment

Use Python 3.12+ and run from the repository root. The report reads existing CSVs. Benchmark scripts replace their corresponding local results.

```sh
python3 -m unittest -v
python3 report.py
python3 benchmark.py
```

For the container comparison, use a disposable local Colima profile with Docker and K3s sharing the image store. The Kubernetes script creates its own namespace and removes it on exit. The Docker script removes its temporary network and containers. Both leave the built image available.

```sh
colima start --profile portfolio --cpu 3 --memory 4 --disk 22 --kubernetes --activate=false
DOCKER_CONTEXT=colima-portfolio sh docker-run.sh
sh kube-run.sh colima-portfolio
python3 report.py
```

The [deployment](cluster.yaml) uses a locally built image with pull policy Never. Separate clusters require importing the image on each node. The client runs inside the Docker network or cluster and opens a fresh connection per request. No host port is published by these scripts.

## Measurement protocol

- **Host** — macOS 26.5.1, arm64, eight logical CPUs. Colima VM with three vCPUs and 4 GiB RAM. Docker Engine 29.5.2, K3s v1.35.0+k3s1, Python 3.13 slim image. Each API container was limited to one CPU and 128 MiB.
- **Traffic** — 23,400 requests across three targets, five rates and three repetitions. Each rate runs for two seconds plus drain. The client schedules arrivals independently of responses. Latency starts at the intended arrival time, including client delay. Status 0 indicates a client or transport failure.
- **Decision** — each trial requires nearest-rank success p99 below 250 ms and fewer than 0.1% non-200 responses. Goodput divides successes by elapsed time including drain. Table cells are medians across three trials. Pass counts use individual trials.
- **Limits** — shared node, short windows, synthetic wait times and local networking. These measurements do not establish production capacity, multi-node resilience or autoscaler behavior.

## What happens during overload?

The [host experiment](benchmark.py) compares bounded and unlimited queues on Python 3.15.2. At 240 requests/s the unlimited queue recorded a median successful p99 of 474.5 ms with no errors. Limiting the queue to 16 reduced that to 118.9 ms while rejecting 15.42%. Neither policy passed both objectives.

At 120 requests/s, a separate four-second test triples service time during the second second. Inspect scheduled arrivals, queue depths and completion times in the [10,560 request trace](results/requests.csv) or the [trial summaries](results/summary.csv). The host client shares an event loop with the service, so compare these policies within that experiment.

## Independent Locust check

With four simulated users on two worker processes for 12 seconds, Locust recorded 2,008 successful requests, zero failures and a 27 ms p99. This closed-loop test waits for responses before sending more traffic. It provides a separate check on the HTTP service. [Locust statistics](results/locust_stats.csv)

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
sh locust-run.sh
```

Use a Unix host with free loopback ports 8080 and 5557. The lab HTTP handler supports a single GET route and is intended for isolated experiments only.
