# Changelog

These entries describe repository milestones. They do not imply a package
publication or tagged release.

## 0.3.0 · unreleased

- Add ten one-paisa and balance boundary scenarios as a separate edge split,
  preserving the original 24 pairs. The catalog now includes ten additional
  IDs. Older readers will reject those IDs until updated.
- Add local llama.cpp evaluation over a private Unix socket. Publish the
  [model results](docs/local-evaluation.md) and replay the recorded calls in CI.


- **Breaking change.** Import `agentlab_refunds` and use the
  `agentlab-refunds` command. The previous `agentlab` import and executable
  are removed. Existing v1 evidence and benchmark results remain compatible.
- Adopt the MIT license and include its full text in both distributions.
- Make the tested wheel, source archive and SHA-256 checksums available from
  GitHub Actions. This does not publish a package to PyPI.


- Require full CLI flags and validate integer trial and spending limits.
- Reject malformed tool identifiers and reflected credentials in provider
  revisions and recorded tool arguments.
- Identify the first failing case and the location of inconsistent evidence.
  Return exit 2 for report write failures and runner errors.
- Preserve active process timers and reject invalid evaluation splits.
- Add source archive checks, guides and runnable examples.

## 0.2.0 development milestone

- Replay saved evidence using an explicitly selected policy.
- Support repeated chat pairs with a shared budget and outcome summaries.
- Check installation outside the source tree on Python 3.12 and 3.14.

## 0.1.0 development milestone

- Introduce the SQLite simulator, two timeout worlds and v1 evidence.
- Exercise eight scripted policies across 24 pairs and two controls.
- Generate HTML and JSON reports and run offline checks in Docker and CI.
