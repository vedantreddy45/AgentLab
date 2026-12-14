# Package and sample provenance

## Runtime and distribution

The wheel contains the AgentLab Python modules and packaging metadata.
The project declares no third-party runtime dependencies. Python must include
SQLite. The optional Docker build uses the upstream `python:3.14.4-slim`
image. The source archive also carries the guides, examples, tests and fixtures.

The [MIT license](../LICENSE) covers the original AgentLab project.
The distribution and CLI use `agentlab-refunds`. The import path is
`agentlab_refunds` to avoid the [existing agentlab package](https://pypi.org/project/agentlab/).
CI tests installation and removal alongside an unrelated module and command
with the old name. This build has not been uploaded to PyPI.

## Development dependencies

The [pinned environment](../requirements-dev.txt) includes build, lint and
test packages. The following labels come from installed distribution metadata
reviewed on 14 December 2026. They describe those versions only.

| Metadata label | Packages |
| --- | --- |
| MIT | attrs, build, iniconfig, jsonschema, jsonschema-specifications, pluggy, pyproject_hooks, pytest, referencing, rpds-py, ruff, setuptools, wheel |
| BSD-2-Clause | Pygments |
| Apache-2.0 OR BSD-2-Clause | packaging |

Recheck metadata after dependency changes. Run `python -m pip check` and
`bash tests/smoke_wheel.sh` with the development environment activated.
The latter builds a wheel from the source archive and installs it without
index access in a clean environment.

## Synthetic fixtures

- [Scenarios](../agentlab_refunds/scenarios.py) creates the order, customer, history
  and request identifiers. The matrix is the ordered list of scenario fields.
- [Golden evidence](../fixtures/golden.json) comes from
  `python3 -m agentlab_refunds --export fresh`. Its integrity value is pinned in tests.
- [Invalid vectors](../fixtures/invalid.json) describe synthetic mutations
  for the reader. The schema describes the v1 catalog.
- [Benchmark results](../fixtures/benchmark.json) come from the offline
  `--benchmark` summary. Tests compare every linked case and the saved totals.
- Hosted chat tests use simulated provider responses. The [local experiment](local-evaluation.md)
  contains real CPU inference on synthetic tasks. Only structured actions and
  measurements are included. Model weights and binaries are excluded.
