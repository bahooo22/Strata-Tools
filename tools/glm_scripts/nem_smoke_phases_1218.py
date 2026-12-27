#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Смоук разметки фаз MoE после сборки 01:39: печатает строки профиля на коротком промпте.

Цель одна — убедиться, что accum больше не совпадает с rest (правка mm(5) перед
k_moe_group_accum и новый индексный макет в moe_ev.drain). Математику не проверяем,
для этого отдельный гейтер nem_logits_parity_1218.py.
"""

import os
import re
import subprocess
import sys
import time

EXE = sys.argv[1] if len(sys.argv) > 1 else r"F:/tmp/build-nemotron-1217/strata.exe"
# аргументы после exe: голое число = STRATA_NEMOTRON_PREFETCH, иначе K=V в окружение прогона
EXTRA = {}
for a in sys.argv[2:]:
    if a.isdigit():
        EXTRA["STRATA_NEMOTRON_PREFETCH"] = a
    elif "=" in a:
        k, v = a.split("=", 1)
        EXTRA[k] = v
SUF = "".join("_%s%s" % (k.rsplit("_", 1)[-1].lower(), v) for k, v in sorted(EXTRA.items()))
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PROMPT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt4096.txt"
CUDA = r"F:/CUDA/cuda-13.3/bin"
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/smoke"

KEEP = ("moe gpu ms/batch", "moe host ms/batch", "moe staging ms/batch",
        "mamba gpu ms/batch", "mamba host ms/batch", "slot_host", "UP fallback",
        "expert slots below", "prompt total:", "turns total:")


def main():
    os.makedirs(OUT, exist_ok=True)
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""),
           "STRATA_NEMOTRON_PROF_MOE": "1", "STRATA_NEMOTRON_PROF_MAMBA": "1", **EXTRA}
    log = os.path.join(OUT, "phases_4096%s.log" % SUF)
    args = [EXE, "--cuda", "--model", GGUF, "--prompt-ids-file", PROMPT,
            "--max-ctx", "8192", "--max-new", "2", "--vram-frac", "0.96", "--timing"]
    t0 = time.time()
    with open(log, "wb", buffering=0) as fh:
        rc = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT).returncode
    text = open(log, encoding="utf-8", errors="replace").read()
    print("rc=%d wall=%.1fs log=%s" % (rc, time.time() - t0, log), flush=True)
    for line in text.splitlines():
        if any(k in line for k in KEEP):
            print(line, flush=True)


if __name__ == "__main__":
    main()
