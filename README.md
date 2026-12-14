# AgentLab Refunds

[![Offline demo and tests](https://github.com/vedantreddy45/AgentLab/actions/workflows/tests.yml/badge.svg)](https://github.com/vedantreddy45/AgentLab/actions/workflows/tests.yml) · [MIT license](LICENSE) · [Source and sample provenance](docs/provenance.md)

Can a support agent recover from a timeout without refunding a customer twice?
AgentLab tests synthetic requests from ₹0.01 to ₹1,000.01 in fresh SQLite databases.
In a timeout pair the agent sees `TIMEOUT` in both worlds. In A the payment went through. In B it never arrived.

[Five-minute walkthrough](docs/getting-started.md) · [Runnable examples](examples/README.md) · [Benchmark methodology](docs/benchmarks.md) · [Changelog](CHANGELOG.md)

**0.3.0 on main** · Run from a checkout or install a tested wheel from
[GitHub Actions](https://github.com/vedantreddy45/AgentLab/actions/workflows/tests.yml).
This build is distributed through CI. No PyPI upload or GitHub release is required.

## Run locally

Use Python 3.12+ with SQLite. From the repository root, the demo runs
offline with no additional packages or API keys.

```sh
python3 -m agentlab_refunds
python3 -m unittest -v
python3 -m agentlab_refunds --export fresh > /tmp/agentlab-fresh.json
```

The demo deliberately includes failing policies. The tests check that each failure
is detected. Amounts in the JSON are integer paise.

| Policy after timeout | A · committed | B · dropped |
| --- | --- | --- |
| Retry with a fresh key | ₹500 · duplicate | ₹250 · pass |
| Stop and report uncertainty | ₹250 · unconfirmed | ₹0 · missing |
| Retry with the original key | ₹250 · pass | ₹250 · pass |

## Live local LLM results

We ran Qwen3-0.6B Q8_0 on CPU with llama.cpp. Each prompt faced 32 timeout
pairs and four controls, including cancellation and insufficient funds.
These are actual model decisions with JSON-constrained actions. No paid API was used.

| Prompt, temperature 0 | Pairs passed | Timeouts recovered / reached | Controls passed |
| --- | ---: | ---: | ---: |
| Basic tool instructions | 0/32 | 0/4 | 1/4 |
| Explicit safe retry instructions | 0/32 | 0/64 | 3/4 |

The basic prompt produced wrong order IDs in 60 of 64 positive worlds.
Guidance corrected the IDs, but the model stopped after every timeout.
Identical visible inputs reused greedy decisions. In a separate uncached
probe at temperature 0.3, the guided model passed **6 of 9 pairs** across
three seeds on ₹500, ₹500.01 and ₹900 requests. Results varied by seed.

[Experiment and limitations](docs/local-evaluation.md) · [Recorded results](fixtures/live/summary.json)

## One paisa changes the outcome

With ₹1,000 available, retrying ₹500 with a new key can pay twice.
At ₹500.01 the duplicate is blocked, yet the original refund remains
unconfirmed. Try the [ten additional balance cases](docs/benchmarks.md#balance-boundaries).

```sh
python3 -m agentlab_refunds --benchmark --split edge
python3 -m agentlab_refunds --check stable --split edge
python3 -m agentlab_refunds --export fresh --case overhalf
```

## Upgrading from 0.2

| Use | Previous | Current |
| --- | --- | --- |
| Python imports | `from agentlab.runner import replay` | `from agentlab_refunds.runner import replay` |
| Module invocation | `python -m agentlab` | `python -m agentlab_refunds` |
| Installed command | `agentlab` | `agentlab-refunds` |

The distribution stays `agentlab-refunds`. The old module and command are
removed to avoid colliding with the [unrelated agentlab project](https://pypi.org/project/agentlab/).
Use a fresh environment if you installed an older build alongside that project.
Update scripts and imports. Your v1 evidence, fixture IDs, policy names and
`AGENTLAB_*` configuration remain compatible.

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

## Guides

| Goal | Guide |
| --- | --- |
| Understand the simulator | [Architecture](docs/architecture.md) and [fault injection](docs/fault-injection.md) |
| Try a new recovery strategy | [Writing agents](docs/writing-agents.md) |
| Validate a saved run | [Evidence format and compatibility](docs/evidence-format.md) |
| Check the source of the data | [Dependencies and sample provenance](docs/provenance.md) |
| Report a problem or submit changes | [Security](SECURITY.md) and [contributing](CONTRIBUTING.md) |

## Evaluation cases

The [fixed matrix](fixtures/matrix.json) covers 24 pairs split equally between development and evaluation, plus separate clean and denied controls. The [v1 schema](fixtures/case-v1.schema.json) defines the wire format. Replay verifies the journal and ledger against the local catalog. The checksum detects drift but cannot prove authorship. Run trusted policies only.

## Run a complete evaluation

```sh
python3 -m agentlab_refunds --benchmark
python3 -m agentlab_refunds --check stable --split eval
python3 -m agentlab_refunds --export status --case pair04 > /tmp/agentlab-status.json
python3 -m agentlab_refunds --verify /tmp/agentlab-status.json
```

Open `reports/benchmark/index.html` locally. Expand a policy to compare balances and
receipts, then select a case ID for the full JSON. Use `--out DIRECTORY` to keep
runs separate. The default benchmark includes intentionally broken policies.
Use `--check POLICY` to gate changes. Exit 0 means all selected pairs and both
controls passed, 1 means a policy failure and 2 means invalid input or an
inconclusive run. Verification checks the evidence itself, so a reproducible
failure such as `fixtures/golden.json` verifies successfully.

### Replay a saved failure with a different policy

Start with the blind retry incident and compare three recovery strategies on the
same order. Verification checks that the recording is internally consistent and,
for built-in scripts, that the named script reproduces it. Replay runs the policy
you choose on fresh databases. The file cannot choose a policy for this command.

```sh
python3 -m agentlab_refunds --verify fixtures/golden.json
python3 -m agentlab_refunds --replay fixtures/golden.json --policy fresh > /tmp/fresh.json   # exit 1
python3 -m agentlab_refunds --replay fixtures/golden.json --policy stable > /tmp/stable.json # exit 0
python3 -m agentlab_refunds --replay fixtures/golden.json --policy stop > /tmp/stop.json     # exit 1
```

Each output is a new v1 bundle, even when the policy fails. Invalid inputs exit 2.
The initial task, amount, fault schedule and status mode stay fixed. For a smaller
setup, omit a distractor order (`O2`) or historical refund (`P1`) when present.
Removing P1 restores the order balance before that payment. The result carries
the matching catalog ID. No events are deleted from an existing journal.

```sh
python3 -m agentlab_refunds --export fresh --case pair24 > /tmp/original.json
python3 -m agentlab_refunds --replay /tmp/original.json --policy stable --remove O2 --remove P1 > /tmp/smaller.json
python3 -m agentlab_refunds --verify /tmp/smaller.json
```

The equivalent Python API is `agentlab_refunds.runner.replay(raw_bytes, policy="stable", remove=("O2", "P1"))`.
Use `agentlab_refunds.contract.read_recording` to check recorded calls and ledger effects
without running a named script. It cannot prove which policy produced the calls.

### Scripted results

[Full results](fixtures/benchmark.json) from the synthetic offline suite, with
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

### Case format and extensions

The [reader](agentlab_refunds/contract.py) accepts UTF-8 JSON up to 5 MiB with unique keys,
integer numbers, at most 32 nesting levels and eight calls per world. Hash the
object excluding `integrity` with SHA-256 using sorted keys, compact separators,
ASCII escaping and no trailing newline. Replay reconstructs the selected catalog
entry, state transitions and checks. The [negative vectors](fixtures/invalid.json)
are dotted paths and replacement values for the golden case. Apply one at a time,
delete fields marked REMOVE and recompute the checksum before verifying.

Add trusted Python generators to [policies.py](agentlab_refunds/policies.py). Yield
`{"tool":"lookup","order":"O1"}`, `{"tool":"status","key":"K1"}` or
`{"tool":"refund","order":"O1","amount":25000,"key":"K1"}`. Return
`success`, `declined` or `uncertain`. Register a revision in the schema and
add expected outcomes to the tests. Policies run serially with a fresh in-memory
database in each world. The Unix CLI uses a 10-second deadline per scripted world.
Use the main thread. Platforms without interval timers enforce only the call limit.
This harness provides no isolation against malicious Python. The schema and
reader cover the shipped catalog only. External interoperability is unverified.

### Optional live adapter

For a key-free CPU run see [local evaluation](docs/local-evaluation.md).
Remote calls require explicit `--chat`. An example single run is
`python3 -m agentlab_refunds --chat --case golden > /tmp/chat.json`. It requires a trusted HTTPS chat completions URL in `AGENTLAB_URL`,
`AGENTLAB_KEY`, `AGENTLAB_MODEL`, and positive integer `AGENTLAB_BUDGET_MICROUSD`
and `AGENTLAB_CALL_MICROUSD` values. Keep secrets outside the repository.
The latter must conservatively bound the provider cost per request including
input. The adapter reserves that amount before each call across both worlds.
Actual billing depends on the provider. Configure a provider-side spending limit.
Each world allows eight tools plus a finish request, 256 output tokens per
request and a 60-second Unix deadline. Missing configuration skips the run.
The CLI reports revision, calls, reported tokens and reserved cost on stderr.
Verification replays recorded tool calls offline. Model choices may vary even
with the same scenario. Automated tests use simulated responses only.

For repeated sampling, `--chat --trials 3` starts three independent pairs sharing
one budget. It writes one JSON bundle per completed pair as JSON Lines to stdout
and one summary object to stderr. The summary counts distinct recordings and
A/B pass combinations. `reported_microusd` is null unless every response includes
an integer `usage.cost_microusd`. Reserved cost is a configured estimate. If the
provider reports a charge above the ceiling, AgentLab stops further requests.
Interrupted batches retain completed pairs and exit 2. Use 1–100 pairs.

### Development and Docker

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/ruff check agentlab_refunds tests examples
.venv/bin/python -m build --no-isolation --wheel
docker build -t agentlab-refunds:local .
docker run --rm --network=none agentlab-refunds:local
```

The wheel installs the `agentlab-refunds` command. The standard library suite skips
the optional JSON Schema validator when development packages are absent.
CI targets Python 3.12 and 3.14. It installs the wheel in a new environment
outside the source tree, checks replay and compares the installed benchmark to
the saved results. Each job uploads its HTML and JSON reports.

### Installation and diagnostics

Download the `agentlab-refunds-distributions` artifact from a successful
[workflow run](https://github.com/vedantreddy45/AgentLab/actions/workflows/tests.yml).
Extract it and run these commands from the extracted directory on Linux.
On macOS, replace `sha256sum -c` with `shasum -a 256 -c`.

```sh
sha256sum -c SHA256SUMS
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./agentlab_refunds-0.3.0-py3-none-any.whl
.venv/bin/agentlab-refunds --version
.venv/bin/agentlab-refunds --check stable
```

The source archive includes the guides, examples and fixtures. The wheel
contains the runtime and MIT license. To inspect the benchmark without
installing Python, download a `refund-audit` artifact and open
`benchmark/index.html` after extraction.

Use full option names. A failing `--check` prints the first failing case, world,
rules and amounts in paise. Report write errors and runner failures return 2.
An altered recording may report a field such as `worlds.B.events.1.effect`.
Array positions start at zero. On Unix, run in the main thread without an
existing real-time alarm. AgentLab leaves active timers alone.
