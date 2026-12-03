#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 5 ]]; then
    echo "usage: bash $0 COLMAP_CONDA_PREFIX CUDA_TOOLKIT COLMAP_3_13_0_TARBALL BOOST_INCLUDE OUTPUT_DIRECTORY" >&2
    exit 2
fi

prefix="$(realpath "$1")"
cuda="$(realpath "$2")"
archive="$(realpath "$3")"
boost="$(realpath "$4")"
mkdir -p "$5"
output="$(realpath "$5")"
scripts="$(cd "$(dirname "$0")" && pwd)"
engine="$prefix/bin/colmap"

echo '03cae2ba2a7d1bb2fb19616894b1bf2d67b5bfd6df31b674efdb2be7612459a7  '"$engine" | sha256sum -c --status
echo '98a8f8cf6358774be223239a9b034cc9d55bf66c43f54fc6ddea9128a1ee197a  '"$archive" | sha256sum -c --status
test -f "$prefix/conda-meta/colmap-3.13.0-cuda_129h1e19e12_4.json"
if ! "$cuda/bin/nvcc" --version | grep -Fq 'V12.9.86'; then
    echo 'Expected the verified CUDA Toolkit 12.9.86' >&2
    exit 1
fi
compiler="${CXX:-g++}"
if [[ "$("$compiler" -dumpfullversion)" != 11.* ]]; then
    echo 'Expected GCC 11' >&2
    exit 1
fi
read -r engine_sha _ < <(sha256sum "$engine")

build="$(mktemp -d "$output/.ncc-build.XXXXXXXX")"
trap 'rm -rf -- "$build"' EXIT
tar -xzf "$archive" -C "$build"
source="$build/colmap-3.13.0/src"
kernel="$source/colmap/mvs/patch_match_cuda.cu"
patch --batch --forward "$kernel" "$scripts/colmap_ncc_pair.patch"

defines=(-DCOLMAP_CUDA_ENABLED -DGLOG_USE_GLOG_EXPORT -DGLOG_VERSION_MAJOR=0 -DGLOG_VERSION_MINOR=7)
headers=(-I "$source" -I "$prefix/include" -I "$prefix/include/eigen3" -I "$boost")
"$cuda/bin/nvcc" -O3 -DNDEBUG -std=c++17 -arch=sm_80 -ccbin "$compiler" \
    --expt-relaxed-constexpr --use_fast_math -Xcompiler=-fPIC -Xptxas=-v \
    "${defines[@]}" "${headers[@]}" -c "$kernel" -o "$build/paired.o"
"$compiler" -O3 -DNDEBUG -std=c++17 "${defines[@]}" "${headers[@]}" \
    -DSCHOOLPROJECT_COLMAP_SHA256="\"$engine_sha\"" \
    "$scripts/colmap_ncc_pair.cpp" "$build/paired.o" -o "$build/colmap-ncc-pair" \
    -L "$prefix/lib" -Wl,-rpath,"$prefix/lib",-rpath-link,"$prefix/lib" \
    -Wl,--start-group \
    -lcolmap_mvs_cuda -lcolmap_mvs -lcolmap_util_cuda -lcolmap_image \
    -lcolmap_sensor -lcolmap_scene -lcolmap_geometry -lcolmap_math -lcolmap_util -lcolmap_vlfeat \
    -Wl,--end-group \
    -l:libcudart.so.12 -l:libcurand.so.10 -lglog -lfreeimage -lsqlite3 \
    -lcurl -lcrypto -lQt5Core -lgomp -pthread
"$build/colmap-ncc-pair" --version
mv -- "$build/colmap-ncc-pair" "$output/colmap-ncc-pair"
sha256sum "$output/colmap-ncc-pair"
