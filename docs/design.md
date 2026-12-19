# ADR 1 · Acknowledge the database write before settlement

A successful request inserts one row keyed by the client UUID. Repeating the same key and amount returns the same identifier. A conflicting amount returns 409. PostgreSQL serializes concurrent writes to the same key. A row with published=false is the outbox entry. This avoids committing a transfer without a record of the outstanding publish.

```mermaid
sequenceDiagram
    participant C as Load client
    participant A as API
    participant P as PostgreSQL
    participant W as Worker
    participant B as Redpanda
    C->>A: POST id and cents
    A->>P: Insert or verify existing amount
    P-->>A: Commit
    A-->>C: 202
    W->>P: Lock up to 100 unpublished rows
    W->>B: Publish identifiers
    B-->>W: Acknowledge
    W->>P: Mark published
    B->>W: Consume batch
    W->>P: Mark processed if still pending
    W->>B: Commit offsets
```

## Trade-offs

Publishing inside a transaction holds row locks while the broker responds. A crash after broker acknowledgement but before the transaction commits can replay the message. The consumer sets an idempotent flag before committing offsets. External side effects would need their own idempotency keys. Replacing the ephemeral broker can lose acknowledged messages, so the single-node lab cannot guarantee eventual delivery under storage loss.

Each replica admits up to twelve active handlers. Beyond that limit it rejects immediately. The database pool holds at most ten connections. A Redis miss falls back to the risk service. A cache outage therefore increases downstream load. A stale cache can serve an old policy for two seconds. There is no gateway or external routing layer in this local deployment.

## Rollout decision

Require p99 below 250 ms and fewer than 0.1% errors for the selected interval. Separately verify that the worker drains. Do not roll forward based only on a green latency chart. Start with shadow traffic and retain the previous deployment until the backlog and application-level reconciliation are clean. Roll back on duplicates, failed reconciliation or growing lag. Recheck after rollout because aggregate percentiles can mask short outages.
