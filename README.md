<div align="center">

# AgentLab Refunds

**A local study project for testing AI agents that move money**

Simulate a refund. Lose the reply. Find out whether the customer got paid twice.

[Quick start](#quick-start) · [How we built it](#how-we-built-it) · [Try the fix](#try-the-fix) · [Model experiment](docs/local-evaluation.md)

<sub>Python 3.12+ · SQLite · Synthetic payments · MIT</sub>

</div>

---

A customer asks for a ₹500 refund on a ₹1,000 order. The agent sends the request and sees `TIMEOUT`. **Should it try again?**

| What happened behind the scenes | If the agent stops | If it retries with a new payment key |
| --- | ---: | ---: |
| A · The payment went through, but the reply was lost | ₹500, unconfirmed | ₹1,000 paid |
| B · The request never reached the payment system | ₹0 paid | ₹500 paid |

The agent sees the same reply in both cases. Even a model that understands the request perfectly needs a way to check what happened or retry safely.

## Quick start

Run the demo from the project folder with Python 3.12+ and SQLite. It works offline without an API key or extra packages.

```bash
python3 -m agentlab_refunds
```

Find the `half` and `overhalf` rows. **Why does one paisa change the outcome?**

At ₹500, two refunds fit within the ₹1,000 balance. At ₹500.01, the second refund is denied. The customer gets the right amount in the second case, but the agent still has no receipt. This is why we check both the money moved and the evidence the agent saw.

## How we built it

We started with a deliberately broken retry rule. Once we could reproduce the bug with ordinary Python, we could test a model against the same conditions.

| Step | What we built and why | Code to read |
| --- | --- | --- |
| 1. Record the money | We stored orders and receipts in SQLite. We used integer paise so a one-paisa difference stays exact. | [Ledger.refund](agentlab_refunds/simulator.py) |
| 2. Make the timeout repeatable | We created two fresh databases from the same starting order. In A we saved the payment before hiding the reply. In B we dropped the request. | [Scenarios](agentlab_refunds/scenarios.py) · [run](agentlab_refunds/simulator.py) |
| 3. Swap the agent | A Python generator uses `yield` to send a tool call. The runner sends back only the visible reply. We can change the retry rule without changing the payment system. | [scripted](agentlab_refunds/policies.py) |
| 4. Check the outcome | We compared new receipts with the requested amount and checked whether the agent had evidence for its answer. We saved both histories so we could replay a failure. | [verify](agentlab_refunds/simulator.py) · [Replay](agentlab_refunds/runner.py) |

## Try the fix

Give each refund request a unique key. If the agent repeats the same request with the same key, the payment service returns the original receipt or makes the payment once. This property is called **idempotency**.

```bash
python3 -m examples.basic_agent
python3 -m examples.safe_retry
```

These examples use a ₹250 refund. The first prints `TIMEOUT OK` twice. Count the receipts and you'll see that A paid twice. In the second, look for `deduplicated` in A and `applied` in B. Both customers receive ₹250.

**Why did we save the key and the payment in one SQLite transaction?** If the payment survived a crash but the key disappeared, the next retry could pay again. [See the test that interrupts the transaction](tests/test_matrix.py).

## What did we learn from the model?

In our local Qwen3-0.6B experiment, clearer instructions fixed the order ID mix-up. The model still stopped after every timeout in the greedy run. [See how the results changed across seeds](docs/local-evaluation.md).

[Write your own agent](docs/writing-agents.md) · [Explore the architecture](docs/architecture.md) · [Command reference](docs/reference.md) · [License](LICENSE)
