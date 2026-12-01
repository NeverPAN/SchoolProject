#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "usage: bash $0 COLMAP_CONDA_PREFIX OUTPUT_DIRECTORY" >&2
    exit 2
fi

prefix="$(realpath "$1")"
mkdir -p "$2"
output="$(realpath "$2")"
scripts="$(cd "$(dirname "$0")" && pwd)"
build="$(mktemp -d "$output/.poisson-build.XXXXXXXX")"
trap 'rm -rf -- "$build"' EXIT

# The helper is linked against exactly the library shipped with this COLMAP build.
metadata="$prefix/conda-meta/colmap-3.13.0-cuda_129h1e19e12_4.json"
library="$prefix/lib/libcolmap_poisson_recon.a"
engine="$prefix/bin/colmap"
if [[ ! -f "$metadata" || ! -f "$library" || ! -x "$engine" ]]; then
    echo "Expected the pinned COLMAP 3.13.0 CUDA conda package" >&2
    exit 1
fi
read -r engine_sha _ < <(sha256sum "$engine")
# Retain the legacy libm ABI already used by the conda executable.
for symbol in __logf_finite __log_finite __exp2_finite __pow_finite __acos_finite; do
    printf '%s %s@GLIBC_2.15\n' "$symbol" "$symbol"
done > "$build/math-versions.txt"
objcopy --redefine-syms "$build/math-versions.txt" "$library" "$build/poisson.a"
g++ -O2 -DSCHOOLPROJECT_COLMAP_SHA256="\"$engine_sha\"" "$scripts/colmap_poisson_helper.cpp" \
    "$build/poisson.a" -fopenmp -L"$prefix/lib" -Wl,-rpath,"$prefix/lib" \
    -o "$build/colmap-poisson-helper"
"$build/colmap-poisson-helper" --version
mv -- "$build/colmap-poisson-helper" "$output/colmap-poisson-helper"
sha256sum "$library" "$output/colmap-poisson-helper"
