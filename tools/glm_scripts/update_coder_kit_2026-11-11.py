#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Обновить профили/правила/батник комплекта по итогам coder-сетки.

Читает `coder-grid-2026-11-11.jsonl` (шаг 4 — лучшие параметры каждого окна; шаг 5 — финальная
сетка), пишет:
  harness/config/strata-coder-<window>.json   — профили запуска на сборке kit-all;
  harness/scripts/run_strata_coder_max.bat   — батник максимального окна;
  harness/kit/recommend.py STRATA_RULES      — окна до максимума с per-window att/super;
  harness/kit/models.json (KAT, engine strata) — pp/tg/att/super и первичник.

Запуск: python -X utf8 update_coder_kit_2026-11-11.py [--write]
Без --write печатает план и ничего не пишет.
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
GRID = SESSION / "coder-grid-2026-11-11.jsonl"
KIT_BASE = ROOT / "harness" / "config" / "strata-kitall-96k-fa-super.json"
RECOMMEND = ROOT / "harness" / "kit" / "recommend.py"
MODELS = ROOT / "harness" / "kit" / "models.json"
BAT = ROOT / "harness" / "scripts" / "run_strata_coder_max.bat"
MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}
WINDOWS = ["64k", "80k", "96k", "128k", "160k", "224k"]


def load_rows() -> list[dict]:
    if not GRID.is_file():
        raise SystemExit("нет %s" % GRID)
    return [json.loads(l) for l in GRID.read_text(encoding="utf-8").splitlines() if l.strip()]


def per_window(rows: list[dict]) -> dict[str, dict]:
    """Лучшие параметры каждого окна из шага 4 и медианы финальной сетки из шага 5."""
    tune = {}
    for r in rows:
        if r.get("step") == "per-window" and r.get("ok") and r.get("window"):
            cur = tune.get(r["window"])
            if cur is None or r["pp"] > cur["pp"]:
                tune[r["window"]] = r
    final = {}
    for w in WINDOWS:
        sel = [r for r in rows if r.get("step") == "final" and r.get("window") == w and r.get("ok")]
        if sel:
            final[w] = {"pp": statistics.median(r["pp"] for r in sel),
                        "tg": statistics.median(r["tg"] for r in sel), "n": len(sel)}
    max_ctx = max(r["want_ctx"] for r in rows if r.get("step") == "max" and r.get("ok"))
    return {"tune": tune, "final": final, "max_ctx": max_ctx}


def main() -> int:
    write = "--write" in sys.argv
    data = per_window(load_rows())
    tune, final, max_ctx = data["tune"], data["final"], data["max_ctx"]
    max_name = "%dk" % (max_ctx // 1024)
    if not final:
        print("ПРОВАЛ: в JSONL нет ни одного финального прогона (шаг 5 не завершён)")
        return 2
    if max_name not in tune and max_name not in final:
        print("ПРЕДУПРЕЖДЕНИЕ: нет окна %s в шаге 4/5" % max_name)
    base = json.loads(KIT_BASE.read_text(encoding="utf-8"))
    plan = []
    for w in WINDOWS:
        if w not in final:
            continue
        ctx = max_ctx if w == max_name else CTX[w]
        att = tune.get(w, {}).get("att", 256)
        sup = tune.get(w, {}).get("super", 8)
        plan.append((w, ctx, att, sup, final[w]["pp"], final[w]["tg"], final[w]["n"]))
        if write:
            d = json.loads(json.dumps(base))
            args = d["args"]
            args[args.index("--max-context") + 1] = str(ctx)
            if "--att-mb" in args:
                args[args.index("--att-mb") + 1] = str(att)
            if "--vram-reserve-mib" in args:
                args[args.index("--vram-reserve-mib") + 1] = "512"
            d["model_name"] = "coder-%s" % w
            d["port"] = 8110 + WINDOWS.index(w)
            d["env"] = {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": str(sup)}
            d["log"] = str(SESSION / "coder-kit" / ("coder-%s.log" % w))
            out = ROOT / "harness" / "config" / ("strata-coder-%s.json" % w)
            out.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("первичник: %s" % GRID)
    print("%-6s %8s %4s %6s %8s %8s %3s" % ("окно", "ctx", "att", "super", "pp", "tg", "n"))
    for w, ctx, att, sup, pp, tg, n in plan:
        print("%-6s %8d %4d %6d %8.1f %8.1f %3d" % (w, ctx, att, sup, pp, tg, n))
    if not write:
        print("(план; --write запишет профили, правила, models.json и батник)")
        return 0
    # STRATA_RULES: окна до максимума, att/super из per-window
    src_lines = RECOMMEND.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(src_lines) if l.startswith("STRATA_RULES = ["))
    end = next(i for i, l in enumerate(src_lines[start:], start) if l.startswith("]"))
    new_rules = ["STRATA_RULES = ["]
    for w, ctx, att, sup, pp, tg, n in plan:
        prof = "strata-coder-%s" % w
        new_rules.append('    {"window": %d, "att_mb": %d, "reserve_mib": 512, "super_chunk": %d, "mtp": 0,'
                         % (ctx, att, sup))
        new_rules.append('     "src": "harness/config/%s.json"},' % prof)
    new_rules.append("]")
    src_lines[start:end + 1] = new_rules
    RECOMMEND.write_text("\n".join(src_lines) + "\n", encoding="utf-8", newline="\n")
    # models.json: окна KAT для engine strata
    md = json.loads(MODELS.read_text(encoding="utf-8"))
    kat = next(m for m in md["models"] if m["short"] == "kat")
    keep = [w for w in kat["windows"] if w.get("engine") != "strata"]
    add = []
    for w, ctx, att, sup, pp, tg, n in plan:
        add.append({"window": ctx, "engine": "strata", "pp": round(pp, 1), "tg": round(tg, 1),
                    "att_mb": att, "reserve_mib": 512, "super_chunk": sup,
                    "src": "glm/2026-11-11_session/coder-grid-2026-11-11.jsonl",
                    "note": "медиана %d повторов, coder-сетка 11.11" % n})
    kat["windows"] = add + keep
    md["date"] = "2026-11-11"
    MODELS.write_text(json.dumps(md, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    # батник максимального окна
    mw = plan[-1]
    BAT.write_text("@echo off\r\n"
                   "chcp 65001 >nul\r\n"
                   "rem Coder max window %s (%d): att %d, super %d, reserve 512. Built by coder grid 11.11.\r\n"
                   "set STRATA_Q36_FA_LAYER=all\r\n"
                   "set STRATA_Q36_SUPER_CHUNK=%d\r\n"
                   "\"C:\\Projects\\Strata-3060Ti\\engine-kit-kitall\\build-kit\\strata-q36.exe\" --native \"%s\" "
                   "--max-context %d --chunk 128 --batch 1 --no-graph --prefill 2048 --mtp 0 --draft-vocab 8192 "
                   "--kv-type q4_0 --vram-reserve-mib 512 --att-mb %d\r\n"
                   % (mw[0], mw[1], mw[2], mw[3], mw[3], MODEL, mw[1], mw[2]),
                   encoding="utf-8", newline="")
    print("записано: профили strata-coder-*.json, recommend.py, models.json, run_strata_coder_max.bat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
