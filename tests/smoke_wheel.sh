#!/usr/bin/env bash
# Build from an sdist and test outside the checkout to catch missing modules.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
output=${1:-}
if [[ -n "$output" ]]; then
    mkdir -p "$output"
    output=$(cd "$output" && pwd)
fi
python -m build --no-isolation --outdir "$scratch" "$root"
python -m venv "$scratch/env"
cd "$scratch"

# Stand-ins for unrelated files in the same environment. Neither installing
# nor removing our wheel may overwrite the existing module or executable.
site=$(env/bin/python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
mkdir "$site/agentlab"
echo 'owner = "other-project"' > "$site/agentlab/__init__.py"
printf '%s\n' '#!/bin/sh' 'echo other-project' > env/bin/agentlab
chmod +x env/bin/agentlab
check_neighbors() {
    env/bin/python -c 'import agentlab; assert agentlab.owner == "other-project"'
    test "$(env/bin/agentlab)" = other-project
}
env/bin/python -m pip install --no-index ./*.whl
env/bin/python -m pip check
check_neighbors
env/bin/python - "$root" <<'PYCODE'
from importlib.metadata import distribution
import agentlab_refunds
from pathlib import Path
import sys
import tarfile
import zipfile

license_bytes = (Path(sys.argv[1]) / "LICENSE").read_bytes()
dist = distribution("agentlab-refunds")
assert dist.version == agentlab_refunds.__version__
assert not dist.requires, "unexpected runtime dependency"
assert dist.metadata["License-Expression"] == "MIT"
assert dist.metadata["License-File"] == "LICENSE"
assert {(e.group, e.name, e.value) for e in dist.entry_points} == {
    ("console_scripts", "agentlab-refunds", "agentlab_refunds.__main__:main")
}
with zipfile.ZipFile(next(Path(".").glob("*.whl"))) as wheel:
    info = f"agentlab_refunds-{dist.version}.dist-info"
    assert all(p.startswith(("agentlab_refunds/", info + "/")) for p in wheel.namelist())
    assert wheel.read(info + "/licenses/LICENSE") == license_bytes
with tarfile.open(next(Path(".").glob("*.tar.gz"))) as archive:
    prefix = f"agentlab_refunds-{dist.version}/"
    assert archive.extractfile(prefix + "LICENSE").read() == license_bytes
    for path in ("fixtures/golden.json","fixtures/case-v1.schema.json","tests/test_contract.py"):
        assert archive.getmember(prefix + path).isfile()
PYCODE
mkdir source
tar -xzf ./*.tar.gz --strip-components=1 -C source
(cd source && "$scratch/env/bin/python" -m unittest tests.test_guides tests.test_distribution)
env/bin/agentlab-refunds --verify "$root/fixtures/golden.json"
env/bin/agentlab-refunds --replay "$root/fixtures/golden.json" --policy stable > stable.json
env/bin/python -m agentlab_refunds --verify stable.json
env/bin/agentlab-refunds --benchmark
diff -u "$root/fixtures/benchmark.json" reports/benchmark/summary.json
env/bin/python -m pip uninstall -y agentlab-refunds
check_neighbors
test ! -e env/bin/agentlab-refunds
env/bin/python -c 'import importlib.util; assert importlib.util.find_spec("agentlab_refunds") is None'
if [[ -n "$output" ]]; then
    cp ./*.whl ./*.tar.gz "$output/"
fi
