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
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/mtp-long")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
EXE = pathlib.Path(r"F:/tmp/q35-route-selector-build/strata-q36.exe")
ROOT = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate/terminal")
WINDOWS = {"32k": (32768, 30000, "E:/tmp/master.txt"), "160k": (163840, 440000, "E:/tmp/master.txt"), "200k": (204800, 616000, "E:/tmp/master616k.txt")}
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")

_spec = importlib.util.spec_from_file_location("route_matrix", SCRIPTS / "q35_route_matrix_2026-11-25.py")
_route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_route)
barrier = _route.barrier


def run_point(label: str, window: str, mtp: int, draft_vocab: int, tokens: int) -> dict[str, object]:
    ctx, chars, master = WINDOWS[window]
    answer = OUT / f"{label}-answer.json"
    engine_log = OUT / f"{label}-engine.log"
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"),
            "--exe", str(EXE), "--model", str(MODEL), "--port", "8186", "--ctx", str(ctx),
            "--chars", str(chars), "--master", master, "--super", "8", "--att", "256", "--reserve", "512",
            "--mtp", str(mtp), "--draft-vocab", str(draft_vocab), "--prefill", "2048", "--kv-type", "q4_0",
            "--max-tokens", str(tokens), "--fa", "-2", "--fa-tile", "4", "--server-root", str(ROOT),
            "--log", str(engine_log), "--answer-out", str(answer), "--graph", "--no-thinking"]
    env = dict(os.environ)
    env["STRATA_ENGINE_STALL_S"] = "120"
    env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
    barrier()
    started = time.time()
    result = subprocess.run(argv, cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=3600)
    log = OUT / f"{label}.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    match = RESULT.search(result.stdout)
    answer_data = json.loads(answer.read_text(encoding="utf-8")) if answer.exists() else {}
    return {"label": label, "window": window, "mtp": mtp, "draftVocab": draft_vocab, "tokens": tokens,
            "rc": result.returncode, "seconds": round(time.time() - started, 2),
            "pp": float(match.group(1)) if match else None, "tg": float(match.group(2)) if match else None,
            "prefillMs": int(match.group(3)) if match else None, "genMs": int(match.group(4)) if match else None,
            "answer": answer_data.get("content"), "finishReason": answer_data.get("finishReason"),
            "log": str(log), "engineLog": str(engine_log)}


def save(stage: str, rows: list[dict[str, object]], extra: dict[str, object] | None = None) -> None:
    report = {"stage": stage, "ok": all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None for row in rows), "rows": rows}
    if extra:
        report.update(extra)
    (OUT / f"summary-{stage}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def s0() -> list[dict[str, object]]:
    rows = [run_point(f"S0-32k-mtp{mtp}", "32k", mtp, 8192, 64) for mtp in (0, 1, 2, 3)]
    save("S0", rows)
    return rows


def s1() -> list[dict[str, object]]:
    rows = [run_point(f"S1-{window}-mtp{mtp}", window, mtp, 8192, 256) for window in ("160k", "200k") for mtp in (0, 1, 2, 3)]
    save("S1", rows)
    return rows


def winners(rows: list[dict[str, object]]) -> dict[str, dict[str, int]]:
    result = {}
    for window in ("160k", "200k"):
        mine = [row for row in rows if row["window"] == window and row["mtp"] > 0
                and row["rc"] == 0 and row["tg"] is not None]
        if not mine:
            raise RuntimeError(f"нет успешных MTP-точек для {window}")
        row = max(mine, key=lambda item: item["tg"])
        result[window] = {"mtp": row["mtp"], "draftVocab": row["draftVocab"]}
    return result


def s2(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    best = winners(rows)
    out = [run_point(f"S2-{window}-mtp{best[window]['mtp']}-vocab{vocab}", window, best[window]["mtp"], vocab, 256)
           for window in ("200k", "160k") for vocab in (0, 8192, 32768)]
    save("S2", out, {"winners": best})
    return out


def s3(rows: list[dict[str, object]], extended: bool) -> list[dict[str, object]]:
    best = winners(rows)
    tokens = 512 if extended else 256
    order = (("mtp0", "best"), ("best", "mtp0"), ("mtp0", "best"))
    out = []
    for window in ("160k", "200k"):
        for index, pair in enumerate(order, 1):
            for label in pair:
                mtp = 0 if label == "mtp0" else best[window]["mtp"]
                vocab = 8192 if label == "mtp0" else best[window]["draftVocab"]
                out.append(run_point(f"S3-{window}-r{index}-{label}", window, mtp, vocab, tokens))
    save("S3", out, {"winners": best, "tokens": tokens})
    return out


def verdict(rows: list[dict[str, object]]) -> dict[str, object]:
    result = {"ok": True, "windows": {}}
    for window in ("160k", "200k"):
        mine = [row for row in rows if row["window"] == window]
        base = [row for row in mine if row["mtp"] == 0]
        test = [row for row in mine if row["mtp"] > 0]
        answers_equal = all(row["answer"] for row in mine) and len({row["answer"] for row in mine}) == 1
        runs_ok = (len(base) == 3 and len(test) == 3
                   and all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None for row in mine))
        if not runs_ok:
            result["windows"][window] = {"answersEqual": answers_equal, "runsOk": False, "ok": False}
            result["ok"] = False
            continue
        base_pp = statistics.median(row["pp"] for row in base)
        test_pp = statistics.median(row["pp"] for row in test)
        base_tg = statistics.median(row["tg"] for row in base)
        test_tg = statistics.median(row["tg"] for row in test)
        delta_pp = (test_pp / base_pp - 1) * 100
        delta_tg = (test_tg / base_tg - 1) * 100
        ok = delta_tg >= 5 and delta_pp >= -1 and answers_equal
        result["windows"][window] = {"basePp": base_pp, "testPp": test_pp, "deltaPpPct": delta_pp,
                                      "baseTg": base_tg, "testTg": test_tg, "deltaTgPct": delta_tg,
                                      "answersEqual": answers_equal, "runsOk": True, "ok": ok}
        result["ok"] &= ok
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["S0", "S1", "S2", "S3", "all"], default="all")
    ap.add_argument("--extended", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    if args.stage in {"S0", "all"}:
        rows += s0()
    if args.stage in {"S1", "all"}:
        rows += s1()
    if args.stage in {"S2", "all"}:
        source = rows or json.loads((OUT / "summary-S1.json").read_text(encoding="utf-8"))["rows"]
        rows += s2(source)
    if args.stage in {"S3", "all"}:
        source = rows or json.loads((OUT / "summary-S2.json").read_text(encoding="utf-8"))["rows"]
        final = s3(source, args.extended)
        result = verdict(final)
        (OUT / "verdict-S3.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1
    print(json.dumps({"ok": all(row["rc"] == 0 for row in rows), "rows": len(rows)}, ensure_ascii=False))
    return 0 if all(row["rc"] == 0 for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
