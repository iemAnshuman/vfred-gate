# ADR 0004: post-freeze RVV evidence for W3.rvv and W5.mechanism

Status: proposed 4 December 2026. Not accepted. The frozen ledger (`docs/progress.yaml`) stays at 75/100 until the project owner accepts or rejects this record.

## Context

On 4 December 2026 the project owner asked for more ledger work after the freeze. D4 in `LOGIC.md` keeps the ledger, the reports and the evidence byte-for-byte as frozen. This record therefore adds new evidence under `evidence/post-freeze/` and proposes two credits. It does not change any frozen file.

## Evidence

### W5.mechanism (4 points)

ADR 0002 rule: "Reproducible emulator policy evidence, static site identity, dynamic execution count and toggle. Not model-level attribution."

| Part of the rule | Evidence |
|---|---|
| Emulator policy evidence | Frozen: QEMU 11.1.3 returns the same bits for both policies on 20,000 arrays (final report, section 4.1). |
| Static site identity | Job 228377 on `sven0`: the probe binary holds each reduction word exactly once, `0x061191d7` (unordered) at file offset 5044 and `0x0e1191d7` (ordered) at 5050. |
| Dynamic execution count | Each site runs 170,839 times per probe run (one execution per strip, `vl = min(AVL, VLMAX)`, VLMAX 4; replayed from the probe's fixed generator). |
| Toggle | A one-byte patch replaces the unordered word with the ordered word: differences drop from 13,269 to 0 of 20,000 arrays. The reverse patch makes the ordered path equal the scalar left fold on only 6,731 arrays, which is 20,000 minus 13,269. Three identical repetitions per binary. |

Limits: the board implements RVV 0.7.1 (XTheadVector), not RVV 1.0, as in ADR 0003. The result is probe-level, not model-level attribution.

Files: `evidence/post-freeze/thead-toggle/` (raw log, manifest). Job script: `microbench/rvv/thead/toggle.sh`; after the run, its error handling was tightened (no change to the build, the patches or the runs). Re-derive with `uv run python scripts/toggle_evidence.py`.

### W3.rvv (3 points)

Rubric: "3 real-model RVV execution checks on a board or named emulator".

No RVV 1.0 board is available, so the named emulator is QEMU 8.2.2 (qemu-user, Ubuntu 24.04), `-cpu rv64,v=true,vlen=256,elen=64,zfh=true,x-zvfh=true`. The runner is cross-compiled with GCC 14.2.0 and ggml's default RISC-V options (`-march=rv64gcv_zfh_zvfh_zicbop_zihintpause` on all 17 ggml-cpu files). The binary holds 10,538 vector instructions, among them the unordered reductions `vfredusum.vs` (34) and `vfwredusum.vs` (3), the ordered `vfredosum.vs` (3) and `vfwredosum.vs` (1), and the integer `vwredsum.vs` (187) and `vredsum.vs` (107). Model: SmolLM2-360M-Instruct Q8_0 (`48ab3034…`), the 15-token runner test prompt, up to 8 tokens.

| Check | Result |
|---|---|
| 1. The real model completes, and each selected token is the argmax of its logits | 3 of 3 runs exit 0, stop at EOS after 7 tokens, argmax and logits hash match |
| 2. Repetitions give identical bits | 3 runs, one logits SHA-256 (`74ff287b…`) |
| 3. Vector instructions run | The same binary with `v=false,zfh=true` stops with SIGILL (exit 132). The trapping instruction is `vsetvli` at `0x1f7dea` in `ggml_cpu_init`; the Zfh conversions before it run (`novector-trace-excerpt.txt`) |

Controls:

- The scalar `rv64gc` runner built on `sven1` (GCC 13.2.1, job 228375, `board-build.txt`) gives the same logits bits under QEMU and on the `sven1` board (Slurm job 228379, 3 repetitions). The scalar GCC 14 cross build gives the same bits too.
- A rebuild with `scripts/rvv10/cross-build.sh` gives byte-identical binaries (`first-build.sha.txt` against `cross-build.txt`).
- VLEN 128 changes the logits bits of the RVV 1.0 binary but not its tokens.
- The RVV 1.0 build chooses a different first token than the scalar build on this prompt.

Limits: in the frozen probe, QEMU 11.1.3 returned the same bits for `vfredusum.vs` and `vfredosum.vs` on every input. This run used QEMU 8.2.2, so it most likely does not exercise the unordered-reduction freedom either; this was not measured on 8.2.2. It shows that the full model runs on RVV 1.0 code, not how an RVV 1.0 board behaves.

Scripts: `scripts/rvv10/` (cross build, QEMU runs, board job).

Files: `evidence/post-freeze/qemu-rvv/`. Re-derive with `uv run python scripts/qemu_rvv_evidence.py --work WORK`, where WORK is the folder of `scripts/rvv10/qemu-runs.sh` with its raw logits.

## Conflicts with earlier records

The owner must weigh these before accepting:

- W5.mechanism was deferred because QEMU gave the same bits for both reductions ("the bounded negative result is reported but earns no attribution credit"). This record uses that negative as the emulator part of the rule and takes the toggle from the board. The rule in ADR 0002 does not say where the toggle must run, but ADR 0003 says "W5.mechanism stays deferred: its rule names emulator evidence and a site toggle".
- The frozen ledger gives W3.rvv the reason "No full-model execution on a compatible RVV 1.0 target", and ADR 0003 says "W3.rvv stays blocked: no full-model run on RVV hardware". The rubric text allows "a board or named emulator". This record uses the emulator.

## Decision (proposed)

Accept W5.mechanism (4) and W3.rvv (3). The ledger would show 82/100.

To apply it after acceptance: add the two evidence entries to the ledger, rerun the completion freeze on a machine that holds `runs/`, and rerun `scripts/verify_completion.py`.

## Consequences

- W5.model (8) stays blocked: no model token is traced to a model instruction.
- W7.independent (4) stays blocked: QEMU returned the same bits for both reductions, and the board is not an RVV 1.0 implementation.
- W8.cost (4) stays blocked: no RVV timing is defensible under emulation.
- W9.study (2) stays deferred: no external reproduction.

## Rejected alternatives

- Editing the frozen ledger without the owner's decision: breaks D4.
- Counting the QEMU run as RVV 1.0 hardware evidence: QEMU is an emulator, and in the frozen probe it did not show the unordered-reduction freedom.
