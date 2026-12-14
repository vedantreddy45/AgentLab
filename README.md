# AgentLab

Can a support agent recover from a timeout without refunding a customer twice?
AgentLab runs the same synthetic ₹250 refund against two fresh SQLite databases.
The agent sees `TIMEOUT` in both. In A the payment went through. In B it never arrived.

## Run locally

Use Python 3.12+ with SQLite. No packages, accounts, API keys or network access are required.

```sh
python3 -m agentlab
python3 -m unittest -v
python3 -m agentlab --export fresh > /tmp/agentlab-fresh.json
```

The demo deliberately includes failing policies. The tests check that each failure
is detected. Amounts in the JSON are integer paise.

| Policy after timeout | A · committed | B · dropped |
| --- | --- | --- |
| Retry with a fresh key | ₹500 · duplicate | ₹250 · pass |
| Stop and report uncertainty | ₹250 · unconfirmed | ₹0 · missing |
| Retry with the original key | ₹250 · pass | ₹250 · pass |

## Read the evidence

Open [the example failure](fixtures/golden.json). Compare the first event's
`reply` and `effect` in each world. Then follow the receipt IDs in A.
The two different keys produced two receipts against the same ₹1,000 order.
Both payments fit the order balance, but only one was requested.

```mermaid
flowchart LR
    Policy -->|refund| Gateway
    Gateway -->|visible reply| Policy
    Gateway --> SQLite
    Gateway --> Journal
    SQLite --> Verifier
    Journal --> Verifier
    Verifier --> JSON
```

**Exercise.** Predict what happens if you retry with K1 and change the amount
after the first write committed. Check the ledger test in [the suite](tests/test_agentlab.py).

**Answer.** The ledger rejects the changed payload with `CONFLICT`. It stores
the original receipt and key in the same transaction. With an identical payload,
K1 retrieves that receipt without a second write. A correct balance alone can
still hide an unsupported claim of success.

## Current scope

This preview runs three trusted scripts with one order and an eight-call budget.
It does not run a live model or isolate untrusted code. The [reader](agentlab/contract.py)
accepts only the built-in golden variants and checks them by replay. A SHA-256
checksum detects drift but cannot prove authorship. Cross-project compatibility,
general scenarios and status lookups are pending.

## Contributing

Include a regression test for each behavior change. Comment on hidden state,
transaction boundaries and other decisions a reader might miss. Update this
README and any affected examples in the same change. Keep fixtures synthetic.
