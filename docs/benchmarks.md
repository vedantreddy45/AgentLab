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

Read the [configuration and spending limits](../README.md#optional-live-adapter)
first. A trial batch runs one selected scenario repeatedly. Compare the
A/B outcomes and number of distinct recordings. A changed key alone can
produce a different recording without changing the outcome. Report provider
revision, requested and completed pairs, interruptions, observed charges
when available and reserved amounts separately. Model sampling can vary.
