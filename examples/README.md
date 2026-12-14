# Offline examples

Run these commands from the repository root with Python 3.12 or newer.

| Command | What to look for |
| --- | --- |
| `python3 -m examples.basic_agent` | [Blind retry](basic_agent.py) gets two receipts in A and one in B. |
| `python3 -m examples.safe_retry` | [Stable retry](safe_retry.py) recovers P1 in both worlds. |
| `python3 -m examples.custom_policy` | [Request-scoped retry](custom_policy.py) checks authorization and balance across 52 executions. |

The first example intentionally demonstrates a broken agent. For a failing
CI exit code use `python3 -m agentlab_refunds --check fresh`. For a passing reference
use `python3 -m agentlab_refunds --check stable`. See the [guide](../docs/writing-agents.md)
to design a different strategy.
