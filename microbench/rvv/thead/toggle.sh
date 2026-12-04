#!/bin/bash
# Site toggle on sven0: patch one reduction word in the probe binary and run again.
# u2o replaces the unordered word with the ordered word; o2u does the reverse.
# Submit from microbench/rvv/thead: sbatch toggle.sh
#SBATCH -p risc5
#SBATCH -w sven0
#SBATCH -c 1
#SBATCH --mem=256M
#SBATCH -t 00:05:00
#SBATCH -o toggle-%j.txt
set -eu
ulimit -c 0
src=${SLURM_SUBMIT_DIR:?}
dir=$(mktemp -d "$HOME/vfg-toggle-XXXXXX")
cp "$src/probe.c" "$src/reduce.S" "$dir/"
cd "$dir"
echo "dir=$dir"; echo "SLURM_JOB_ID=$SLURM_JOB_ID"; uname -n
gcc --version | head -1
gcc -O2 probe.c reduce.S -o probe
python3 - <<'PY'
import pathlib
U, O = bytes.fromhex("d7911106"), bytes.fromhex("d791110e")  # th.vfredsum.vs / th.vfredosum.vs v3, v1, v3
data = pathlib.Path("probe").read_bytes()
assert data.count(U) == 1 and data.count(O) == 1, (data.count(U), data.count(O))
print(f"site unordered file_offset=0x{data.find(U):x} ordered file_offset=0x{data.find(O):x}")
pathlib.Path("probe-u2o").write_bytes(data.replace(U, O))
pathlib.Path("probe-o2u").write_bytes(data.replace(O, U))
PY
chmod +x probe-u2o probe-o2u
sha256sum probe.c reduce.S probe probe-u2o probe-o2u
cmp -l probe probe-u2o || true; cmp -l probe probe-o2u || true
for bin in probe probe-u2o probe-o2u; do
  for rep in 1 2 3; do
    out=$(timeout 30 ./$bin) && code=0 || code=$?
    echo "$bin rep$rep exit=$code $(printf '%s\n' "$out" | sha256sum | cut -d' ' -f1)"
  done
  printf '%s\n' "$out" | grep -E '^(fixed|trials)' || true
done
