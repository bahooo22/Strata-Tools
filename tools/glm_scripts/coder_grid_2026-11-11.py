#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Coder-сетка KAT на сборке kit-all: max-окно -> параметры на нём -> сетка -> параметры каждого окна.

Шаги:
  1. диагностика максимального окна: 128k..256k, старт serve, фактический n_ctx из /props;
  2. свип att/super на найденном максимуме;
  3. полная сетка 64k..max с лучшими параметрами максимального окна, 2 повтора;
  4. лучшие параметры ДЛЯ КАЖДОГО окна: att 256/512, super 8 на окнах <= 96k, плюс лучший
     набор шага 2; победитель по pp при живом tg;
  5. итоговая сетка с per-window лучшими параметрами, 2 повтора, свод.

Один GPU-прогон за раз; результаты JSONL и markdown в каталог сессии.
Запуск: python -X utf8 coder_grid_2026-11-11.py
"""
from __future__ import annotations

import json
import pathlib
import re
import statistics
import subprocess
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
KIT = ROOT / "engine-kit-kitall"
EXE = KIT / "build-kit" / "strata-q36.exe"
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
MASTER = pathlib.Path(r"E:/tmp/master.txt")
SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
GRID_DIR = SESSION / "coder-grid"
BASE = ROOT / "harness" / "config" / "strata-kitall-96k-fa-super.json"
OUT_JSONL = SESSION / "coder-grid-2026-11-11.jsonl"
OUT_MD = SESSION / "coder-grid-2026-11-11.md"

CHARS = {"64k": 190000, "80k": 230000, "96k": 260000, "128k": 380000, "160k": 440000}
CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}
PRE = "2048"
PP_TG = re.compile(r"read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")


def base_profile() -> dict:
    return json.loads(BASE.read_text(encoding="utf-8"))


def make_cfg(name: str, ctx: int, att: int, super_n: int, port: int) -> pathlib.Path:
    d = base_profile()
    args = d["args"]
    if "--max-context" in args:
        args[args.index("--max-context") + 1] = str(ctx)
    if "--att-mb" in args:
        args[args.index("--att-mb") + 1] = str(att)
    d["model_name"] = name
    d["port"] = port
    d["env"] = {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": str(super_n)}
    d["log"] = str(GRID_DIR / (name + ".log"))
    cfg = pathlib.Path(rf"E:/tmp/{name}.json")
    cfg.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return cfg


def run_point(step: str, name: str, ctx: int, att: int, super_n: int, chars: int, port: int,
              start_timeout: int = 300) -> dict:
    cfg_path = make_cfg(name, ctx, att, super_n, port)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    elog = pathlib.Path(cfg["log"])
    elog.parent.mkdir(parents=True, exist_ok=True)
    log_start = elog.stat().st_size if elog.exists() else 0
    slog = pathlib.Path(rf"E:/tmp/{name}_server.log")
    rec = {"step": step, "name": name, "want_ctx": ctx, "att": att, "super": super_n,
           "chars": chars, "port": port, "ok": False}
    t0 = time.time()
    with slog.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(PY), "-m", "serve.server", "--engine", "strata",
                                 "--config", str(cfg_path), "--port", str(port)],
                                cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
        try:
            props = None
            deadline = t0 + start_timeout
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/props", timeout=2) as r:
                        props = json.load(r)
                    if props:
                        break
                except Exception:
                    time.sleep(2)
            if not props:
                rec["reason"] = "старт не удался"
                rec["seconds"] = round(time.time() - t0, 1)
                rec["log_tail"] = slog.read_text(encoding="utf-8", errors="replace")[-400:]
                return rec
            rec["n_ctx"] = props.get("n_ctx") or props.get("n_ctx_train")
            body = json.dumps({"model": cfg["model_name"],
                               "messages": [{"role": "user",
                                             "content": MASTER.read_text(encoding="utf-8",
                                                                         errors="replace")[:chars]}],
                               "max_tokens": 256, "temperature": 0}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                         headers={"Content-Type": "application/json"})
            resp = None
            for attempt in range(120):
                try:
                    with urllib.request.urlopen(req, timeout=3600) as r:
                        resp = json.load(r)
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 503 or attempt == 119:
                        raise
                time.sleep(5)
            rec["usage"] = resp.get("usage") if resp else None
            rec["finish"] = (resp.get("choices") or [{}])[0].get("finish_reason") if resp else None
            text = elog.read_text(encoding="utf-8", errors="replace")[log_start:] if elog.exists() else ""
            for line in reversed(text.splitlines()):
                m = PP_TG.search(line)
                if m:
                    rec["prefill_ms"] = int(m.group(1))
                    rec["pp"] = float(m.group(2))
                    rec["gen_ms"] = int(m.group(4))
                    rec["tg"] = float(m.group(5))
                    break
            rec["ok"] = rec.get("pp") is not None
            rec["seconds"] = round(time.time() - t0, 1)
            return rec
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()


def append(rec: dict) -> None:
    with OUT_JSONL.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    GRID_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSONL.write_text("", encoding="utf-8")
    if not EXE.is_file():
        print("ПРОВАЛ: нет exe %s" % EXE)
        return 2
    port = 8101

    # 1. диагностика максимального окна
    print("=== шаг 1: максимальное окно ===", flush=True)
    max_ok = None
    max_rec = None
    for ctx in (131072, 147456, 163840, 180224, 196608, 229376):
        rec = run_point("max", "coder-max-%dk" % (ctx // 1024), ctx, 256, 4, 2000, port)
        append(rec)
        print("  %d: ok=%s n_ctx=%s pp=%s %s" % (ctx, rec["ok"], rec.get("n_ctx"),
                                                 rec.get("pp"), rec.get("reason", "")), flush=True)
        if not rec["ok"]:
            break
        max_ok, max_rec = ctx, rec
        port += 1
    if max_ok is None:
        print("ПРОВАЛ: не стартовало даже 128k")
        return 1
    print("максимальное окно: %d (n_ctx=%s)" % (max_ok, max_rec.get("n_ctx")), flush=True)
    max_chars = CHARS["160k"]
    wmax = "%dk" % (max_ok // 1024)
    windows = ["64k", "80k", "96k", "128k", "160k"]
    if max_ok > CTX["160k"]:
        windows.append(wmax)

    def ctx_of(w: str) -> int:
        return max_ok if w == wmax and max_ok > CTX["160k"] else CTX[w]

    # 2. лучшие параметры на максимальном окне
    print("=== шаг 2: параметры на %s ===" % wmax, flush=True)
    sweep = [(256, 4), (512, 4), (128, 4), (256, 8), (256, 1)]
    best_max = None
    for att, sn in sweep:
        rec = run_point("params-max", "coder-param-a%d-s%d" % (att, sn), max_ok, att, sn, max_chars, port + 1)
        append(rec)
        print("  att=%d super=%d: ok=%s pp=%s tg=%s %s"
              % (att, sn, rec["ok"], rec.get("pp"), rec.get("tg"), rec.get("reason", "")), flush=True)
        if rec["ok"] and (best_max is None or rec["pp"] > best_max["pp"]):
            best_max = rec
    if best_max is None:
        print("ПРОВАЛ: ни одна конфигурация не дала pp")
        return 1
    attr_m, snr_m = best_max["att"], best_max["super"]
    print("лучшие на %s: att=%d super=%d (pp=%.1f tg=%.1f)"
          % (wmax, attr_m, snr_m, best_max["pp"], best_max["tg"]), flush=True)

    # 3. полная сетка с параметрами максимума, 2 повтора
    print("=== шаг 3: сетка (att=%d super=%d) ===" % (attr_m, snr_m), flush=True)
    for rep in (1, 2):
        for w in windows:
            rec = run_point("grid", "coder-grid-%s-r%d" % (w, rep), ctx_of(w), attr_m, snr_m,
                            CHARS.get(w, max_chars), port + 2)
            rec["rep"], rec["window"] = rep, w
            append(rec)
            print("  %s r%d: ok=%s pp=%s tg=%s %s"
                  % (w, rep, rec["ok"], rec.get("pp"), rec.get("tg"), rec.get("reason", "")), flush=True)

    # 4. лучшие параметры для каждого окна
    print("=== шаг 4: параметры для каждого окна ===", flush=True)
    best_per_window = {wmax: (attr_m, snr_m, best_max["pp"], best_max["tg"])}
    for w in windows:
        if w == wmax:
            continue
        cands = [(256, 4), (512, 4)]
        if ctx_of(w) <= CTX["96k"]:
            cands.append((256, 8))
        best = None
        for att, sn in cands:
            rec = run_point("per-window", "coder-tune-%s-a%d-s%d" % (w, att, sn), ctx_of(w),
                            att, sn, CHARS[w], port + 3)
            rec["window"] = w
            append(rec)
            print("  %s att=%d super=%d: ok=%s pp=%s tg=%s %s"
                  % (w, att, sn, rec["ok"], rec.get("pp"), rec.get("tg"),
                     rec.get("reason", "")), flush=True)
            if rec["ok"] and (best is None or rec["pp"] > best["pp"]):
                best = rec
        if best is None:
            print("  %s: ни одна конфигурация не дала pp" % w, flush=True)
            best_per_window[w] = (attr_m, snr_m, None, None)
        else:
            best_per_window[w] = (best["att"], best["super"], best["pp"], best["tg"])
            print("  %s лучшие: att=%d super=%d (pp=%.1f tg=%.1f)"
                  % (w, best["att"], best["super"], best["pp"], best["tg"]), flush=True)

    # 5. итоговая сетка с per-window лучшими параметрами, 2 повтора
    print("=== шаг 5: итоговая сетка (per-window) ===", flush=True)
    for rep in (1, 2):
        for w in windows:
            att, sn = best_per_window[w][0], best_per_window[w][1]
            rec = run_point("final", "coder-final-%s-r%d" % (w, rep), ctx_of(w), att, sn,
                            CHARS.get(w, max_chars), port + 4)
            rec["rep"], rec["window"] = rep, w
            append(rec)
            print("  %s r%d att=%d super=%d: ok=%s pp=%s tg=%s %s"
                  % (w, rep, att, sn, rec["ok"], rec.get("pp"), rec.get("tg"),
                     rec.get("reason", "")), flush=True)

    # 6. свод
    rows = [json.loads(line) for line in OUT_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
    final = [r for r in rows if r.get("step") == "final" and r.get("ok")]
    lines = ["# Coder-сетка KAT на kit-all (11.11.2026)", "",
             "Максимальное окно: %d (фактический n_ctx=%s). FA=all, KV q4_0, MTP 0, prefill %s."
             % (max_ok, max_rec.get("n_ctx"), PRE), "",
             "## Лучшие параметры по окнам", "",
             "| окно | att | super | пробный pp | пробный tg |", "| --- | --- | --- | --- | --- |"]
    for w in windows:
        att, sn, pp, tg = best_per_window[w]
        lines.append("| %s | %d | %d | %s | %s |"
                     % (w, att, sn, "%.1f" % pp if pp else "—", "%.1f" % tg if tg else "—"))
    lines += ["", "## Итоговая сетка (2 повтора)", "",
              "| окно | att | super | повторы | pp медиана | tg медиана |",
              "| --- | --- | --- | --- | --- | --- |"]
    for w in windows:
        sel = [r for r in final if r.get("window") == w]
        att, sn = best_per_window[w][0], best_per_window[w][1]
        if not sel:
            lines.append("| %s | %d | %d | 0 | — | — |" % (w, att, sn))
            continue
        lines.append("| %s | %d | %d | %d | %.1f | %.1f |"
                     % (w, att, sn, len(sel), statistics.median(r["pp"] for r in sel),
                        statistics.median(r["tg"] for r in sel)))
    lines += ["", "Первичник: `coder-grid-2026-11-11.jsonl` (каждая строка — прогон)."]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
