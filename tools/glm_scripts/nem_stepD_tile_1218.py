#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг D: варианты FA-тайла и фазовый профиль ядра (без пересборки - флаги окружения).

Режимы:
  prof <ctx> <prompt> [tiles..]  - STRATA_NEMOTRON_FA_PROF=1, пишет доли фаз Kload/QK/Vload/softmax/PV
  ab   <ctx> <prompt> <repeats> [tiles..] - чередующиеся руки STRATA_NEMOTRON_FA_TILE, PP/TG

usage: python nem_stepD_tile_1218.py prof 40960 prompt32768.txt 16x32 4x32
       python nem_stepD_tile_1218.py ab 245760 prompt204800.txt 2 16x32 4x32
"""

import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GLM = os.path.dirname(HERE)
OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepD")
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_PP = re.compile(r"prompt total:\s*([\d.]+)s \((\d+) tokens,\s*([\d.]+) tok/s\)")
RE_STEP = re.compile(r"^gen\[(\d+)\] step ([\d.]+)s", re.M)
RE_FA = re.compile(r"fa prof n=(\d+) P=(\d+): Kload ([\d.]+)% QK ([\d.]+)% Vload ([\d.]+)% softmax ([\d.]+)% PV ([\d.]+)%")


def run(tag, extra, ctx, prompt, max_new, log):
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), **extra}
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
    fas = RE_FA.findall(text)
    print("%-10s rc=%d wall=%.1fs PP=%s TG=%.1f fa_rows=%d" % (
        tag, p.returncode, wall, pp.group(3) if pp else "?", tg, len(fas)), flush=True)
    return p.returncode, wall, (float(pp.group(3)) if pp else 0.0), tg, fas


def parse_arm(tok):
    """"4x32" -> ("4x32", {}) ; "4x32@STRATA_NEMOTRON_FA_PIPE=0" -> (tile, env) ; "pipe@..." -> (None, env)"""
    name, _, rest = tok.partition("@")
    env = {}
    for kv in [x for x in rest.split(";") if x]:
        k, _, v = kv.partition("=")
        env[k] = v
    if "x" in name:
        env.setdefault("STRATA_NEMOTRON_FA_TILE", name)
    return (name, env)


def main():
    mode = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    if mode == "prof":
        ctx = int(sys.argv[2]); prompt = sys.argv[3]
        tiles = sys.argv[4:] or ["16x32", "4x32"]
        rep = open(os.path.join(OUT, "FAPROF-SUMMARY.txt"), "w", encoding="utf-8")
        for tl in tiles:
            rc, wall, pp, tg, fas = run("prof_" + tl, {"STRATA_NEMOTRON_FA_TILE": tl,
                                                       "STRATA_NEMOTRON_FA_PROF": "1"},
                                        ctx, prompt, "1", os.path.join(OUT, "prof_%s.log" % tl))
            rows = [tuple(float(x) for x in f[2:]) for f in fas]
            rep.write("# тайл %s ctx=%d prompt=%s строк профиля=%d\n" % (tl, ctx, os.path.basename(prompt), len(rows)))
            if rows:
                med = [sorted(r)[len(r) // 2] for r in zip(*rows)]
                avg = [sum(r) / len(r) for r in zip(*rows)]
                rep.write("  медиана фаз: Kload %.1f QK %.1f Vload %.1f softmax %.1f PV %.1f\n" % tuple(med))
                rep.write("  среднее фаз: Kload %.1f QK %.1f Vload %.1f softmax %.1f PV %.1f\n" % tuple(avg))
                big = [r for r in rows if sum(r) > 1e6]
                if big:
                    w = [sum(r[i] for r in big) / sum(sum(r) for r in big) * 100 for i in range(5)]
                    rep.write("  по крупным чанкам (n>=?, %d шт): Kload %.1f QK %.1f Vload %.1f softmax %.1f PV %.1f\n"
                              % (len(big), *w))
            rep.write("  PP=%.1f wall=%.1f\n\n" % (pp, wall))
        rep.close()
        print("summary ->", os.path.join(OUT, "FAPROF-SUMMARY.txt"), flush=True)
        open(os.path.join(OUT, "DONE_PROF"), "w").write("ok\n")
    elif mode == "ab":
        ctx = int(sys.argv[2]); prompt = sys.argv[3]; repeats = int(sys.argv[4])
        # токен руки: "4x32", "4x32@K=V;K=V" или "name@K=V;K=V" (name без тайла - дефолт сборки)
        tiles = [parse_arm(x) for x in (sys.argv[5:] or [parse_arm("16x32"), parse_arm("4x32")])]
        max_new = "24" if "204800" in prompt else "8"
        rows = []
        for rnd in range(repeats):
            for tl, extra in tiles:
                rc, wall, pp, tg, _f = run("t%s_r%d" % (tl, rnd), extra, ctx, prompt, max_new,
                                           os.path.join(OUT, "ab_%s_%d.log" % (tl.replace("@", "_"), rnd)))
                rows.append((tl, rnd, rc, wall, pp, tg))
        with open(os.path.join(OUT, "TILE-AB-SUMMARY.txt"), "w", encoding="utf-8") as fh:
            fh.write("# шаг D: FA-тайл, ctx=%d, prompt=%s, vram-frac 0.96, exe %s\n"
                     % (ctx, os.path.basename(prompt), EXE))
            for tl, rnd, rc, wall, pp, tg in rows:
                fh.write("%-7s r%d rc=%d wall=%6.1f PP=%8.1f TG=%6.1f\n" % (tl, rnd, rc, wall, pp, tg))
            best = {}
            for tl, _r, rc, _w, pp, _t in rows:
                if rc == 0 and pp:
                    best[tl] = max(best.get(tl, 0.0), pp)
            base = best.get("16x32") or (min(best.values()) if best else 0.0)
            for tl, pp in sorted(best.items(), key=lambda kv: -kv[1]):
                if base and pp != base:
                    fh.write("\nвердикт: %s / 16x32 = %.1f / %.1f tok/s = %+.1f%% (%.2f с -> %.2f с на прогон)\n"
                             % (tl, pp, base, 100.0 * (pp / base - 1.0),
                                204800.0 / base, 204800.0 / pp))
        print("summary ->", os.path.join(OUT, "TILE-AB-SUMMARY.txt"), flush=True)
        open(os.path.join(OUT, "DONE_AB"), "w").write("ok\n")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
