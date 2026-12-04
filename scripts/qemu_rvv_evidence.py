#!/usr/bin/env python3
"""Summarise the full-model RVV 1.0 runs under QEMU (scripts/rvv10/).

Needs the work folder of qemu-runs.sh, which still holds the runners and the raw logits.
Checks argmax and the logits hash of every run, copies each result.json, and writes
manifest.json with the three W3.rvv checks and the board fidelity control.
"""

from pathlib import Path
import argparse
import json
import re
import shutil
import subprocess

import numpy as np

from vfg.manifest import atomic_json, file_digest, now

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/post-freeze/qemu-rvv"
SIGILL_EXIT = 128 + 4


def run_record(work, name):
    out = work / "out" / name
    result = json.loads((out / "result.json").read_text())
    logits = np.fromfile(out / "logits.f32", dtype="<f4").reshape(result["logits_shape"])
    shutil.copyfile(out / "result.json", EVIDENCE / "results" / f"{name}.json")
    return {
        "logits_sha256": result["logits_sha256"],
        "logits_hash_ok": file_digest(out / "logits.f32") == result["logits_sha256"],
        "argmax_ok": result["selected_tokens"] == np.argmax(logits, axis=1).tolist(),
        "selected_tokens": result["selected_tokens"],
        "stop_reason": result["stop_reason"],
    }


def vector_counts(binary):
    """Vector instructions and reduction mnemonics in a riscv64 binary, or None without llvm-objdump."""
    tool = shutil.which("llvm-objdump") or "/opt/homebrew/opt/llvm/bin/llvm-objdump"
    if not Path(tool).exists():
        return None
    text = subprocess.run(
        [tool, "-d", "--mattr=+v,+zfh,+zvfh", str(binary)], capture_output=True, text=True, check=True
    ).stdout
    mnemonics = re.findall(r"\t(v[a-z0-9.]+)\s", text)
    reductions = sorted({m for m in mnemonics if re.fullmatch(r"vf?w?red[a-z]*\.vs", m)})
    return {"vector_instructions": len(mnemonics), "reductions": {m: mnemonics.count(m) for m in reductions}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True, help="work folder of scripts/rvv10/qemu-runs.sh")
    ap.add_argument("--log", type=Path, default=EVIDENCE / "qemu-runs.txt")
    ap.add_argument("--board", type=Path, default=EVIDENCE / "board-scalar.txt")
    args = ap.parse_args()
    (EVIDENCE / "results").mkdir(parents=True, exist_ok=True)
    log = args.log.read_text()
    runs = {
        name: {"binary": binary, "cpu": cpu, "exit": int(code), "seconds": int(seconds)}
        for name, binary, cpu, code, seconds in re.findall(
            r"^(\S+) bin=(\S+) cpu=(\S+) exit=(\d+) seconds=(\d+)$", log, re.M
        )
    }
    for name, run in runs.items():
        if run["exit"] == 0:
            run.update(run_record(args.work, name))

    def field(name, key):
        """One field of one run, or None when the run is missing or failed."""
        return runs.get(name, {}).get(key)

    reps = [f"qemu-rvv10-rep{i}" for i in (1, 2, 3)]
    rep_sha = field(reps[0], "logits_sha256")
    rep_tokens = field(reps[0], "selected_tokens")
    scalar_sha = field("qemu-scalar-board-binary", "logits_sha256")
    board_text = args.board.read_text()
    board = re.findall(r"^rep\d ([0-9a-f]{64}) (\[.*\]) (\S+)$", board_text, re.M)
    board_exits = re.findall(r"^rep\d exit=(\d+)", board_text, re.M)
    # QEMU ends a block at the trapping instruction, so take the last instruction on the line
    trap = re.search(r"^novector last block: .*(0x[0-9a-f]+): +([0-9a-f]{4,8}) +(\S+)", log, re.M)
    binaries = {
        name: {"sha256": file_digest(args.work / name), "disassembly": vector_counts(args.work / name)}
        for name in ("runner-rvv10-cross", "runner-scalar-cross", "runner-scalar")
        if (args.work / name).exists()
    }
    manifest = {
        "recorded_at": now(),
        "execution_class": "emulator",
        "emulator": log.splitlines()[0],
        # model_path in the stored request has the home folder replaced by ~
        "request": {"path": "request.json", "sha256": file_digest(EVIDENCE / "request.json")},
        "model_sha256": json.loads((EVIDENCE / "request.json").read_text())["model_sha256"],
        "log": {"path": args.log.name, "sha256": file_digest(args.log)},
        "board_log": {"path": args.board.name, "sha256": file_digest(args.board)},
        "binaries": binaries,
        "novector_trap": dict(zip(("address", "word", "mnemonic"), trap.groups())) if trap else None,
        "checks": {
            "real_model_completes_with_argmax": all(
                field(n, "exit") == 0 and field(n, "argmax_ok") and field(n, "logits_hash_ok") for n in reps
            ),
            "repetitions_bit_identical": rep_sha is not None and {field(n, "logits_sha256") for n in reps} == {rep_sha},
            # Zfh stays on in this run, and the last translated block must start with a vector instruction
            "vector_off_stops_with_sigill": field("qemu-rvv10-novector", "exit") == SIGILL_EXIT
            and "zfh=true" in (field("qemu-rvv10-novector", "cpu") or "")
            and bool(trap)
            and trap.group(3).startswith("v"),
        },
        "controls": {
            "board_ran_same_binary": "runner-scalar" in binaries and binaries["runner-scalar"]["sha256"] in board_text,
            "board_runs_exit_zero": len(board_exits) == 3 and set(board_exits) == {"0"},
            "scalar_board_equals_qemu": scalar_sha is not None
            and len(board) == 3
            and all(sha == scalar_sha for sha, _, _ in board),
            "scalar_board_build_equals_cross_build": scalar_sha is not None
            and scalar_sha == field("qemu-scalar-cross", "logits_sha256"),
            "rvv10_vlen128_logits_equal": rep_sha is not None and field("qemu-rvv10-vlen128", "logits_sha256") == rep_sha,
            "rvv10_vlen128_tokens_equal": rep_tokens is not None
            and field("qemu-rvv10-vlen128", "selected_tokens") == rep_tokens,
            "rvv10_tokens_equal_scalar": rep_tokens is not None
            and rep_tokens == field("qemu-scalar-board-binary", "selected_tokens"),
        },
        "runs": runs,
    }
    atomic_json(EVIDENCE / "manifest.json", manifest)
    print(json.dumps({"checks": manifest["checks"], "controls": manifest["controls"]}, indent=2))


if __name__ == "__main__":
    main()
