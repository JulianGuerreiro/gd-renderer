#!/usr/bin/env bash
# Build from a fresh checkout so no libraries from an earlier build are reused.
set -euo pipefail
if [[ $(uname -s) != Linux || $EUID -eq 0 || -z ${VIRTUAL_ENV:-} ]]; then
    echo "Run as a non-root Linux user with an activated virtual environment." >&2
    exit 1
fi

renderer=$(cd "$(dirname "$0")/.." && pwd)
build_dir=$(mktemp -d)
echo "Skia source and build directory: $build_dir"
python -m pip install setuptools wheel "pybind11>=3.1" numpy
git clone --branch v144.1 --depth 1 https://github.com/skia-python/skia-python.git "$build_dir/skia-python"
cd "$build_dir/skia-python"
test "$(git rev-parse HEAD)" = e7ad2dd62486a1939976b86d5cbcabe5998be18f
git submodule update --init --depth 1 skia
test "$(git -C skia rev-parse HEAD)" = 2708a1b1540e59b8e3407405b0c991a5c7b69523
git apply "$renderer/patches/skia-python-144.1-lines.patch"
git -C skia apply "$renderer/patches/skia-144.1-line-height.patch"
# The upstream dependency sync installs the matching GN executable in skia/bin.
export PATH="$PWD/skia/bin:$PATH"
bash -e scripts/build_Linux.sh
unset SKIA_PATH SKIA_OUT_PATH
python setup.py bdist_wheel
python -m pip install --force-reinstall --no-deps dist/skia_python-144.1-*.whl
