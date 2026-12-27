#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""STRATA_Q36_FA_CHECK accuracy probe for the W12 Q36-F16LO gate.

Runs strata-q36.exe in CLI mode on a short prompt with --fa all and
STRATA_Q36_FA_CHECK=1, so every FA layer is also recomputed by the cuBLAS
branch and the stderr log carries per-layer `worst max_abs / worst cos`
lines. Foreground, one side per invocation.

usage: python run_q36_facheck.py --side off --exe F:/tmp/build-w12-off-1221/strata-q36.exe \
    --out-dir <glm session dir> [--ids 2000] [--ctx 4096] [--n 4]
"""
import argparse
import os
import re
import subprocess
import sys
import time

MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
PROMPT32K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin\x64"
CUDA_ROOT = r"F:\CUDA\cuda-13.3\bin"
RE_WORST = re.compile(r"^fa-check layer (\d+): worst max_abs ([\d.eE+-]+), worst cos ([\d.]+) \(head (\d+)\)\s*$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--side", choices=["off", "on"], required=True)
    ap.add_argument("--exe", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--ids", type=int, default=2000)
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args()

    ids = open(PROMPT32K, encoding="utf-8").read().split()[: a.ids]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    env["STRATA_Q36_FA_CHECK"] = "1"
    if a.side == "on":
        env["STRATA_Q36_F16LO"] = "1"
    argv = [a.exe, "--model", MODEL, "--max-context", str(a.ctx), "--fa", "all",
            "--mtp", "0", "--kv-type", "q4_0", "--att-mb", "256", "--vram-reserve-mib", "512",
            "--tokens", ",".join(ids), "--n", str(a.n)]
    out_log = os.path.join(a.out_dir, f"{a.side}-facheck-stdout.log")
    err_log = os.path.join(a.out_dir, f"{a.side}-facheck-stderr.log")
    t0 = time.time()
    with open(out_log, "wb") as fo, open(err_log, "wb") as fe:
        rc = subprocess.run(argv, env=env, stdout=fo, stderr=fe, timeout=480).returncode
    wall = time.time() - t0
    worst = [RE_WORST.match(l) for l in open(err_log, encoding="utf-8", errors="replace")]
    worst = [m for m in worst if m]
    abs_v = [float(m.group(2)) for m in worst]
    cos_v = [float(m.group(3)) for m in worst]
    print("RC=%d wall=%.0fs layers=%d" % (rc, wall, len(worst)))
    if abs_v:
        print("worst max_abs over layers: %.3e (layer %s)" % (max(abs_v), worst[abs_v.index(max(abs_v))].group(1)))
        print("worst cos over layers: %.6f (layer %s)" % (min(cos_v), worst[cos_v.index(min(cos_v))].group(1)))
    else:
        print("no fa-check lines; tail stderr:")
        print(open(err_log, encoding="utf-8", errors="replace").read()[-500:])
    return 0 if rc == 0 and worst else 1


if __name__ == "__main__":
    sys.exit(main())