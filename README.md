# AgentLab Refunds

AgentLab is an offline simulator for testing how AI agents handle payment failures. It uses synthetic orders and a local SQLite database. No real money moves.

## Should an agent retry a refund after a timeout?

A customer requests ₹500 back on a ₹1,000 order. The agent sends the refund and sees `TIMEOUT`. AgentLab runs the same request twice, each time with a fresh database.

| What happened | If the agent stops | If it retries with a new key |
| --- | --- | --- |
| The payment went through, but the reply was lost | ₹500 paid, unconfirmed | ₹1,000 paid |
| The request never reached the ledger | ₹0 paid | ₹500 paid |

Both attempts look identical to the agent. In AgentLab, repeating the same request with **the original key** returns the existing receipt or issues the missing refund once. This is called idempotency.

## Try it

From the repository root, run the demo with Python 3.12+ and SQLite. No API key or extra packages are needed.

```sh
python3 -m agentlab_refunds
```

Compare `fresh` and `stable` to see what changing the key does. Then compare `half` and `overhalf`. At ₹500.01, the remaining balance blocks a second refund, but the agent still has no receipt for the first one.

AgentLab checks both **what changed in the ledger** and **what the agent can prove from the replies it saw**. You can test a Python policy or a language model against the same failures and replay the recorded decisions.

[Guided walkthrough](docs/getting-started.md) · [Write an agent](docs/writing-agents.md) · [Architecture](docs/architecture.md) · [Local model results](docs/local-evaluation.md) · [MIT license](LICENSE)
