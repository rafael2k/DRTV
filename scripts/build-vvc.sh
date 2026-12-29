#!/bin/bash
# Rebuild the upstream snapshots in an isolated prefix. No system install.
set -euo pipefail
prefix=$(realpath -m "${1:-$PWD/vvc-local}")
mkdir -p "$prefix"
work=$(mktemp -d "$prefix/src.XXXXXXXX")
for lib in vvdec vvenc; do
    extra=()
    case "$lib" in
        vvdec) extra=(-DVVDEC_INSTALL_VVDECAPP=ON)
               revision=87e001ab2f0620798143982fb32032834e5c8cd4 ;;
        vvenc) revision=529cef5f31baf6cf3cdd602c701e6314548164e7 ;;
    esac
    git init -q "$work/$lib"
    git -C "$work/$lib" fetch --depth 1 "https://github.com/fraunhoferhhi/$lib.git" "$revision"
    git -C "$work/$lib" checkout --detach FETCH_HEAD
    test "$(git -C "$work/$lib" rev-parse HEAD)" = "$revision"
    cmake -S "$work/$lib" -B "$work/$lib-build" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" \
        -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib \
        -DCMAKE_INSTALL_RPATH="$prefix/lib" -DBUILD_SHARED_LIBS=ON -D"${lib^^}_ENABLE_WERROR=OFF"
    cmake --build "$work/$lib-build" --target install --parallel "${JOBS:-4}"
done
for tool in vvencapp vvdecapp; do
    test -x "$prefix/bin/$tool"
    "$prefix/bin/$tool" --version
done
printf 'Use the local tools with export PATH="%s/bin:$PATH"\n' "$prefix"
