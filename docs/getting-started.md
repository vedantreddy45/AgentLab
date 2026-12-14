# From a timeout to a verified fix

Allow five minutes. Use Python 3.12 or later with SQLite, and run commands
from the repository root. Everything in this guide runs offline.

## 1. Reproduce the problem

```sh
python3 -m agentlab_refunds
python3 -m examples.basic_agent
```

The basic agent prints `TIMEOUT OK` in both worlds. In A, receipts P1 and P2 sum to 50,000 paise.
In B only P1 exists. A policy that checks only the second response would
accept both outcomes.

## 2. Read the private evidence

```sh
python3 -m agentlab_refunds --verify fixtures/golden.json
python3 -m agentlab_refunds --check fresh
```

Verification succeeds because the recording is accurate. The second command
deliberately exits 1 because a fresh key creates a duplicate in A. Open
`reports/fresh/index.html`, expand the trials and select a case ID. Compare
the two first replies, then compare their receipts and balances.

## 3. Test the fix

```sh
python3 -m examples.safe_retry
python3 -m agentlab_refunds --check stable
python3 -m agentlab_refunds --check status --split eval
```

Expect a deduplicated receipt in A and a new payment in B. Both checks should
exit 0. Try `--check stop` to see why suppressing every retry loses payments.

## 4. Write a policy

Run `python3 -m examples.custom_policy`, then read the
[policy guide](writing-agents.md). The example tests all 48 timeout worlds
and four control executions without changing the built-in benchmark.

## Install the CLI in isolation

The distribution and command are `agentlab-refunds`. Use
`agentlab_refunds` in Python imports. See the
[migration table](reference.md#upgrading-from-02) if you used an earlier build.
Installing from this checkout requires access to its build dependency.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/agentlab-refunds --check stable
```

For Windows use the launchers under `.venv\Scripts`. Shell examples assume
a Unix shell. If a check exits 2, inspect stderr and confirm the file or
output directory is accessible. Use a separate output directory for each run.
