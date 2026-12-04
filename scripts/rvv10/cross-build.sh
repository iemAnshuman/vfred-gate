#!/bin/sh
# Cross-build static vfg-llama-runner binaries for riscv64 with GCC 14 (Ubuntu 24.04:
# gcc-14-riscv64-linux-gnu, g++-14-riscv64-linux-gnu, cmake, ninja-build).
#   rvv10:  ggml's default RISC-V options (RVV 1.0, -march=rv64gcv_zfh_zvfh_zicbop_zihintpause)
#   scalar: the five RVV options off (-march=rv64gc)
# Usage: cross-build.sh WORK LLAMA_SRC   (binaries go to WORK/runner-{rvv10,scalar}-cross)
set -u
WORK=$1 SRC=$2
REPO=$(cd "$(dirname "$0")/../.." && pwd)
riscv64-linux-gnu-gcc-14 --version | head -1
for spec in "rvv10:" "scalar:-DGGML_RVV=OFF -DGGML_RV_ZFH=OFF -DGGML_RV_ZVFH=OFF -DGGML_RV_ZICBOP=OFF -DGGML_RV_ZIHINTPAUSE=OFF"; do
  name=${spec%%:*}; extra=${spec#*:}
  B=/tmp/vfg-$name; rm -rf "$B"
  # $extra is a list of options and must split into words
  cmake -S "$REPO" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$REPO/scripts/rvv10/riscv64-gcc14.cmake" \
    -DVFG_BUILD_RUNNER=ON -DVFG_LLAMA_DIR="$SRC" -DVFG_LLAMA_COMMIT=552f18f912a32ea86edf82e2b76431cb7131538d \
    -DVFG_FETCHED_TREE=ON -DCMAKE_EXE_LINKER_FLAGS=-static $extra > "$WORK/$name.configure.log" 2>&1 || { echo "$name configure failed"; tail -15 "$WORK/$name.configure.log"; continue; }
  ninja -C "$B" vfg-llama-runner > "$WORK/$name.build.log" 2>&1 || { echo "$name build failed"; grep -m5 -i error "$WORK/$name.build.log"; continue; }
  cp "$B/runner/vfg-llama-runner" "$WORK/runner-$name-cross"
  cp "$B/compile_commands.json" "$WORK/$name.compile_commands.json"
  echo "$name ok"; sha256sum "$WORK/runner-$name-cross"
  grep -o "march=[^ \"]*" "$B/compile_commands.json" | sort | uniq -c
done
