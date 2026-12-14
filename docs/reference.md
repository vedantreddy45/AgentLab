# AgentLab command reference

[Architecture](architecture.md) · [Faults](fault-injection.md) · [Benchmarks](benchmarks.md) · [Evidence](evidence-format.md) · [Provenance](provenance.md) · [Security](../SECURITY.md) · [Contributing](../CONTRIBUTING.md) · [Changelog](../CHANGELOG.md)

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

## Optional live adapter

For a key-free CPU run see [local evaluation](local-evaluation.md).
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

## Development and Docker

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

## Installation and diagnostics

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
