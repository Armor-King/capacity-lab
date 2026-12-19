# Capacity Lab

[![Tests](https://github.com/Armor-King/capacity-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/Armor-King/capacity-lab/actions/workflows/tests.yml) · [MIT](LICENSE) · [Changes](CHANGELOG.md)

**What does a successful HTTP response actually guarantee?** This lab measures the time to accept a synthetic transfer and separately checks that the asynchronous worker processed it. It runs on a local Kubernetes cluster with PostgreSQL, Redis, a Kafka-compatible broker and an instrumented FastAPI service.

[Experiment results](evidence/README.md) · [Reproduce the runs](docs/operations.md) · [Design decision](docs/design.md) · [Original queue simulator](SIMULATOR.md)

## Measurements

In a ten-minute K3s baseline, one API replica accepted 24,000 requests at 40 requests/s. Success p99 was 18 ms. There were zero HTTP errors and zero pending transfers at the end. The workload runs on a shared three-vCPU VM. These measurements describe the lab only.

```mermaid
flowchart LR
    C[Open-loop client] --> A[FastAPI replicas]
    A --> R[Redis]
    A -->|Cache miss| S[Risk service]
    A --> D[(PostgreSQL outbox)]
    D --> P[Publisher]
    P --> K[Redpanda]
    K --> W[Consumer]
    W --> D
    A --> J[Jaeger]
    A --> M[Prometheus]
    M --> G[Grafana]
```

## Try it in one minute

```sh
python3 lab/summarize.py evidence/baseline.jsonl
python3 lab/table.py
python3 -m unittest -v
```

The first command recomputes the baseline directly from the recorded histograms. The second verifies every completed summary. Three live contract tests require LAB_URL. Use [the Helm guide](docs/operations.md) to exercise them against the service.

## From pull request to release evidence

[ShardPlan](https://github.com/Armor-King/shardplan) assigns tests to workers and aggregates JUnit. Capacity Lab supplies the measured request outcomes. [Release Ledger](https://github.com/Armor-King/release-ledger) checks both inputs against a reviewed policy. See [pipeline.sh](pipeline.sh) for the executable integration. A successful gate does not automatically deploy software.

```mermaid
flowchart LR
  S[ShardPlan workers] --> X[JUnit]
  L[Capacity Lab] --> T[Latency and error trace]
  T --> G[Release Ledger]
  X --> G
  G --> A[Allow]
  G --> B[Block]
  G --> R[Review]
```

The [first experiment](SIMULATOR.md) isolates queue behavior with a fixed sleep. The newer Helm workload includes live network and storage operations. Their throughput numbers are not interchangeable.
