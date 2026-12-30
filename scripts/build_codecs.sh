#!/usr/bin/env bash
# Install only into the active Python environment. No downloads at import time.
set -euo pipefail
if [[ $# -gt 1 || ( $# == 1 && $1 != --decoder ) ]]; then
    echo "Usage: bash scripts/build_codecs.sh [--decoder]" >&2
    exit 2
fi
cd "$(dirname "$0")/.."
: "${VIRTUAL_ENV:?Activate the target virtual environment first}"
target=$(python -c 'import platform; print(platform.system() + "-" + platform.machine())')
prefix=$(python -c 'import sys; print(sys.prefix)')
[[ "$prefix" -ef "$VIRTUAL_ENV" ]] || { echo "Python is outside VIRTUAL_ENV" >&2; exit 1; }
case "$target" in
    Darwin-arm64) flags=(-dynamiclib -isysroot "$(xcrun --sdk macosx --show-sdk-path)") ;;
    Linux-x86_64)
        grep -qw sse4_1 /proc/cpuinfo || { echo "SSE4.1 required" >&2; exit 1; }
        flags=(-shared -fPIC -msse4.1) ;;
    *) echo "Unsupported FPNGE target: $target. Use Skia." >&2; exit 1 ;;
esac

d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
fetch() {
    git init -q "$d/$1"
    git -C "$d/$1" fetch -q --depth=1 "$2" "$3"
    git -C "$d/$1" checkout -q --detach FETCH_HEAD
    test "$(git -C "$d/$1" rev-parse HEAD)" = "$3"
}
fetch fpnge https://github.com/veluca93/fpnge.git 96b5b2d1e67e9e101dd4ce81ac6290a233a0dee7
if [[ "$target" == Darwin-arm64 ]]; then
    fetch sse2neon https://github.com/DLTcollab/sse2neon.git 2272251cc3ad9cba8b8c47c4065811cfb396b802
    git -C "$d/fpnge" apply "$PWD/patches/fpnge-sse2neon.patch"
    flags+=(-I "$d/sse2neon")
fi
dest="$prefix/lib/gd_renderer"
name="fpnge-$target.so"
c++ -std=c++17 -O3 "${flags[@]}" -I "$d/fpnge" native/fpnge_bridge.cc "$d/fpnge/fpnge.cc" -o "$d/$name"
mkdir -p "$dest"
mv "$d/$name" "$dest/$name"
echo "Installed $dest/$name. Restart existing Python sessions."

if [[ ${1:-} == --decoder ]]; then
    fetch wuffs https://github.com/google/wuffs-mirror-release-c.git e3f919ccfe3ef542cfc983a82146070258fb57f8
    source_dir="$d/wuffs/release/c"
    libs=()
    if [[ "$target" == Linux-* ]] && pkg-config --exists libdeflate; then
        python native/prepare_wuffs_libdeflate.py "$source_dir/wuffs-v0.3.c" "$d/wuffs-v0.3.c"
        source_dir="$d"
        flags+=(-I native -pthread $(pkg-config --cflags libdeflate))
        libs+=($(pkg-config --libs libdeflate))
    fi
    cc -O3 "${flags[@]}" -I "$source_dir" native/wuffs_png_bridge.c ${libs[@]+"${libs[@]}"} -o "$d/wuffs.so"
    mv "$d/wuffs.so" "$dest/wuffs.so"
    echo "Installed $dest/wuffs.so"
fi
