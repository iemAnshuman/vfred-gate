#!/bin/bash
# Run one runner request three times on sven1 (the board copy of the QEMU fidelity check).
# Usage: sbatch board-scalar.sh BINARY REQUEST OUTDIR
#SBATCH -p risc5
#SBATCH -w sven1
#SBATCH -c 1
#SBATCH --mem=2G
#SBATCH -t 00:20:00
#SBATCH -o board-scalar-%j.txt
set -u
B=$1 REQ=$2 OUT=$3
echo "SLURM_JOB_ID=$SLURM_JOB_ID"; uname -n; sha256sum "$B"
mkdir -p "$OUT"
for rep in 1 2 3; do
  out=$OUT/rep$rep; rm -rf "$out"
  start=$(date +%s); "$B" "$REQ" "$out" > /dev/null 2>&1; code=$?
  echo "rep$rep exit=$code seconds=$(( $(date +%s) - start ))"
  python3 -c "import json; d=json.load(open('$out/result.json')); print('rep$rep', d['logits_sha256'], d['selected_tokens'], d['stop_reason'])"
done
