#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Шаг F: закон «размер префилл-чанка -> PP/TG» на HTTP-пути (без пересборки).

Основание (профиль 200k на финальном дереве, 2026-12-18 05:39): за прогон по PCIe принято
450.09 ГБ, промахов слотов растёт ровно на ~2836 на чанк (25 чанков -> 70647), а hits в
префилле = 0. Слот = 5.35 МиБ, матрица эксперта IQ4_XS; 9 MoE-слоёв x 128 экспертов x 3
матрицы = 3456 слотов = 18.5 ГБ на полный набор весов. То есть КАЖДЫЙ чанк заново качает
весь экспертный вес: 25 x 18.5 = 462 ГБ против 18.5 ГБ необходимых. Трафик обратно
пропорционален размеру чанка, поэтому чанк - это рычаг, а не деталь расписания.

Путь HTTP берётся потому, что его чанк задаётся переменной `STRATA_NEMOTRON_HTTP_BATCH`
(nemotron_http.cpp:384-389) и сервер сам печатает меру:
  "prompt N tokens = ... in X ms (Y tok/s), M generated in Z ms (W tok/s)"
CLI-путь так уметь не может: его чанк = min(prompt, 8192) (nemotron_main.cpp:280-283), а
8192 - жёсткий потолок kMaxBatch (nemotron_gpu.cu:932), снимаемый только пересборкой.

Заодно рука 8192 даёт серверную меру TG, которую харнес needle считает иначе.

usage: python nem_batch_law_1218.py [ctx] [chars] [batches..]
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"C:/Projects/Strata-Tools/bench")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

GLM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(GLM, "2026-12-18_session", "perf-audit-1218", "stepF")
EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin"

RE_LINE = re.compile(r"prompt (\d+) tokens = .* in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")
RE_SLOTS = re.compile(r"slots (\d+) x [\d.]+ MiB = [\d.]+ MiB; free at init (\d+) MiB")


def health(port, secs=900):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as r:
                if b"ok" in r.read():
                    return True
        except Exception:
            time.sleep(2)
    return False


def ask(port, text, gen, timeout=1800):
    body = {"messages": [{"role": "user", "content": text + "\n\nСколько будет 2+2? Ответь одним числом."}],
            "max_tokens": gen, "temperature": 0}
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    ctx = int(sys.argv[1]) if len(sys.argv) > 1 else 36864
    chars = int(sys.argv[2]) if len(sys.argv) > 2 else 88556
    batches = [int(x) for x in sys.argv[3:]] or [8192, 4096, 2048, 1024]
    os.makedirs(OUT, exist_ok=True)
    import ctx_bench as cb
    corpus = cb.load_corpus(chars, seed=7)
    print("corpus: %d знаков" % len(corpus), flush=True)
    rows = []
    for b in batches:
        log = os.path.join(OUT, "batch_%d.log" % b)
        env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""),
               "STRATA_NEMOTRON_HTTP_BATCH": str(b)}
        with open(log, "wb") as fh:
            p = subprocess.Popen([EXE, "--model", GGUF, "--http", "8297", "--max-ctx", str(ctx)],
                                 stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=OUT)
        try:
            t0 = time.time()
            if not health(8297):
                print("batch %-5d ЗДОРОВЬЕ НЕ ПОДНЯЛОСЬ" % b, flush=True)
                rows.append((b, 0, 0.0, 0.0, 0.0))
                continue
            load = time.time() - t0
            t1 = time.time()
            text_in = corpus
            for _try in range(4):          # the tokenizer ratio varies: 400 means the window overflowed
                try:
                    ask(8297, text_in, 64)
                    break
                except urllib.error.HTTPError as ex:
                    if ex.code != 400:
                        raise
                    text_in = text_in[: int(len(text_in) * 0.85)]
                    print("batch %-5d 400 -> урезаю до %d знаков" % (b, len(text_in)), flush=True)
            else:
                print("batch %-5d ОКНО НЕ ПОДОШЛО" % b, flush=True)
            gen_wall = time.time() - t1
            # the server writes its measure to a block-buffered stdout: without waiting for the line here the
            # terminate() below discards it, so poll the log for the measure before stopping the child
            for _w in range(20):
                if RE_LINE.search(open(log, "rb").read().decode("utf-8", "replace")):
                    break
                time.sleep(1)
        finally:
            p.terminate()
            try:
                p.wait(timeout=60)
            except Exception:
                p.kill()
        text = open(log, "rb").read().decode("utf-8", "replace")
        m = RE_LINE.search(text)
        if not m:
            print("batch %-5d МЕРЫ НЕТ в %s" % (b, os.path.basename(log)), flush=True)
            rows.append((b, 0, 0.0, 0.0, 0.0))
            continue
        ptok, pms, pps, gtok, gms, gps = int(m.group(1)), int(m.group(2)), float(m.group(3)), \
            int(m.group(4)), int(m.group(5)), float(m.group(6))
        print("batch %-5d rc=%d load=%.0fs PP=%.1f tok/s (%d ток за %.1f с)  TG=%.1f tok/s "
              "(%d ток за %.1f с)" % (b, p.returncode, load, pps, ptok, pms / 1000.0, gps, gtok, gms / 1000.0),
              flush=True)
        rows.append((b, ptok, pps, gps, gen_wall))
    with open(os.path.join(OUT, "BATCH-LAW-SUMMARY.txt"), "w", encoding="utf-8") as fh:
        fh.write("# шаг F: HTTP-чанк -> PP/TG, ctx=%d, корпус %d знаков, exe %s\n" % (ctx, len(corpus), EXE))
        fh.write("batch  токенов  PP tok/s  TG tok/s\n")
        for b, ptok, pps, gps, _w in rows:
            fh.write("%-6d %-9d %-9.1f %.1f\n" % (b, ptok, pps, gps))
        base = next((r[2] for r in rows if r[0] == 8192 and r[2]), 0.0)
        if base:
            for b, _p, pps, _g, _w in rows:
                if pps:
                    fh.write("PP %d / PP 8192 = %.1f / %.1f = %+.1f%%\n" % (b, pps, base, 100.0 * (pps / base - 1.0)))
    print("summary ->", os.path.join(OUT, "BATCH-LAW-SUMMARY.txt"), flush=True)
    pathlib.Path(os.path.join(OUT, "DONE_BATCH")).write_text("ok\n")


if __name__ == "__main__":
    main()
