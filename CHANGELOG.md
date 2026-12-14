# Changelog

These entries describe repository milestones. They do not imply a package
publication or tagged release.

## Unreleased

- Require full CLI flags and validate integer trial and spending limits.
- Reject malformed tool identifiers and reflected credentials in provider
  revisions and recorded tool arguments.
- Identify the first failing case and the location of inconsistent evidence.
  Return exit 2 for report write failures and runner errors.
- Preserve active process timers and reject invalid evaluation splits.
- Add the `agentlab-refunds` command, source archive checks, guides and examples.

## 0.2.0 development milestone

- Replay saved evidence using an explicitly selected policy.
- Support repeated chat pairs with a shared budget and outcome summaries.
- Check installation outside the source tree on Python 3.12 and 3.14.

## 0.1.0 development milestone

- Introduce the SQLite simulator, two timeout worlds and v1 evidence.
- Exercise eight scripted policies across 24 pairs and two controls.
- Generate HTML and JSON reports and run offline checks in Docker and CI.
