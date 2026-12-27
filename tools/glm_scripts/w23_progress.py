#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Живой прогресс сетки W23: строка раз в interval секунд.

Окно запускается отдельно (см. glm/scripts/open_w23_progress.ps1), читает
логи очередей, jsonl результатов, /metrics движка и nvidia-smi.

Usage: python -X utf8 w23_progress.py [--port 8197] [--interval 10]
"""
import argparse
import json
import os
import pathlib
import subprocess
import time
import urllib.request

BASE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality")
TEXT = ["arc", "winogrande", "truthfulqa", "mmlu", "hellaswag", "gsm8k", "math500"]
CODE = ["humaneval", "mbpp"]
TARGETS = {"mmlu": 14042, "hellaswag": 10042, "gsm8k": 1319, "arc": 1172, "winogrande": 1267,
           "truthfulqa": 817, "math500": 500, "humaneval": 164, "mbpp": 974, "ifeval": 541}


def http_json(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def gpu():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8).stdout.strip()
        return out.replace(", ", "/") + " MiB/%"
    except Exception:
        return "?"


def rows_of(path):
    if not path.exists():
        return 0
    n = 0
    with open(path, "rb") as fh:
        for line in fh:
            if line.strip():
                n += 1
    return n


def ok_rows(path):
    ok = 0
    if not path.exists():
        return 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.strip() and '"ok": true' in line:
                ok += 1
    return ok


def proc_alive(name):
    try:
        import psutil
        for p in psutil.process_iter(['name']):
            if (p.info.get('name') or '').lower() == name.lower():
                return True
    except Exception:
        pass
    return False


def mbpp_last(log):
    if not log.exists():
        return ""
    last = ""
    with open(log, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("{"):
                last = line
    try:
        d = json.loads(last)
        return "i=%s/%s %.0fs ok=%s" % (d.get("i"), d.get("n"), d.get("sec", 0), d.get("ok"))
    except Exception:
        return last[:60]


def block(res, label, port):
    lines = []
    for t in TEXT:
        p = res / (t + ".jsonl")
        n = rows_of(p)
        if n or p.exists():
            ok = ok_rows(p)
            acc = " acc=%.4f (%d/%d)" % (ok / n, ok, n) if n else ""
            lines.append("  %-11s %6s/%-6s%s" % (t, n, TARGETS.get(t, "?"), acc))
    code = res / "code"
    n = rows_of(code / "humaneval.jsonl")
    o = ok_rows(code / "humaneval.jsonl")
    lines.append("  %-11s %6s/%-6s  acc=%.4f (%d/%d)" % ("humaneval", n, TARGETS["humaneval"], o / n if n else 0, o, n))
    mp = code / "mbpp-qwen4.jsonl"
    if not mp.exists():
        mp = code / "qwen4.jsonl"
    mm = rows_of(mp)
    mo = ok_rows(mp)
    lines.append("  %-11s %6s/%-6s  acc=%.4f (%d/%d)  %s" % ("mbpp", mm, TARGETS["mbpp"], mo / mm if mm else 0, mo, mm,
                                                            mbpp_last(code / "mbpp.log")))
    n = rows_of(res / "ifeval.jsonl")
    lines.append("  %-11s %6s/%-6s" % ("ifeval", n, TARGETS["ifeval"]))
    m = http_json("http://127.0.0.1:%d/metrics" % port)
    live = (m or {}).get("live") or {}
    eng = (m or {}).get("engine") or {}
    lt = ((http_json("http://127.0.0.1:%d/v1/status" % port) or {}).get("last_timings") or {})
    # у nemotron --http нет /metrics: жив ли — по /v1/models; занятый запросом сервер отвечает не сразу
    v1 = True if m else bool(http_json("http://127.0.0.1:%d/v1/models" % port, timeout=5))
    if m:
        status = "жив"
    elif v1:
        status = "жив (метрик нет у nemotron)"
    else:
        alive = proc_alive("strata-nemotron.exe" if port == 8198 else "strata.exe")
        status = "жив, ЗАНЯТ запросом (HTTP не отвечает)" if alive else "НЕ ОТВЕЧАЕТ (процесса движка нет)"
    print("== %s  порт %s  %s" % (label, port, status), flush=True)
    if m:
        print("   движок: kv=%s kv_resident=%s spec=%s prefill_cap=%s | live: %s/%s gen=%s tok_s=%s pp=%s elapsed=%ss" % (
            eng.get("kv"), eng.get("kv_resident"), eng.get("spec"), eng.get("prefill_cap"),
            live.get("state"), live.get("phase"), live.get("generated"), live.get("tok_s"),
            live.get("prefill_tok_s_mean"), live.get("elapsed_s")), flush=True)
        if lt:
            print("   последний запрос: prompt_n=%s pp=%.1f tok/s | predicted_n=%s tg=%.1f tok/s (draft %s/%s принято)" % (
                lt.get("prompt_n"), lt.get("prompt_per_second", 0), lt.get("predicted_n"),
                lt.get("predicted_per_second", 0), lt.get("draft_n_accepted"), lt.get("draft_n")), flush=True)
    print("\n".join(lines), flush=True)
    print("   GPU %s" % gpu(), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8197)
    ap.add_argument("--interval", type=int, default=10)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("СЕТКА W23 — обновлено %s (каждые %d с)\n" % (time.strftime("%d.%m %H:%M:%S"), a.interval), flush=True)
        q4 = BASE / "results-qwen4"
        if q4.exists():
            block(q4, "qwen4 (results-qwen4)", a.port)
        nemo = BASE / "results-nemotron"
        if nemo.exists():
            block(nemo, "nemotron (results-nemotron)", 8198)
        tail_lines()
        if a.once:
            return 0
        time.sleep(a.interval)


def tail_lines():
    logs = {"qwen4-очередь": r"F:/tmp/w23-queue-1226.log", "nemotron-очередь": r"F:/tmp/w23-nemotron-queue.log",
            "сторож": r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-26_session/w23-watch.log",
            "nemotron-сервер": r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality/serve_nemotron.log"}
    for name, p in logs.items():
        try:
            data = pathlib.Path(p).read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        if data:
            print("-- %s: %s" % (name, " | ".join(x.strip() for x in data[-2:])), flush=True)


if __name__ == "__main__":
    main()
