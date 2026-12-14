# AgentLab Refunds

An AI agent requests a ₹500 refund. The agent sees `TIMEOUT`.
**Should the agent try again?**

A timeout tells you the reply never arrived. The payment may already have
gone through. AgentLab simulates both possibilities and checks the ledger.

## Try it

From the project root, run the offline demo with Python 3.12+ and SQLite.

```sh
python3 -m agentlab_refunds
```

Look for the `half` and `overhalf` rows. Both start with ₹1,000 available.
Why does changing the refund by just one paisa change the outcome?

<details>
<summary>See the explanation</summary>

At ₹500, two payments fit. At ₹500.01, the second payment is denied.
That denial still leaves the agent unsure whether the first payment succeeded.

AgentLab’s payment service supports **idempotency**. Retry the same refund
with the same request key. If the first payment went through, the service
returns its receipt. If the request was dropped, the retry pays once.

</details>

## What did the model do?

With explicit retry instructions, Qwen3-0.6B reached all 64 timeouts in our
greedy run but stopped every time. [See the experiment and results](docs/local-evaluation.md).

[Try the fix](docs/getting-started.md) · [Write a policy](docs/writing-agents.md) · [Command reference](docs/reference.md) · [MIT license](LICENSE)
