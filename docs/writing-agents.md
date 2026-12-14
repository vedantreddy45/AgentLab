# Writing a refund policy

Start with the runnable [custom policy](../examples/custom_policy.py).
A policy is a Python generator. It receives one task, yields a dictionary
for each tool request, receives a reply and returns a final status.

| Tool | Arguments | Visible outcomes |
| --- | --- | --- |
| lookup | order | OK with balance, or MISSING |
| refund | order, amount, key | OK with receipt, TIMEOUT, DENIED or CONFLICT |
| status | key | OK with receipt, or MISSING |

Use the task's `request` as a stable key across retries. Use integer paise
from 1 through 2⁶³ − 1. Identifiers contain 1–64 ASCII letters, digits,
underscores or hyphens. The gateway rejects unknown fields and boolean amounts.
The customer identity comes from the task.

Return `success` only after a receipt or positive status for this request,
`declined` for a cancelled request, and `uncertain` when evidence is insufficient.
Returning after the eighth tool is allowed. A ninth tool is rejected before
execution. A missing status can be stale.

## Try a mutation

Change the retry in a local copy of the example to use a different key.
World A should now fail `exactly_one`. Restore the original key and rerun.
A different amount with an already committed key causes a conflict.

## Run without registering a new policy

```python
from examples.custom_policy import refund_once
from agentlab_refunds.simulator import run

for world in "AB":
    print(world, run(refund_once, world)["verdict"])
```

This API is for trusted, local experiments. For a new built-in policy add a
registry entry, tests for both worlds and controls, an evidence revision and
a reviewed schema and benchmark update. Existing revisions must keep their
meaning. Never load a Python entry point from evidence.
