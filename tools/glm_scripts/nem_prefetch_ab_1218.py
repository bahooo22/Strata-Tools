#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг A: быстрый A/B глубины prefetch на коротких префиллах (4k и 32k), одна серия прогонов подряд.

Руки отличаются только STRATA_NEMOTRON_PREFETCH. Прогоны идут вперемешку (pf0, pf8, pf0, pf8), чтобы
тепловой дрейф не превратился в эффект правки. Логиты здесь не снимаются — для этого есть
nem_logits_parity_1218.py.

usage: python nem_prefetch_ab_1218.py [repeats] [depth ...]
"""

import os
import re
import subprocess
import sys
import time

OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/stepA"
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PDIR = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron"
CUDA = r"F:/CUDA/cuda-13.3/bin"
RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_STAT = re.compile(r"gpu stats: hits (\d+) misses (\d+) slots (\d+)")
LENS = [4096, 32768]


def one(depth, L, rep):
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""),
           "STRATA_NEMOTRON_PREFETCH": str(depth)}
    log = os.path.join(OUT, "quick_d%d_%d_%d.log" % (depth, L, rep))
    args = [EXE, "--cuda", "--model", GGUF, "--prompt-ids-file", os.path.join(PDIR, "prompt%d.txt" % L),
            "--max-ctx", "40960", "--max-new", "8", "--vram-frac", "0.96", "--timing"]
    with open(log, "wb", buffering=0) as fh:
        rc = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT).returncode
    text = open(log, "rb").read().decode("utf-8", "replace")
    pp, st = RE_PP.search(text), RE_STAT.search(text)
    print("d=%-3d len=%-6d rc=%d PP=%s tok/s  hits/misses/slots=%s" % (
        depth, L, rc, pp.group(3) if pp else "?", "/".join(st.groups()) if st else "?"), flush=True)
    return depth, L, rep, float(pp.group(3)) if pp else -1.0


def main():
    os.makedirs(OUT, exist_ok=True)
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    depths = [int(x) for x in sys.argv[2:]] or [0, 8]
    rows = []
    for rep in range(repeats):
        for L in LENS:
            for d in depths:
                rows.append(one(d, L, rep))
    best = {}
    for d, L, _r, pp in rows:
        best[(d, L)] = max(best.get((d, L), 0.0), pp)
    print("--- вердикт (max PP по рукам) ---", flush=True)
    for L in LENS:
        base = best.get((0, L), 0.0)
        for d in depths[1:]:
            v = best.get((d, L), 0.0)
            print("len=%-6d d0=%.1f d%d=%.1f  %+.1f%%" % (L, base, d, v, 100.0 * (v / base - 1.0) if base else 0.0),
                  flush=True)


if __name__ == "__main__":
    main()
