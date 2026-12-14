# Contributing to AgentLab

Reproduce the behavior with a synthetic case first. For a bug report, include
the command, Python version, expected and observed ledger changes, and a
minimal redacted example. Follow the [security policy](SECURITY.md) for
sensitive issues. See the [MIT license](LICENSE) for project terms.

## Development setup

Use a fresh environment and Python 3.12 or newer. The runtime uses the
standard library. The following commands install the pinned development tools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q
ruff check agentlab_refunds tests examples
ruff format --check agentlab_refunds tests examples
bash tests/smoke_wheel.sh
```

## Before submitting a change

1. Add a regression test. For refund logic, exercise both timeout outcomes and
   the cancelled-request control. Mock all provider calls.
2. Explain new transaction boundaries, hidden state or recovery rules in code.
   Update the README, relevant guides, examples and unreleased changelog.
3. Run `python -m agentlab_refunds --check stable` and `python -m agentlab_refunds --check status`.
   Investigate unexpected differences from the [benchmark](fixtures/benchmark.json)
   before changing expected results.
4. Follow the [v1 compatibility policy](docs/evidence-format.md) when changing
   evidence. Include a migration path for breaking changes.
5. Describe user-visible behavior and test results in the pull request.
   Exclude credentials, customer data, provider transcripts and generated reports.
