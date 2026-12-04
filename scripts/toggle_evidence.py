#!/usr/bin/env python3
"""Summarise the sven0 site toggle run (microbench/rvv/thead/toggle.sh).

Checks the sources, the one-byte patches and the three repetitions per binary, and
counts how often each reduction site runs by replaying probe.c's random generator.
Writes manifest.json next to the log.
"""

from pathlib import Path
import argparse
import json
import re

from vfg.manifest import atomic_json, file_digest, now

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/post-freeze/thead-toggle"
SOURCES = [ROOT / "microbench/rvv/thead/probe.c", ROOT / "microbench/rvv/thead/reduce.S"]
MASK = (1 << 64) - 1


def site_executions(trials=20000, max_n=64, vlmax=4):
    """Executions of one reduction site in one probe run: one per strip of at most vlmax elements.

    RVV 0.7.1 sets vl = min(AVL, VLMAX), so an n-element array takes ceil(n / vlmax) strips.
    The fixed 4-element case runs first; each trial draws n, then one value per element.
    """
    state = 0x9E3779B97F4A7C15

    def rnd():
        nonlocal state
        state ^= (state << 13) & MASK
        state ^= state >> 7
        state ^= (state << 17) & MASK
        return state

    count = -(-4 // vlmax)
    for _ in range(trials):
        n = 1 + rnd() % max_n
        for _ in range(n):
            rnd()
        count += -(-n // vlmax)
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, default=EVIDENCE / "toggle.txt")
    args = ap.parse_args()
    text = args.log.read_text()

    hashes = {name: digest for digest, name in re.findall(r"^([0-9a-f]{64})  (\S+)$", text, re.M)}
    for source in SOURCES:
        if hashes.get(source.name) != file_digest(source):
            raise RuntimeError(f"{source.name} differs from the source that ran on the board")
    sites = re.search(r"^site unordered file_offset=0x([0-9a-f]+) ordered file_offset=0x([0-9a-f]+)$", text, re.M)
    # cmp -l prints a 1-based byte position, then the old and new byte in octal
    patches = [
        {"file_offset": int(pos) - 1, "old": f"0x{int(old, 8):02x}", "new": f"0x{int(new, 8):02x}"}
        for pos, old, new in re.findall(r"^ *(\d+) +(\d+) +(\d+)$", text, re.M)
    ]

    # Each patch must change only the top byte (offset + 3) of its little-endian site word.
    unordered, ordered = int(sites.group(1), 16), int(sites.group(2), 16)
    expected = {
        "probe-u2o": {"file_offset": unordered + 3, "old": "0x06", "new": "0x0e"},
        "probe-o2u": {"file_offset": ordered + 3, "old": "0x0e", "new": "0x06"},
    }
    if sorted(patches, key=lambda p: p["file_offset"]) != sorted(expected.values(), key=lambda p: p["file_offset"]):
        raise RuntimeError(f"unexpected patch bytes: {patches}")
    patches_by_binary = expected

    runs = {}
    for binary in ("probe", "probe-u2o", "probe-o2u"):
        reps = re.findall(rf"^{binary} rep\d exit=(\d+) ([0-9a-f]{{64}})$", text, re.M)
        block = text[text.index(f"{binary} rep1") :]
        fixed = re.search(r"^fixed scalar=(\w+) ordered=(\w+) unordered=(\w+)$", block, re.M)
        totals = re.search(
            r"^trials=(\d+) invocations=(\d+) ordered_equals_scalar=(\d+) unordered_differs=(\d+)$", block, re.M
        )
        runs[binary] = {
            "sha256": hashes[binary],
            "repetitions": len(reps),
            "exit_codes": sorted({int(code) for code, _ in reps}),
            "identical_output": len({digest for _, digest in reps}) == 1,
            "fixed": dict(zip(("scalar", "ordered", "unordered"), fixed.groups())),
            "trials": int(totals.group(1)),
            "ordered_equals_scalar": int(totals.group(3)),
            "unordered_differs": int(totals.group(4)),
        }

    manifest = {
        "recorded_at": now(),
        "execution_class": "hardware",
        "node": "sven0.rostam.cct.lsu.edu",
        "vector_extension": "RVV 0.7.1 (XTheadVector)",
        "slurm_job_id": int(re.search(r"^SLURM_JOB_ID=(\d+)$", text, re.M).group(1)),
        "log": {"path": args.log.name, "sha256": file_digest(args.log)},
        "sources": {s.name: file_digest(s) for s in SOURCES},
        "static_sites": {
            "unordered_word": "0x061191d7 (th.vfredsum.vs v3, v1, v3)",
            "ordered_word": "0x0e1191d7 (th.vfredosum.vs v3, v1, v3)",
            "unordered_file_offset": unordered,
            "ordered_file_offset": ordered,
            "one_occurrence_each": True,  # toggle.sh asserts this before it patches
        },
        "patches": patches_by_binary,
        "dynamic_executions_per_site_per_run": site_executions(),
        "runs": runs,
    }
    atomic_json(EVIDENCE / "manifest.json", manifest)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
