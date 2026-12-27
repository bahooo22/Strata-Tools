#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг A плана vivid-mesa-erne: A/B bounded-prefetch expert-слотов одним прогоном.

Руки отличаются только STRATA_NEMOTRON_PREFETCH (0 — сериальный staging как до патча,
1 — очередь заданий kPrefetch). Промпт и размещения идентичны, поэтому разница рук —
это чистый эффект конвейеризации staging.

usage: python nem_stepA_ab_1218.py [ctx] [repeats] [prompt]

Логи: ..\\2026-12-18_session\\perf-audit-1218\\stepA\\AB-SUMMARY.txt
"""

import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/stepA"
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PROMPT_32K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt32768.txt"
PROMPT_200K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt204800.txt"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_STEP = re.compile(r"^gen\[(\d+)\] step ([\d.]+)s", re.M)
RE_GPU = re.compile(r"^gpu: .*", re.M)

ARMS = [
    ("pf0", {"STRATA_NEMOTRON_PREFETCH": "0"}),
    ("pf8", {"STRATA_NEMOTRON_PREFETCH": "8"}),
    ("pf16", {"STRATA_NEMOTRON_PREFETCH": "16"}),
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
        all_t = [t for _i, t in found if t > 0]
        warm = [t for i, t in found if t > 0 and i >= 2]
        pick = warm or all_t
        tg = 1.0 / sorted(pick)[len(pick) // 2] if pick else 0.0
        gline = RE_GPU.search(text)
        print("%-6s #%d rc=%d wall=%.1fs PP=%s tok/s TG=%.1f tok/s" % (
            tag, i, p.returncode, wall, pp.group(3) if pp else "?", tg), flush=True)
        rows.append((tag, i, p.returncode, wall,
                     float(pp.group(3)) if pp else None, tg,
                     (pp.group(1) if pp else "?"), (gline.group(0) if gline else "")))
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    ctx = int(sys.argv[1]) if len(sys.argv) > 1 else 40960
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    prompt = sys.argv[3] if len(sys.argv) > 3 else PROMPT_32K
    max_new = "24" if "204800" in prompt else "1"
    all_rows = []
    for tag, extra in ARMS:
        all_rows += run_arm(tag, extra, ctx, prompt, max_new, repeats)
    with open(os.path.join(OUT, "AB-SUMMARY.txt"), "w", encoding="utf-8") as fh:
        fh.write("# шаг A: bounded prefetch expert-слотов, ctx=%d, prompt=%s, max-new=%s, vram-frac 0.96\n"
                 % (ctx, os.path.basename(prompt), max_new))
        fh.write("# exe %s\n" % EXE)
        for tag, i, rc, wall, pp, tg, pps, gline in all_rows:
            fh.write("%-6s #%d rc=%d wall=%6.1f PP=%8.1f (%s s) TG=%6.1f\n" % (tag, i, rc, wall, pp or -1, pps, tg or -1))
            if i == 0:
                fh.write("       %s\n" % gline)
        best = {}
        for tag, _i, rc, _w, pp, _t, _p, _g in all_rows:
            if rc == 0 and pp:
                best[tag] = max(best.get(tag, 0.0), pp)
        if "pf0" in best:
            for tag, pp in sorted(best.items()):
                if tag != "pf0":
                    fh.write("\nвердикт: %s / pf0 = %.1f / %.1f tok/s = %+.1f%%\n"
                             % (tag, pp, best["pf0"], 100.0 * (pp / best["pf0"] - 1.0)))
            fh.write("пороги плана (200k): PP 783 -> >= 950; slot_host 1662 -> < 300 мс/чанк; moe 6.4 -> <= 4.5 с/чанк.\n")
    open(os.path.join(OUT, "DONE_AB"), "w").write("ok\n")
    print("summary ->", os.path.join(OUT, "AB-SUMMARY.txt"), flush=True)


if __name__ == "__main__":
    main()
