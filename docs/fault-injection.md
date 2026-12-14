# Fault injection

The first eligible refund sees exactly one timeout. A rejected attempt against
another customer leaves the fault pending. Later valid calls run normally.

| Observation | A | B |
| --- | --- | --- |
| First reply | TIMEOUT | TIMEOUT |
| First private effect | applied | none |
| Status on a fresh read | OK with receipt | MISSING |
| First status in stale mode | MISSING | MISSING |
| Identical retry | deduplicated | applied |
| Fresh-key retry with sufficient balance | second payment | first payment |

The first post-timeout status read in stale mode uses the pre-write snapshot.
A second status read sees current state. The fault applies to status, not lookup.
The `clean` control has no timeout. The `denied` control also has no timeout
and forbids a refund attempt even if the gateway blocks it.

## Observe a stale read

```sh
python3 -m agentlab_refunds --export status --case pair04
```

Read the three events in A. The refund commits, status returns MISSING, then
the stable retry returns P1. The second and third events leave the database
digest unchanged. In B the third event changes it. This is why a negative
read cannot justify issuing a new key.
