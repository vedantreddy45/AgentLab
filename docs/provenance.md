# Package and sample provenance

## Runtime and distribution

The wheel contains the AgentLab Python modules and packaging metadata.
The project declares no third-party runtime dependencies. Python must include
SQLite. The optional Docker build uses the upstream `python:3.14.4-slim`
image. The source archive also carries the guides, examples, tests and fixtures.

The distribution name is `agentlab-refunds`. The import name `agentlab`
overlaps with an [unrelated project](https://pypi.org/project/agentlab/).
Use a separate environment. Registry ownership and a public package release
are pending. The project license is deferred until release.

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

- [Scenarios](../agentlab/scenarios.py) creates the order, customer, history
  and request identifiers. The matrix is the ordered list of scenario fields.
- [Golden evidence](../fixtures/golden.json) comes from
  `python3 -m agentlab --export fresh`. Its integrity value is pinned in tests.
- [Invalid vectors](../fixtures/invalid.json) describe synthetic mutations
  for the reader. The schema describes the v1 catalog.
- [Benchmark results](../fixtures/benchmark.json) come from the offline
  `--benchmark` summary. Tests compare every linked case and the saved totals.
- Chat tests use locally constructed provider responses. No live model
  performance claims are derived from these fixtures.
