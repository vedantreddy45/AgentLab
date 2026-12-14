# Architecture and trust boundaries

[Scenarios](../agentlab_refunds/scenarios.py) describe synthetic orders, prior payments
and a task. Each call to [run](../agentlab_refunds/simulator.py) creates a fresh SQLite
database. Worlds execute serially. Their initial balances and tasks are equal.

```mermaid
flowchart LR
  C[Catalog] --> R[Paired runner]
  R --> P[Policy]
  P -->|tool arguments| G[Gateway]
  G -->|public reply| P
  G --> L[(SQLite)]
  G --> J[Private journal]
  L --> V[Verifier]
  J --> V
  V --> E[Evidence and reports]
```

## What each component knows

- The policy receives a copy of the task and visible tool responses. It cannot
  choose the authenticated customer. A trusted Python policy still runs in
  the same process and can inspect memory.
- The gateway validates arguments, enforces ownership and available balance,
  injects the [scheduled fault](fault-injection.md) and records the actual effect.
- The ledger stores orders, payments and keys. A single write transaction
  checks the payload, updates the balance and records the receipt and key.
  A failed key insert rolls back the payment as well.
- The verifier compares new receipts with the requested order and amount,
  reconciles balances against prior history, examines attempted writes and
  checks whether the agent saw evidence supporting its final status.
- The report associates each result with a [replayable bundle](evidence-format.md).

The simulation covers serialized partial refunds only. Concurrent writers,
external payment providers, network partitions and arbitrary user-supplied
code are outside this model. No actual payments or customer data are used.
