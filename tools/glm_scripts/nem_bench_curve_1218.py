#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг 0: кривая эффективности TC-ядра по размеру строкового блока T (--bench-gpu).

движок печатает `bench tc_up/tc_down: us/call (T=.. N=.. K=..) .. TFLOP/s .. GB/s`;
без STRATA_NEMOTRON_BENCH_T прогоняются T=64/128/256/384/512 (по плану), с ним — одно значение.
"""

import os
import re
import subprocess
import sys
import time

EXE = sys.argv[1] if len(sys.argv) > 1 else r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin"
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/step0"
Ts = [int(x) for x in sys.argv[2:]] or [64, 128, 256, 384, 512]

os.makedirs(OUT, exist_ok=True)
env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", "")}
rows = []
for T in Ts:
    e2 = {**env, "STRATA_NEMOTRON_BENCH_T": str(T)}
    r = subprocess.run([EXE, "--cuda", "--model", GGUF, "--bench-gpu"], capture_output=True,
                       text=True, env=e2, cwd=OUT, timeout=900)
    out = (r.stdout or "") + (r.stderr or "")
    with open(os.path.join(OUT, "bench_raw_T%d.txt" % T), "w", encoding="utf-8", errors="replace") as raw:
        raw.write(out)
    m = re.findall(r"bench\s+(tc_up|tc_down)\s*:\s+([\d.]+)\s+us/call \(T=(\d+)\s+N=(\d+)\s+K=(\d+)\)\s+([\d.]+)\s+TFLOP/s\s+([\d.]+)\s+GB/s", out)
    for tag, us, t, n, k, tf, gbs in m:
        rows.append((int(t), tag, float(us), int(n), int(k), float(tf), float(gbs)))
    print("T=%-4d rc=%d %s" % (T, r.returncode, " | ".join("%s %.1f us %.2f TF/s" % (x[1], x[2], x[5]) for x in rows[-2:])), flush=True)

with open(os.path.join(OUT, "BENCH-CURVE.txt"), "w", encoding="utf-8") as fh:
    fh.write("# шаг 0: dense_i8_tc_prefill_from_q8, expert up (N=1856 K=2688) и down (N=2688 K=1856)\n")
    fh.write("# exe %s, iters=100, %s\n" % (EXE, time.strftime("%Y-%m-%d %H:%M")))
    fh.write("%-4s %-8s %10s %8s %8s %10s\n" % ("T", "shape", "us/call", "TFLOP/s", "GB/s", "rows(N,K)"))
    for t, tag, us, n, k, tf, gbs in rows:
        fh.write("%-4d %-8s %10.1f %8.2f %8.1f %6dx%-4d\n" % (t, tag, us, tf, gbs, n, k))
print("curve ->", os.path.join(OUT, "BENCH-CURVE.txt"))
