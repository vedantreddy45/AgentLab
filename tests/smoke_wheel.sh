#!/usr/bin/env bash
# Run outside the checkout so a missing module in the wheel cannot be masked.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
# The default build creates a source archive, then builds its wheel.
python -m build --no-isolation --outdir "$scratch" "$root"
python -m venv "$scratch/env"
cd "$scratch"
env/bin/python -m pip install --no-index ./*.whl
env/bin/python -m pip check
env/bin/python - <<'PYCODE'
from importlib.metadata import distribution
from pathlib import Path
import tarfile

dist = distribution("agentlab-refunds")
assert not dist.requires, "unexpected runtime dependency"
assert all(str(f).startswith(("agentlab/", "agentlab_refunds-", "../")) for f in dist.files)
with tarfile.open(next(Path(".").glob("*.tar.gz"))) as archive:
    names = {p.split("/",1)[-1] for p in archive.getnames()}
    for path in ("fixtures/golden.json","fixtures/case-v1.schema.json","tests/test_contract.py"):
        assert path in names, path
PYCODE
# Run the documented examples and link checks from the built source archive.
mkdir source
tar -xzf ./*.tar.gz --strip-components=1 -C source
(cd source && "$scratch/env/bin/python" -m unittest tests.test_guides)
env/bin/agentlab-refunds --verify "$root/fixtures/golden.json"
env/bin/agentlab --replay "$root/fixtures/golden.json" --policy stable > stable.json
env/bin/agentlab --verify stable.json
env/bin/agentlab --benchmark
diff -u "$root/fixtures/benchmark.json" reports/benchmark/summary.json
