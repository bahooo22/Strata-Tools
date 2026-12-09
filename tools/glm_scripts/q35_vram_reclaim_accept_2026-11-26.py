from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import re
import statistics
import subprocess
import threading
import time

import psutil

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/vram-reclaim")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
BASE_EXE = pathlib.Path(r"F:/tmp/q35-hybrid-base-build/strata-q36.exe")
CAND_EXE = pathlib.Path(r"F:/tmp/q35-vram-reclaim-build/strata-q36.exe")
BASE_ROOT = pathlib.Path(r"E:/tmp/workflow-q35-hybrid-base/terminal")
CAND_ROOT = pathlib.Path(r"E:/tmp/cand-q35-vram-reclaim/terminal")
WINDOWS = {"32k": (32768, 30000, "E:/tmp/master.txt"), "160k": (163840, 440000, "E:/tmp/master.txt"), "200k": (204800, 616000, "E:/tmp/master616k.txt")}
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")

_spec = importlib.util.spec_from_file_location("route_matrix", SCRIPTS / "q35_route_matrix_2026-11-25.py")
_route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_route)
barrier = _route.barrier


def sample_resources(stop: threading.Event, peaks: dict[str, float], target_exe: pathlib.Path,
                     samples: list[dict[str, object]] | None = None) -> None:
    target = os.path.normcase(str(target_exe.resolve()))
    while not stop.is_set():
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        vram = int(gpu.stdout.strip()) if gpu.returncode == 0 and gpu.stdout.strip().isdigit() else None
        if vram is not None:
            peaks["vramMiB"] = max(peaks["vramMiB"], vram)
        rss = 0
        foreign = False
        for proc in psutil.process_iter(["name", "exe", "memory_info"]):
            name = (proc.info["name"] or "").lower()
            if name not in {"strata-q36.exe", "strata.exe"}:
                continue
            exe = proc.info["exe"]
            if exe and os.path.normcase(str(pathlib.Path(exe).resolve())) == target:
                rss += proc.info["memory_info"].rss
            else:
                foreign = True
                peaks["foreignStrata"] = True
        ram = rss / (1 << 20)
        peaks["ramMiB"] = max(peaks["ramMiB"], ram)
        if samples is not None:
            samples.append({"at": time.time(), "vramMiB": vram, "ramMiB": ram, "foreignStrata": foreign})
        stop.wait(2)


def run_point(label: str, window: str, candidate: bool, tokens: int, fa: int = -2, fa_check: bool = False) -> dict[str, object]:
    ctx, chars, master = WINDOWS[window]
    exe, root = (CAND_EXE, CAND_ROOT) if candidate else (BASE_EXE, BASE_ROOT)
    answer = OUT / f"{label}-answer.json"
    engine_log = OUT / f"{label}-engine.log"
    log = OUT / f"{label}.log"
    for stale in (answer, engine_log, log):
        stale.unlink(missing_ok=True)
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"),
            "--exe", str(exe), "--model", str(MODEL), "--port", "8186", "--ctx", str(ctx),
            "--chars", str(chars), "--master", master, "--super", "8", "--att", "256", "--reserve", "512",
            "--mtp", "0", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(tokens),
            "--fa", str(fa), "--fa-tile", "4", "--server-root", str(root), "--log", str(engine_log),
            "--answer-out", str(answer), "--graph", "--no-thinking"]
    env = dict(os.environ)
    env["STRATA_Q35_VRAM_RECLAIM"] = "1" if candidate else "0"
    if fa_check:
        env["STRATA_Q36_FA_CHECK"] = "1"
    else:
        env.pop("STRATA_Q36_FA_CHECK", None)
    env["STRATA_ENGINE_STALL_S"] = "120"
    barrier()
    peaks = {"vramMiB": 0.0, "ramMiB": 0.0, "foreignStrata": False}
    stop = threading.Event()
    thread = threading.Thread(target=sample_resources, args=(stop, peaks, exe), daemon=True)
    thread.start()
    started = time.time()
    result = subprocess.run(argv, cwd=root, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=3600)
    stop.set()
    thread.join(timeout=5)
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    match = RESULT.search(result.stdout)
    text = engine_log.read_text(encoding="utf-8", errors="replace") if engine_log.exists() else ""
    reclaim = re.search(r"VRAM reclaim:[^\n]*?([\d.]+) MiB returned", text)
    slots = re.search(r"hybrid experts: (\d+) of 256", text)
    runtime_fail = "FA-only preflight passed but runtime FA failed" in text
    answer_data = json.loads(answer.read_text(encoding="utf-8")) if answer.exists() else {}
    return {"label": label, "window": window, "candidate": candidate, "fa": fa, "faCheck": fa_check,
            "tokens": tokens, "rc": result.returncode, "seconds": round(time.time() - started, 2),
            "pp": float(match.group(1)) if match else None, "tg": float(match.group(2)) if match else None,
            "prefillMs": int(match.group(3)) if match else None, "genMs": int(match.group(4)) if match else None,
            "answer": answer_data.get("content"), "reclaimedMiB": float(reclaim.group(1)) if reclaim else 0.0,
            "slots": int(slots.group(1)) if slots else None, "runtimeFaFail": runtime_fail,
            "peaks": peaks, "log": str(log), "engineLog": str(engine_log)}


def save(stage: str, rows: list[dict[str, object]], extra: dict[str, object] | None = None) -> None:
    report = {"stage": stage, "ok": all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None and not row["runtimeFaFail"] for row in rows), "rows": rows}
    if extra:
        report.update(extra)
    (OUT / f"summary-{stage}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def smoke() -> list[dict[str, object]]:
    rows = [run_point("smoke-base", "32k", False, 64), run_point("smoke-candidate", "32k", True, 64)]
    base, cand = rows
    slots_known = isinstance(base["slots"], int) and isinstance(cand["slots"], int)
    slot_gain = cand["slots"] - base["slots"] if slots_known else None
    ok = (base["rc"] == cand["rc"] == 0 and base["answer"] and base["answer"] == cand["answer"]
          and cand["reclaimedMiB"] == 384 and slots_known and slot_gain > 0
          and not base["peaks"]["foreignStrata"] and not cand["peaks"]["foreignStrata"])
    save("smoke", rows, {"ok": ok, "slotGain": slot_gain})
    return rows


def fallback() -> list[dict[str, object]]:
    rows = [run_point("fallback-fa1-base", "32k", False, 64, fa=-1),
            run_point("fallback-fa1-candidate", "32k", True, 64, fa=-1),
            run_point("fallback-check-base", "32k", False, 64, fa_check=True),
            run_point("fallback-check-candidate", "32k", True, 64, fa_check=True)]
    equal = rows[0]["answer"] and rows[0]["answer"] == rows[1]["answer"] and rows[2]["answer"] and rows[2]["answer"] == rows[3]["answer"]
    no_reclaim = all(row["reclaimedMiB"] == 0 for row in rows if row["candidate"])
    clean = not any(row["peaks"]["foreignStrata"] for row in rows)
    save("fallback", rows, {"ok": all(row["rc"] == 0 for row in rows) and equal and no_reclaim and clean,
                            "answersEqual": equal, "noReclaim": no_reclaim, "resourcesClean": clean})
    return rows


def performance() -> list[dict[str, object]]:
    rows = []
    for window in ("160k", "200k"):
        for index, candidate in enumerate((False, True, True, False), 1):
            rows.append(run_point(f"perf-{window}-r{index}-{'cand' if candidate else 'base'}", window, candidate, 256))
    verdict = {"ok": True, "windows": {}}
    for window in ("160k", "200k"):
        mine = [row for row in rows if row["window"] == window]
        base = [row for row in mine if not row["candidate"]]
        cand = [row for row in mine if row["candidate"]]
        answers_equal = all(row["answer"] for row in mine) and len({row["answer"] for row in mine}) == 1
        runs_ok = (bool(base and cand)
                   and all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None
                           and not row["runtimeFaFail"] and not row["peaks"]["foreignStrata"] for row in mine))
        if not runs_ok:
            verdict["windows"][window] = {"answersEqual": answers_equal, "runsOk": False, "ok": False}
            verdict["ok"] = False
            continue
        base_pp = statistics.median(row["pp"] for row in base)
        cand_pp = statistics.median(row["pp"] for row in cand)
        base_tg = statistics.median(row["tg"] for row in base)
        cand_tg = statistics.median(row["tg"] for row in cand)
        slots_known = all(isinstance(row["slots"], int) for row in mine)
        slot_gain = min(row["slots"] for row in cand) > max(row["slots"] for row in base) if slots_known else False
        delta_pp = (cand_pp / base_pp - 1) * 100
        delta_tg = (cand_tg / base_tg - 1) * 100
        ok = answers_equal and slot_gain and delta_pp >= 5 and delta_tg >= -1
        verdict["windows"][window] = {"basePp": base_pp, "candPp": cand_pp, "deltaPpPct": delta_pp,
                                       "baseTg": base_tg, "candTg": cand_tg, "deltaTgPct": delta_tg,
                                       "answersEqual": answers_equal, "runsOk": True, "slotGain": slot_gain, "ok": ok}
        verdict["ok"] &= ok
    save("performance", rows, {"verdict": verdict, "ok": verdict["ok"]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["smoke", "fallback", "performance", "all"], default="all")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ok = True
    if args.stage in {"smoke", "all"}:
        smoke()
        ok &= json.loads((OUT / "summary-smoke.json").read_text(encoding="utf-8"))["ok"]
    if args.stage in {"fallback", "all"}:
        fallback()
        ok &= json.loads((OUT / "summary-fallback.json").read_text(encoding="utf-8"))["ok"]
    if args.stage in {"performance", "all"}:
        performance()
        ok &= json.loads((OUT / "summary-performance.json").read_text(encoding="utf-8"))["verdict"]["ok"]
    print(json.dumps({"ok": ok}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
