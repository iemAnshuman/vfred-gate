#!/bin/sh
# Run the runners under qemu-user (QEMU 8.2.2 names Zvfh "x-zvfh"; Zicbop prefetches are hints).
# Usage: qemu-runs.sh WORK REQUEST   (WORK holds the runners; results go to WORK/out/NAME)
set -u
WORK=$1 REQ=$2
V="rv64,v=true,vlen=256,elen=64,zfh=true,x-zvfh=true"
run() {  # binary cpu name
  out=$WORK/out/$3; rm -rf "$out"; mkdir -p "$WORK/out"
  start=$(date +%s)
  timeout 3600 qemu-riscv64 -cpu "$2" "$WORK/$1" "$REQ" "$out" > "$WORK/out/$3.stdout" 2> "$WORK/out/$3.stderr"
  code=$?
  echo "$3 bin=$1 cpu=$2 exit=$code seconds=$(( $(date +%s) - start ))"
}
qemu-riscv64 --version | head -1
for i in 1 2 3; do run runner-rvv10-cross "$V" qemu-rvv10-rep$i; done
# Zfh stays on, so a trap can only come from a vector instruction
run runner-rvv10-cross rv64,v=false,zfh=true qemu-rvv10-novector
rm -f "$WORK/novector-blocks.txt"
qemu-riscv64 -cpu rv64,v=false,zfh=true -d in_asm -D "$WORK/novector-blocks.txt" "$WORK/runner-rvv10-cross" "$REQ" "$WORK/out/novector-trace" > /dev/null 2>&1
echo "novector last block: $(tail -n 3 "$WORK/novector-blocks.txt" | tr -s ' ' | tr '\n' ' ')"
run runner-rvv10-cross "rv64,v=true,vlen=128,elen=64,zfh=true,x-zvfh=true" qemu-rvv10-vlen128
run runner-scalar-cross rv64,v=false qemu-scalar-cross
[ -x "$WORK/runner-scalar" ] && run runner-scalar rv64,v=false qemu-scalar-board-binary
