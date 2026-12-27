#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Delta-logits probe ON vs OFF for the W12 Q36-F16LO gate.

Runs strata-q36.exe in CLI mode (same short prompt, --fa all, greedy, --n) with
--dump-full-logits on both sides, then compares the float32 logits rows:
max_abs / mean_abs delta and top-1 / top-5 agreement. Foreground.

usage: python run_q36_delta_logits.py --out-dir <glm session dir> [--ids 2000] [--ctx 4096] [--n 4]
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import time

MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
PROMPT32K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin\x64"
CUDA_ROOT = r"F:\CUDA\cuda-13.3\bin"
EXES = {
    "off": r"F:/tmp/build-w12-off-1221/strata-q36.exe",
    "on": r"F:/tmp/build-w12-q36lo-1221/strata-q36.exe",
}


def run_side(side, out_dir, ids, ctx, n):
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    if side == "on":
        env["STRATA_Q36_F16LO"] = "1"
    dump = os.path.join(out_dir, f"{side}-delta-logits.bin")
    stdout_log = os.path.join(out_dir, f"{side}-delta-stdout.log")
    stderr_log = os.path.join(out_dir, f"{side}-delta-stderr.log")
    argv = [EXES[side], "--model", MODEL, "--max-context", str(ctx), "--fa", "all",
            "--mtp", "0", "--kv-type", "q4_0", "--att-mb", "256", "--vram-reserve-mib", "512",
            "--tokens", ",".join(ids), "--n", str(n), "--dump-full-logits", dump]
    t0 = time.time()
    with open(stdout_log, "wb") as fo, open(stderr_log, "wb") as fe:
        rc = subprocess.run(argv, env=env, stdout=fo, stderr=fe, timeout=480).returncode
    gen_line = [l for l in open(stdout_log, encoding="utf-8", errors="replace") if l.startswith("gen:")]
    return rc, time.time() - t0, dump, (gen_line[0].split()[1:] if gen_line else [])


def read_rows(path):
    data = open(path, "rb").read()
    vocab = len(data) // 4 // 4  # --n rows fixed below; caller knows n
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--ids", type=int, default=2000)
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args()

    ids = open(PROMPT32K, encoding="utf-8").read().split()[: a.ids]
    out = {"prompt_ids": a.ids, "ctx": a.ctx, "n": a.n}
    rows = {}
    gens = {}
    for side in ("off", "on"):
        rc, wall, dump, gen = run_side(side, a.out_dir, ids, a.ctx, a.n)
        out[f"{side}_rc"] = rc
        out[f"{side}_wall_s"] = round(wall, 1)
        gens[side] = [int(x) for x in gen]
        out[f"{side}_gen"] = gens[side]
        if rc != 0:
            out["error"] = f"{side} rc={rc}; see {side}-delta-stderr.log"
            print(json.dumps(out, indent=2))
            return 1
    off_rows = struct.unpack("<%df" % (os.path.getsize(os.path.join(a.out_dir, "off-delta-logits.bin")) // 4),
                             open(os.path.join(a.out_dir, "off-delta-logits.bin"), "rb").read())
    on_rows = struct.unpack("<%df" % (os.path.getsize(os.path.join(a.out_dir, "on-delta-logits.bin")) // 4),
                             open(os.path.join(a.out_dir, "on-delta-logits.bin"), "rb").read())
    if len(off_rows) != len(on_rows):
        out["error"] = "logits length mismatch"
        print(json.dumps(out, indent=2))
        return 1
    vocab = len(off_rows) // a.n
    out["vocab"] = vocab
    out["gen_identical"] = gens["off"] == gens["on"]
    max_abs = 0.0
    sum_abs = 0.0
    top1_agree = 0
    top5_agree = 0
    per_row = []
    for r in range(a.n):
        o = off_rows[r * vocab:(r + 1) * vocab]
        n_ = on_rows[r * vocab:(r + 1) * vocab]
        diffs = [abs(x - y) for x, y in zip(o, n_)]
        mx = max(diffs)
        max_abs = max(max_abs, mx)
        sum_abs += sum(diffs)
        top1_agree += int(max(range(vocab), key=lambda i: o[i]) == max(range(vocab), key=lambda i: n_[i]))
        t5o = set(sorted(range(vocab), key=lambda i: -o[i])[:5])
        t5n = set(sorted(range(vocab), key=lambda i: -n_[i])[:5])
        top5_agree += int(len(t5o & t5n) >= 4)
        per_row.append({"row": r, "max_abs": mx, "mean_abs": sum(diffs) / vocab})
    out["max_abs"] = max_abs
    out["mean_abs"] = sum_abs / (a.n * vocab)
    out["top1_agree_rows"] = f"{top1_agree}/{a.n}"
    out["top5_agree_rows"] = f"{top5_agree}/{a.n}"
    out["per_row"] = per_row
    with open(os.path.join(a.out_dir, "delta-logits.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())