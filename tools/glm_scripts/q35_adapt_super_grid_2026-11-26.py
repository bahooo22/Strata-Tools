from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import re
import statistics
import subprocess
import time

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/adapt-super")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
EXE = pathlib.Path(r"F:/tmp/q35-adapt-super-build/strata-q36.exe")
ROOT = pathlib.Path(r"E:/tmp/cand-q35-adapt-super/terminal")
WINDOWS = {"32k": (32768, 30000, "E:/tmp/master.txt"), "160k": (163840, 440000, "E:/tmp/master.txt"), "200k": (204800, 616000, "E:/tmp/master616k.txt")}
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")

_spec = importlib.util.spec_from_file_location("route_matrix", SCRIPTS / "q35_route_matrix_2026-11-25.py")
_route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_route)
barrier = _route.barrier


def run_point(window: str, n: int, tokens: int) -> dict[str, object]:
    ctx, chars, master = WINDOWS[window]
    label = f"{window}-N{n}"
    answer = OUT / f"{label}-answer.json"
    engine_log = OUT / f"{label}-engine.log"
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"),
            "--exe", str(EXE), "--model", str(MODEL), "--port", "8186", "--ctx", str(ctx),
            "--chars", str(chars), "--master", master, "--super", str(n), "--att", "256", "--reserve", "512",
            "--mtp", "0", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(tokens),
            "--fa", "-2", "--fa-tile", "4", "--server-root", str(ROOT), "--log", str(engine_log),
            "--answer-out", str(answer), "--graph", "--no-thinking"]
    env = dict(os.environ)
    env["STRATA_Q36_SUPER_CHUNK_MAX"] = "16"
    env["STRATA_Q36_SUPER_DIAG"] = "1"
    env["STRATA_ENGINE_STALL_S"] = "120"
    barrier()
    started = time.time()
    result = subprocess.run(argv, cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=3600)
    log = OUT / f"{label}.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    match = RESULT.search(result.stdout)
    text = engine_log.read_text(encoding="utf-8", errors="replace") if engine_log.exists() else ""
    watermark = re.search(r"super-chunk diag:[^\n]+", text)
    answer_data = json.loads(answer.read_text(encoding="utf-8")) if answer.exists() else {}
    return {"window": window, "N": n, "tokens": tokens, "rc": result.returncode,
            "seconds": round(time.time() - started, 2), "pp": float(match.group(1)) if match else None,
            "tg": float(match.group(2)) if match else None, "prefillMs": int(match.group(3)) if match else None,
            "genMs": int(match.group(4)) if match else None, "answer": answer_data.get("content"),
            "watermark": watermark.group(0).strip() if watermark else None, "log": str(log), "engineLog": str(engine_log)}


def verdict(rows: list[dict[str, object]]) -> dict[str, object]:
    result = {"ok": True, "windows": {}}
    for window in ("160k", "200k"):
        mine = [row for row in rows if row["window"] == window]
        base = next((row for row in mine if row["N"] == 8), None)
        answers_equal = all(row["answer"] for row in mine) and len({row["answer"] for row in mine}) == 1
        runs_ok = all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None for row in mine)
        scored = []
        if base and base["pp"] and base["tg"]:
            for row in mine:
                if row["N"] == 8 or row["pp"] is None or row["tg"] is None:
                    continue
                delta_pp = (row["pp"] / base["pp"] - 1) * 100
                delta_tg = (row["tg"] / base["tg"] - 1) * 100
                scored.append((row, delta_pp, delta_tg))
        eligible = [item for item in scored if item[1] >= 5 and item[2] >= -1]
        best = max(eligible or scored, key=lambda item: item[1], default=None)
        delta_pp = best[1] if best else None
        delta_tg = best[2] if best else None
        ok = runs_ok and answers_equal and bool(eligible)
        result["windows"][window] = {"baseN": 8, "bestN": best[0]["N"] if best else None,
                                      "basePp": base["pp"] if base else None, "bestPp": best[0]["pp"] if best else None,
                                      "deltaPpPct": delta_pp, "baseTg": base["tg"] if base else None,
                                      "bestTg": best[0]["tg"] if best else None, "deltaTgPct": delta_tg,
                                      "answersEqual": answers_equal, "runsOk": runs_ok, "eligible": bool(eligible), "ok": ok}
        result["ok"] &= ok
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["sanity", "grid", "all"], default="all")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    if args.stage in {"sanity", "all"}:
        sanity = [run_point("32k", n, 64) for n in (4, 8, 12, 16)]
        (OUT / "summary-sanity.json").write_text(json.dumps({"ok": all(row["rc"] == 0 for row in sanity), "rows": sanity}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rows += sanity
    if args.stage in {"grid", "all"}:
        grid = [run_point(window, n, 256) for window in ("160k", "200k") for n in (4, 8, 12, 16)]
        result = verdict(grid)
        report = {"ok": result["ok"], "rows": grid, "verdict": result}
        (OUT / "summary-grid.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1
    print(json.dumps({"ok": all(row["rc"] == 0 for row in rows), "rows": len(rows)}, ensure_ascii=False))
    return 0 if all(row["rc"] == 0 for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
