#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг B плана vivid-mesa-erne: A/B async-routing одной серией на целевом контексте.

Руки отличаются только STRATA_NEMOTRON_NOSYNC_ROUTING (0 — блокирующее чтение роутинга и shared-цепочка
после групп, как в коммите A; 1 — pinned D2H на боковом стриме и shared-цепочка, заполняющая окно сортировки).
Промпт, размещения и порядок арифметики идентичны, поэтому разница рук — чистый эффект конвейера роутинга.

usage: python nem_stepB_ab_1218.py [ctx] [repeats] [prompt]

Логи: ..\\2026-12-18_session\\perf-audit-1218\\stepB\\AB-SUMMARY.txt
"""

import os
import re
import subprocess
import sys
import time

OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/stepB"
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PROMPT_32K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt32768.txt"
PROMPT_200K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt204800.txt"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_STEP = re.compile(r"^gen\[(\d+)\] step ([\d.]+)s", re.M)
RE_GPU = re.compile(r"^gpu: .*", re.M)

ARMS = [
    ("rs0", {"STRATA_NEMOTRON_NOSYNC_ROUTING": "0"}),
    ("rs1", {"STRATA_NEMOTRON_NOSYNC_ROUTING": "1"}),
]


def run_arm(tag, extra, ctx, prompt, max_new, repeats):
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **extra}
    rows = []
    for i in range(repeats):
        log = os.path.join(OUT, "ab_%s_%d.log" % (tag, i))
        args = [EXE, "--cuda", "--model", GGUF, "--prompt-ids-file", prompt,
                "--max-ctx", str(ctx), "--max-new", str(max_new), "--vram-frac", "0.96", "--timing"]
        t0 = time.time()
        with open(log, "wb", buffering=0) as fh:
            p = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT)
        wall = time.time() - t0
        text = open(log, "rb").read().decode("utf-8", "replace")
        pp = RE_PP.search(text)
        found = [(int(a), float(b)) for a, b in RE_STEP.findall(text)]
        pick = [t for j, t in found if t > 0 and j >= 2] or [t for _j, t in found if t > 0]
        tg = 1.0 / sorted(pick)[len(pick) // 2] if pick else 0.0
        gline = RE_GPU.search(text)
        print("%-6s #%d rc=%d wall=%.1fs PP=%s tok/s TG=%.1f tok/s" % (
            tag, i, p.returncode, wall, pp.group(3) if pp else "?", tg), flush=True)
        rows.append((tag, i, p.returncode, wall, float(pp.group(3)) if pp else None, tg,
                     (pp.group(1) if pp else "?"), (gline.group(0) if gline else "")))
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    ctx = int(sys.argv[1]) if len(sys.argv) > 1 else 40960
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    prompt = sys.argv[3] if len(sys.argv) > 3 else PROMPT_32K
    max_new = "24" if "204800" in prompt else "1"
    all_rows = []
    for rnd in range(repeats):
        for tag, extra in ARMS:          # перемешивание рук по кругу, чтобы дрейф стенда не искалель эффект
            all_rows += run_arm(tag, extra, ctx, prompt, max_new, 1)
    with open(os.path.join(OUT, "AB-SUMMARY.txt"), "w", encoding="utf-8") as fh:
        fh.write("# шаг B: async routing + shared-цепочка над сортировкой, ctx=%d, prompt=%s, max-new=%s, vram-frac 0.96\n"
                 % (ctx, os.path.basename(prompt), max_new))
        fh.write("# exe %s, руки чередуются (rs0, rs1, rs0, rs1, ...)\n" % EXE)
        for tag, i, rc, wall, pp, tg, pps, gline in all_rows:
            fh.write("%-6s #%d rc=%d wall=%6.1f PP=%8.1f (%s s) TG=%6.1f\n" % (tag, i, rc, wall, pp or -1, pps, tg or -1))
            if i == 0:
                fh.write("       %s\n" % gline)
        best = {}
        for tag, _i, rc, _w, pp, _t, _p, _g in all_rows:
            if rc == 0 and pp:
                best[tag] = max(best.get(tag, 0.0), pp)
        if "rs0" in best and "rs1" in best:
            fh.write("\nвердикт: rs1 / rs0 = %.1f / %.1f tok/s = %+.1f%%  (%.2f с -> %.2f с на прогон)\n"
                     % (best["rs1"], best["rs0"], 100.0 * (best["rs1"] / best["rs0"] - 1.0),
                        204800.0 / best["rs0"], 204800.0 / best["rs1"]))
    open(os.path.join(OUT, "DONE_AB"), "w").write("ok\n")
    print("summary ->", os.path.join(OUT, "AB-SUMMARY.txt"), flush=True)


if __name__ == "__main__":
    main()
