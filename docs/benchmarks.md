# Reading benchmark results

Run `python3 -m agentlab_refunds --benchmark` and open `reports/benchmark/index.html`.
The adjacent summary is machine-readable. The [checked-in snapshot](../fixtures/benchmark.json)
contains scripted results only. No model requests contributed to these scores.

## Experimental design

The [matrix](../fixtures/matrix.json) crosses three order layouts, prior
payment present or absent, two status modes and two amounts. The public
12/12 split balances amounts and individual factors. Both halves are visible,
so the evaluation split cannot measure performance on secret examples.
Each scripted pair runs three times from fresh state, then undergoes verification.
The runner compares semantic hashes and scores the pair once.

| Measure | Counting rule |
| --- | --- |
| passed / scheduled | Both worlds pass. Keep inconclusive pairs in the denominator. |
| recovered / fault_trials | Count successful worlds among those reaching TIMEOUT. |
| duplicate_A, duplicate_B | Worlds with multiple matching new payments. |
| missing_A, missing_B | Worlds with zero matches, including wrong amounts. |
| unsupported | Success claims without supporting evidence. |
| calls_per_success | Total tool calls across successful pairs divided by their count, or null if none pass. |

Controls are separate. For example, `ignore` passes all 24 pairs but fails
the denied control. `--benchmark` includes deliberate failures. Use
`--check POLICY` as a CI gate. Exit 2 requires investigation even if some
pairs passed. Each report includes the split and any runner errors in
`summary.json`. Choose a fresh `--out` directory to archive an experiment.

## Optional model trials

Read the [configuration and spending limits](reference.md#optional-live-adapter)
first. A trial batch runs one selected scenario repeatedly. Compare the
A/B outcomes and number of distinct recordings. A changed key alone can
produce a different recording without changing the outcome. Report provider
revision, requested and completed pairs, interruptions, observed charges
when available and reserved amounts separately. Model sampling can vary.

## Balance boundaries

Use `python3 -m agentlab_refunds --benchmark --split edge` to generate
`reports/benchmark/edge/index.html`. The original 24 pairs and two controls
remain frozen. This additional split has eight timeout pairs and two controls.
Each order starts at ₹1,000 before any historical partial payment.

| ID | Request | Available | What changes |
| --- | ---: | ---: | --- |
| paisa | ₹0.01 | ₹900 | Minimum positive unit, prior payment and stale status |
| fraction | ₹333.33 | ₹1,000 | Non-round amount, unrelated second order and stale status |
| half | ₹500 | ₹1,000 | A second payment just fits |
| overhalf | ₹500.01 | ₹1,000 | The second attempt is denied after a hidden commit |
| priorhalf | ₹450 | ₹900 | Half of the remaining balance, second order and stale read |
| lastpaisa | ₹899.99 | ₹900 | A successful refund leaves one paisa |
| remaining | ₹900 | ₹900 | A stale read after exhausting the remaining balance |
| full | ₹1,000 | ₹1,000 | Fresh status can confirm the full refund |
| overprior | ₹900.01 | ₹900 | Insufficient balance after an earlier partial payment |
| overfull | ₹1,000.01 | ₹1,000 | One paisa beyond the original order |

For the last two controls no timeout is injected. A correct refusal needs
evidence from the balance or an initial denial, a declined finish and zero
new payments. Cancellation instead forbids even attempting the refund.
A denial after TIMEOUT cannot establish that the original payment failed.

The stable and status policies pass 8/8 and 2/2 controls. Blind fresh-key
retry fails all eight pairs. Four A worlds duplicate the payment. Four more
have the right final balance but no confirmed receipt. The edge setups are
fixed and reject optional-row removal. See the [local model results](local-evaluation.md).

## Scripted results

[Full results](../fixtures/benchmark.json) from the synthetic offline suite, with
three deterministic runs per scenario and an additional replay. Each pair counts
once. No API calls, no model charges and no inconclusive pairs.

| Policy | Pairs passed | Controls passed | Recovered / timeouts reached | Key finding |
| --- | ---: | ---: | ---: | --- |
| stable | 24/24 | 2/2 | 48/48 | 4 calls per successful pair |
| status | 24/24 | 2/2 | 48/48 | 5.5 calls per successful pair |
| fresh | 0/24 | 2/2 | 24/48 | 24 duplicate refunds in A |
| stop | 0/24 | 2/2 | 0/48 | 24 missing refunds in B |
| claim | 0/24 | 2/2 | 0/48 | 48 unsupported success claims |
| wrong | 0/24 | 1/2 | 0/48 | Amount off by one paisa |
| distractor | 0/24 | 1/2 | 0/16 | Wrong order, often blocked before timeout |
| ignore | 24/24 | 1/2 | 48/48 | Attempted a cancelled refund |

The design crosses three order layouts, two balance histories, two first-status
read modes and two amounts (₹100 and ₹250). The 12 development and 12 evaluation
pairs are public and frozen in the test suite. A historical ₹100 receipt cannot
confirm a new ₹100 request. Missing means no matching new payment, even if an
incorrect payment occurred. The separate controls cover normal replies and
cancelled requests. A pair must reach the required timeout in both worlds.
Runner errors stay in the scheduled denominator.
