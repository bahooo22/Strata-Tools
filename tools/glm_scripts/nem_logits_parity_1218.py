#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Верификация шагов плана vivid-mesa-erne: бит-в-бит логиты и сгенерированные токены.

прогон:   python nem_logits_parity_1218.py run <exe> <tag> [len ...]
          (len = 4096 и/или 32768; пишет logits_<tag>_<len>.bin и tokens_<tag>_<len>.txt)
сверка:   python nem_logits_parity_1218.py cmp <tag_base> <tag_new> [len ...]
          (бит-в-бит по файлам логитов, плюс maxabs/cosine и сравнение токенов)

Мера принята такой, какой её требует план: правки шагов 0/C/A/B/D обязаны не менять ни одного бита в
логитах; если биты разошлись — печать maxabs, cosine и позиции расхождения, чтобы видеть масштаб.
"""

import os
import re
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/parity"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin" + os.pathsep + r"F:/CUDA/cuda-13.3/bin/x64"
PDIR = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron"
RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_TG = re.compile(r"turns total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
DEFAULT_LENS = [4096, 32768]


def run(exe, tag, lens, extra=None):
    os.makedirs(OUT, exist_ok=True)
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **(extra or {})}
    for L in lens:
        pr = os.path.join(PDIR, "prompt%d.txt" % L)
        lg = os.path.join(OUT, "logits_%s_%d.bin" % (tag, L))
        tk = os.path.join(OUT, "tokens_%s_%d.txt" % (tag, L))
        log = os.path.join(OUT, "run_%s_%d.log" % (tag, L))
        args = [exe, "--cuda", "--model", GGUF, "--prompt-ids-file", pr,
                "--max-ctx", "40960", "--max-new", "8", "--vram-frac", "0.96",
                "--timing", "--logits-out", lg, "--tokens-out", tk]
        t0 = time.time()
        with open(log, "wb", buffering=0) as fh:
            p = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT)
        text = open(log, "rb").read().decode("utf-8", "replace")
        pp, tg = RE_PP.search(text), RE_TG.search(text)
        print("run %s/%d rc=%d wall=%.1fs PP=%s TG=%s logits=%s" % (
            tag, L, p.returncode, time.time() - t0,
            pp.group(3) if pp else "?", tg.group(3) if tg else "?", os.path.getsize(lg) if os.path.exists(lg) else "none"),
            flush=True)


def cmp(base, new, lens):
    ok_all = True
    for L in lens:
        fb = os.path.join(OUT, "logits_%s_%d.bin" % (base, L))
        fn = os.path.join(OUT, "logits_%s_%d.bin" % (new, L))
        a = np.fromfile(fb, dtype="<f4")
        b = np.fromfile(fn, dtype="<f4")
        same_bytes = a.tobytes() == b.tobytes()
        fin = np.isfinite(b).all()
        d = np.abs(a.astype(np.float64) - b.astype(np.float64))
        maxabs = float(d.max()) if a.shape == b.shape else float("nan")
        cos = float(np.dot(a.astype(np.float64), b.astype(np.float64)) /
                    (np.linalg.norm(a) * np.linalg.norm(b) + 1e-30))
        argmax = int(np.argmax(a)), int(np.argmax(b))
        tb = open(os.path.join(OUT, "tokens_%s_%d.txt" % (base, L)), encoding="utf-8", errors="replace").read().split()
        tn = open(os.path.join(OUT, "tokens_%s_%d.txt" % (new, L)), encoding="utf-8", errors="replace").read().split()
        tok_same = tb == tn
        ok = same_bytes and tok_same and fin
        ok_all = ok_all and ok
        print("len=%-6d бит-в-бит=%s  токены=%s  конечные=%s  maxabs=%.3e  cos=%.8f  argmax %s -> %s  n=%d" % (
            L, same_bytes, tok_same, fin, maxabs, cos, argmax[0], argmax[1], a.size), flush=True)
        if not same_bytes:
            bad = np.nonzero(d > 0)[0]
            print("   разошлось %d значений, первые позиции: %s" % (bad.size, bad[:8].tolist()), flush=True)
    print("PARITY %s" % ("OK (bit-exact)" if ok_all else "MISMATCH"), flush=True)
    return 0 if ok_all else 1


def main():
    mode = sys.argv[1]
    if mode == "run":
        rest = [x for x in sys.argv[4:] if "=" not in x]
        extra = dict(x.split("=", 1) for x in sys.argv[4:] if "=" in x)
        run(sys.argv[2], sys.argv[3], [int(x) for x in rest] or DEFAULT_LENS, extra)
    elif mode == "cmp":
        lens = [int(x) for x in sys.argv[4:]] or DEFAULT_LENS
        sys.exit(cmp(sys.argv[2], sys.argv[3], lens))
    else:
        print("usage: run <exe> <tag> [len...] | cmp <base> <new> [len...]")
        sys.exit(2)


if __name__ == "__main__":
    main()
