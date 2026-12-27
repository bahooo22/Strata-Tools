#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг E: рука smem-стейджа весов IQ4_NL в prefill-ядре (STRATA_DENSE_IQ4NL_SMEM) - A/B и фазы MoE.

Режимы:
  ab   <ctx> <prompt> <repeats> [arms..]  - чередующиеся руки, PP/TG/стена
  prof <ctx> <prompt> [arms..]            - STRATA_NEMOTRON_PROF_MOE=1, медианы полей строки "moe gpu ms/batch"

usage: python nem_stepE_iq4nl_1218.py ab 245760 prompt204800.txt 2
       python nem_stepE_iq4nl_1218.py prof 40960 prompt32768.txt off@STRATA_DENSE_IQ4NL_SMEM=0 on@STRATA_DENSE_IQ4NL_SMEM=1
"""

import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GLM = os.path.dirname(HERE)
OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepE")
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
PDIR = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_STEP = re.compile(r"^gen\[(\d+)\] step ([\d.]+)s", re.M)
RE_MOE = re.compile(r"moe gpu ms/batch:\s*(.+)$", re.M)
RE_KV = re.compile(r"([A-Za-z_0-9+]+)=([\d.]+)")
DEFAULT_ARMS = ["off@STRATA_DENSE_IQ4NL_SMEM=0", "on@STRATA_DENSE_IQ4NL_SMEM=1"]


def parse_arm(tok):
    """name -> (name, env); вид "on@K=V;K=V" или "on" (тогда рука = дефолт сборки)."""
    name, _, rest = tok.partition("@")
    env = {}
    for kv in [x for x in rest.split(";") if x]:
        k, _, v = kv.partition("=")
        env[k] = v
    return name, env


def run(tag, extra, ctx, prompt, max_new, log):
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **extra}
    if not os.path.isabs(prompt):
        prompt = os.path.join(PDIR, prompt)
    t0 = time.time()
    with open(log, "wb", buffering=0) as fh:
        p = subprocess.run([EXE, "--cuda", "--model", GGUF, "--prompt-ids-file", prompt,
                            "--max-ctx", str(ctx), "--max-new", str(max_new), "--vram-frac", "0.96", "--timing"],
                           stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=os.path.dirname(log))
    wall = time.time() - t0
    text = open(log, "rb").read().decode("utf-8", "replace")
    pp = RE_PP.search(text)
    found = [(int(a), float(b)) for a, b in RE_STEP.findall(text)]
    warm = [t for i, t in found if t > 0 and i >= 2] or [t for _i, t in found if t > 0]
    tg = 1.0 / sorted(warm)[len(warm) // 2] if warm else 0.0
    moe = [tuple((k, float(v)) for k, v in RE_KV.findall(line)) for line in RE_MOE.findall(text)]
    print("%-12s rc=%d wall=%.1fs PP=%s TG=%.1f moe_rows=%d" % (
        tag, p.returncode, wall, pp.group(3) if pp else "?", tg, len(moe)), flush=True)
    return p.returncode, wall, (float(pp.group(3)) if pp else 0.0), tg, moe


def bench(name, extra, log):
    """--bench-gpu: строки "bench tc_up/tc_down: us/call ... TFLOP/s ... GB/s" для одной руки."""
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **extra}
    with open(log, "wb", buffering=0) as fh:
        p = subprocess.run([EXE, "--cuda", "--model", GGUF, "--bench-gpu"],
                           stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=os.path.dirname(log))
    text = open(log, "rb").read().decode("utf-8", "replace")
    rows = [ln for ln in text.splitlines() if ln.startswith("bench tc_")]
    print("bench %-8s rc=%d rows=%d" % (name, p.returncode, len(rows)), flush=True)
    return rows


def main():
    mode = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    if mode == "bench":
        arms = [parse_arm(x) for x in (sys.argv[2:] or DEFAULT_ARMS)]
        with open(os.path.join(OUT, "BENCH-SUMMARY.txt"), "w", encoding="utf-8") as fh:
            for name, extra in arms:
                rows = bench(name, extra, os.path.join(OUT, "bench_%s.log" % name))
                fh.write("# рука %s\n" % name)
                for ln in rows:
                    fh.write(ln + "\n")
                fh.write("\n")
        print("summary ->", os.path.join(OUT, "BENCH-SUMMARY.txt"), flush=True)
    elif mode == "ab":
        ctx = int(sys.argv[2]); prompt = sys.argv[3]; repeats = int(sys.argv[4])
        arms = [parse_arm(x) for x in (sys.argv[5:] or DEFAULT_ARMS)]
        max_new = "24" if "204800" in prompt else "8"
        rows = []
        for rnd in range(repeats):
            for name, extra in arms:
                rc, wall, pp, tg, _m = run("%s_r%d" % (name, rnd), extra, ctx, prompt, max_new,
                                           os.path.join(OUT, "ab_%s_%d.log" % (name, rnd)))
                rows.append((name, rnd, rc, wall, pp, tg))
        with open(os.path.join(OUT, "IQ4NL-AB-SUMMARY.txt"), "w", encoding="utf-8") as fh:
            fh.write("# шаг E: smem-стейдж IQ4_NL, ctx=%d, prompt=%s, vram-frac 0.96, exe %s\n"
                     % (ctx, os.path.basename(prompt), EXE))
            for name, rnd, rc, wall, pp, tg in rows:
                fh.write("%-8s r%d rc=%d wall=%7.1f PP=%8.1f TG=%6.1f\n" % (name, rnd, rc, wall, pp, tg))
            best = {}
            med = {}
            for name in {n for n, *_ in rows}:
                vals = sorted(x[4] for x in rows if x[0] == name and x[2] == 0 and x[4])
                if vals:
                    best[name] = vals[-1]
                    med[name] = vals[len(vals) // 2]
            base = med.get("off") or (min(med.values()) if med else 0.0)
            for name, m in sorted(med.items(), key=lambda kv: -kv[1]):
                if base and m != base:
                    fh.write("\nвердикт: %s / off = %.1f / %.1f tok/s (медианы) = %+.1f%% "
                             "(%.1f с -> %.1f с на прогон)\n"
                             % (name, m, base, 100.0 * (m / base - 1.0),
                                float(re.sub(r"[^\d.]", "", os.path.basename(prompt)) or "0") / base,
                                float(re.sub(r"[^\d.]", "", os.path.basename(prompt)) or "0") / m))
            fh.write("\nмаксимумы: %s\n" % ", ".join("%s=%.1f" % (k, v) for k, v in sorted(best.items())))
        print("summary ->", os.path.join(OUT, "IQ4NL-AB-SUMMARY.txt"), flush=True)
    elif mode == "prof":
        ctx = int(sys.argv[2]); prompt = sys.argv[3]
        arms = [parse_arm(x) for x in (sys.argv[4:] or DEFAULT_ARMS)]
        rep = open(os.path.join(OUT, "MOE-PROF-SUMMARY.txt"), "w", encoding="utf-8")
        for name, extra in arms:
            rc, wall, pp, tg, moe = run("prof_" + name, {**extra, "STRATA_NEMOTRON_PROF_MOE": "1"},
                                        ctx, prompt, "1", os.path.join(OUT, "prof_%s.log" % name))
            rep.write("# рука %s ctx=%d prompt=%s строк=%d PP=%.1f wall=%.1f\n" % (
                name, ctx, os.path.basename(prompt), len(moe), pp, wall))
            if moe:
                keys = [k for k, _v in moe[0]]
                cols = {k: [] for k in keys}
                for row in moe:
                    for k, v in row:
                        cols[k].append(v)
                for k in keys:
                    s = sorted(cols[k])
                    rep.write("  %-10s медиана %7.1f  среднее %7.1f  максимум %7.1f\n"
                              % (k, s[len(s) // 2], sum(s) / len(s), s[-1]))
            rep.write("\n")
        rep.close()
        print("summary ->", os.path.join(OUT, "MOE-PROF-SUMMARY.txt"), flush=True)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
