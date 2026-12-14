#!/usr/bin/env bash
# Run outside the checkout so a missing module in the wheel cannot be masked.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python -m build --no-isolation --wheel --outdir "$scratch" "$root"
python -m venv "$scratch/env"
cd "$scratch"
env/bin/python -m pip install --no-index ./*.whl
env/bin/agentlab --verify "$root/fixtures/golden.json"
env/bin/agentlab --replay "$root/fixtures/golden.json" --policy stable > stable.json
env/bin/agentlab --verify stable.json
env/bin/agentlab --benchmark
diff -u "$root/fixtures/benchmark.json" reports/benchmark/summary.json
