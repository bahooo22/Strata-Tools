#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг 0 плана vivid-mesa-erne: A/B tensor-core против native MMVQ на 32k-префилле.

Две руки на одном промпте: TC (движок по умолчанию) и STRATA_NEMOTRON_NO_TC=1
(байт-в-байт тот же трафик, но dense_i8_tc_prefill_from_q8 отключён и up/down идут
native_mmvq построчно). Если руки совпадают по tok/s — узел не в ядре, а в staging/sync;
если TC быстрее — ядро даёт выигрыш и cp.async (шаг E) имеет смысл.

Логи и разбор: ..\\2026-12-18_session\\perf-audit-1218\\step0\\
"""

import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/step0"
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PROMPT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt32768.txt"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_TURNS = re.compile(r"turns total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")

ARMS = [
    ("tc", {}),
    ("no_tc", {"STRATA_NEMOTRON_NO_TC": "1"}),
]


def run_arm(tag, extra, ctx, repeats=2):
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **extra}
    rows = []
    for i in range(repeats):
        log = os.path.join(OUT, "ab_%s_%d.log" % (tag, i))
        args = [EXE, "--cuda", "--model", GGUF, "--prompt-ids-file", PROMPT,
                "--max-ctx", str(ctx), "--max-new", "1", "--vram-frac", "0.96", "--timing"]
        t0 = time.time()
        with open(log, "wb", buffering=0) as fh:
            p = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT)
        wall = time.time() - t0
        text = open(log, "rb").read().decode("utf-8", "replace")
        pp = RE_PP.search(text)
        tg = RE_TURNS.search(text)
        print("%-6s #%d rc=%d wall=%.1fs  PP=%s tok/s  (%s s)  TG=%s tok/s" % (
            tag, i, p.returncode, wall,
            pp.group(3) if pp else "?", pp.group(1) if pp else "?",
            tg.group(3) if tg else "?"), flush=True)
        rows.append((tag, i, p.returncode, wall,
                     float(pp.group(3)) if pp else None,
                     float(tg.group(3)) if tg else None))
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    ctx = int(sys.argv[1]) if len(sys.argv) > 1 else 40960
    all_rows = []
    for tag, extra in ARMS:
        all_rows += run_arm(tag, extra, ctx)
    with open(os.path.join(OUT, "AB-SUMMARY.txt"), "w", encoding="utf-8") as fh:
        fh.write("# шаг 0: TC против native MMVQ, 32k-префилл, ctx=%d, vram-frac 0.96\n" % ctx)
        fh.write("# exe build 2026-12-17 22:20 (HEAD 96de61098)\n")
        for tag, i, rc, wall, pp, tg in all_rows:
            fh.write("%-6s #%d rc=%d wall=%6.1f PP=%8.1f TG=%6.2f\n" % (tag, i, rc, wall, pp or -1, tg or -1))
        best = {}
        for tag, _i, rc, _w, pp, _t in all_rows:
            if rc == 0 and pp:
                best[tag] = max(best.get(tag, 0.0), pp)
        if "tc" in best and "no_tc" in best:
            d = 100.0 * (best["tc"] / best["no_tc"] - 1.0)
            fh.write("\nвердикт: TC/no_tc = %.1f / %.1f tok/s, разница %+.1f%%\n" % (
                best["tc"], best["no_tc"], d))
            fh.write("правило плана: |разница| < 5%% -> узел не в ядре (шаг E не делать);\n"
                     "TC быстрее на >20%% -> ядро узко, шаг E (cp.async IQ4_NL) делать.\n")
    open(os.path.join(OUT, "DONE_AB"), "w").write("ok\n")
    print("summary ->", os.path.join(OUT, "AB-SUMMARY.txt"), flush=True)


if __name__ == "__main__":
    main()
