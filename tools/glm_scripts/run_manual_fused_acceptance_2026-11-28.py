#!/usr/bin/env python3
"""Read-only AB/BA приёмка manual fused route на одном exe; запуски только вручную."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from unittest import mock

import psutil


OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/manual-fused-acceptance")
RUN_ONE = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/run_one_160k_2026-11-20.py")
PYTHON = Path(sys.executable)
EXE = Path(r"F:/tmp/q35-route-selector-integration-build/strata-q36.exe")
BASELINE_EXE = EXE
CANDIDATE_EXE = EXE
ROOT = Path(r"E:/tmp/cand-q35-route-selector-integration/terminal")
MODEL = Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
WINDOWS = {
    "160k": {"ctx": 163840, "chars": 440000, "master": Path(r"E:/tmp/master.txt")},
    "200k": {"ctx": 204800, "chars": 616000, "master": Path(r"E:/tmp/master616k.txt")},
}
SIDES = {"baseline": "default", "candidate": "fused"}
CANDIDATE_MODES = ("default", "fused", "int8", "grouped")
ORDERS = {"AB": ("baseline", "candidate"), "BA": ("candidate", "baseline")}
INSTRUCTION = "Write a detailed explanation of mixture-of-experts inference."
MAX_TOKENS = 512
MIN_COMPLETION_TOKENS = 256
PP_GATE_MIN_PCT = 4.0
PP_GATE_TARGET_PCT = 5.0
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")


def iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def barrier() -> dict[str, object]:
    deadline = time.time() + 300
    while time.time() < deadline:
        busy = [p.info["name"] for p in psutil.process_iter(["name"])
                if (p.info["name"] or "").lower() in {"strata.exe", "strata-q36.exe"}]
        sample = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        used = int(sample.stdout.strip()) if sample.returncode == 0 and sample.stdout.strip().isdigit() else 99999
        free = psutil.virtual_memory().available / (1 << 30)
        if not busy and used < 50 and free >= 20:
            return {"vramUsedMiB": used, "ramAvailableGiB": round(free, 2)}
        time.sleep(3)
    raise RuntimeError("RAM/VRAM barrier not met")


class Sampler:
    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self.samples: list[dict[str, object]] = []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                gpu = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=10,
                )
                used = util = None
                if gpu.returncode == 0 and "," in gpu.stdout:
                    used_s, util_s = [x.strip() for x in gpu.stdout.splitlines()[0].split(",", 1)]
                    used, util = int(used_s), int(util_s)
                self.samples.append({
                    "at": iso(), "vramUsedMiB": used, "gpuUtil": util,
                    "ramAvailableGiB": round(psutil.virtual_memory().available / (1 << 30), 2),
                })
            except Exception:
                pass
            self.stop_event.wait(2)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> list[dict[str, object]]:
        self.stop_event.set()
        self.thread.join(timeout=10)
        return self.samples


def set_candidate_mode(mode: str) -> None:
    if mode not in CANDIDATE_MODES:
        raise ValueError("неизвестный candidate mode: " + mode)
    SIDES["candidate"] = mode


def configure_runtime(exe: Path, root: Path, max_tokens: int,
                      baseline_exe: Path | None = None,
                      candidate_exe: Path | None = None) -> None:
    global EXE, ROOT, MAX_TOKENS, BASELINE_EXE, CANDIDATE_EXE
    if max_tokens < 1:
        raise ValueError("--max-tokens должен быть >= 1")
    base_exe = exe.resolve()
    BASELINE_EXE = (baseline_exe or base_exe).resolve()
    CANDIDATE_EXE = (candidate_exe or base_exe).resolve()
    EXE = CANDIDATE_EXE
    ROOT = root.resolve()
    MAX_TOKENS = max_tokens


def side_exe(side: str) -> Path:
    if side == "baseline":
        return BASELINE_EXE
    if side == "candidate":
        return CANDIDATE_EXE
    raise ValueError("неизвестная сторона")


def side_env(side: str) -> dict[str, str]:
    if side not in SIDES:
        raise ValueError("неизвестная сторона: " + side)
    env = dict(os.environ)
    env["STRATA_Q36_ROUTE_SELECTOR"] = SIDES[side]
    env["STRATA_Q36_ROUTE_TRACE"] = "0"
    return env


def run_point(out_dir: Path, window: str, order: str, index: int, side: str) -> dict[str, Any]:
    if window not in WINDOWS or order not in ORDERS or side not in SIDES:
        raise ValueError("некорректная точка матрицы")
    spec = WINDOWS[window]
    prefix = out_dir / f"{window}-{order}-{index}-{side}"
    engine_log = prefix.with_suffix(".engine.log")
    answer = prefix.with_suffix(".answer.json")
    provenance = prefix.with_suffix(".provenance.json")
    console = prefix.with_suffix(".console.log")
    resources = prefix.with_suffix(".resources.json")
    run_id = f"manual-fused-{window}-{order}-{index}-{side}"
    started_at = iso()
    exe = side_exe(side)
    argv = [
        str(PYTHON), "-X", "utf8", str(RUN_ONE),
        "--exe", str(exe), "--model", str(MODEL), "--port", "8186",
        "--ctx", str(spec["ctx"]), "--chars", str(spec["chars"]), "--master", str(spec["master"]),
        "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "0",
        "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(MAX_TOKENS),
        "--fa", "-2", "--fa-tile", "4", "--server-root", str(ROOT),
        "--log", str(engine_log), "--answer-out", str(answer), "--provenance-out", str(provenance),
        "--run-id", run_id, "--started-at", started_at, "--order", order,
        "--instruction", INSTRUCTION, "--graph", "--no-thinking",
    ]
    env = side_env(side)
    before = barrier()
    sampler = Sampler()
    sampler.start()
    result = None
    error = ""
    output = ""
    try:
        result = subprocess.run(
            argv, cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace",
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3900,
        )
        output = result.stdout + result.stderr
    except (subprocess.TimeoutExpired, OSError) as exc:
        error = type(exc).__name__ + ": " + str(exc)
    finally:
        samples = sampler.stop()
    ended_at = iso()
    console.write_text(output, encoding="utf-8", errors="replace")
    vram = [s["vramUsedMiB"] for s in samples if isinstance(s.get("vramUsedMiB"), int)]
    ram = [s["ramAvailableGiB"] for s in samples if isinstance(s.get("ramAvailableGiB"), (int, float))]
    resources.write_text(json.dumps({
        "before": before, "samples": samples,
        "peakVramMiB": max(vram) if vram else None,
        "minRamAvailableGiB": min(ram) if ram else None,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    match = RESULT.findall(output)
    answer_data: dict[str, Any] = {}
    if answer.exists():
        try:
            loaded = json.loads(answer.read_text(encoding="utf-8"))
            answer_data = loaded if isinstance(loaded, dict) else {}
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            error = error or type(exc).__name__ + ": " + str(exc)
    usage = answer_data.get("usage") if isinstance(answer_data.get("usage"), dict) else {}
    completion = usage.get("completion_tokens")
    row = {
        "runId": run_id, "side": side, "window": window, "order": order, "index": index,
        "startedAt": started_at, "endedAt": ended_at,
        "rc": result.returncode if result is not None else None,
        "exe": str(exe), "exeSha256": sha256(exe),
        "console": str(console), "engineLog": str(engine_log), "answer": str(answer),
        "provenance": str(provenance), "resources": str(resources),
        "routeSelector": env["STRATA_Q36_ROUTE_SELECTOR"], "routeTrace": env["STRATA_Q36_ROUTE_TRACE"],
        "pp": float(match[-1][0]) if match else None,
        "tg": float(match[-1][1]) if match else None,
        "prefillMs": int(match[-1][2]) if match else None,
        "genMs": int(match[-1][3]) if match else None,
        "chars": int(match[-1][4]) if match else None,
        "answerSha256": sha256(answer) if answer.exists() else None,
        "provenanceSha256": sha256(provenance) if provenance.exists() else None,
        "contentSha256": hashlib.sha256(str(answer_data.get("content", "")).encode("utf-8")).hexdigest(),
        "completionTokens": completion if type(completion) is int else None,
        "finishReason": answer_data.get("finishReason"),
        "peakVramMiB": max(vram) if vram else None,
        "minRamAvailableGiB": min(ram) if ram else None,
        "error": error or None,
    }
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return row


def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median требует непустой список")
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def pair_parity(pair: list[dict[str, Any]]) -> bool:
    if len(pair) != 2:
        return False
    hashes = [row.get("contentSha256") for row in pair]
    return all(isinstance(value, str) and value for value in hashes) and hashes[0] == hashes[1]


def row_valid(row: dict[str, Any]) -> bool:
    return (
        row.get("rc") == 0
        and isinstance(row.get("pp"), (int, float))
        and isinstance(row.get("tg"), (int, float))
        and type(row.get("completionTokens")) is int
        and row["completionTokens"] >= min(MIN_COMPLETION_TOKENS, MAX_TOKENS)
        and isinstance(row.get("contentSha256"), str)
        and bool(row["contentSha256"])
    )


def delta_pct(candidate: float | None, baseline: float | None) -> float | None:
    if candidate is None or baseline is None or baseline == 0:
        return None
    return (candidate / baseline - 1) * 100


def optional_median(rows: list[dict[str, Any]], field: str) -> float | None:
    values = [row[field] for row in rows if isinstance(row.get(field), (int, float))]
    return median(values) if values else None


def parse_selection(value: str, allowed: dict[str, Any], label: str) -> tuple[str, ...]:
    items = tuple(item.strip() for item in value.split(","))
    if not items or any(not item for item in items) or len(set(items)) != len(items) or any(item not in allowed for item in items):
        raise ValueError("некорректный --%s: %s" % (label, value))
    return items


def optional_sha256(path: Path) -> str | None:
    return sha256(path) if path.is_file() else None


def build_summary(rows: list[dict[str, Any]], failure: str | None,
                  windows: tuple[str, ...], orders: tuple[str, ...],
                  parity_failures: list[dict[str, Any]]) -> dict[str, Any]:
    per_window: dict[str, Any] = {}
    expected_per_window = len(orders) * 2
    for window in windows:
        selected = [row for row in rows if row.get("window") == window]
        baseline = [row for row in selected if row.get("side") == "baseline"]
        candidate = [row for row in selected if row.get("side") == "candidate"]
        baseline_pp = optional_median(baseline, "pp")
        candidate_pp = optional_median(candidate, "pp")
        baseline_tg = optional_median(baseline, "tg")
        candidate_tg = optional_median(candidate, "tg")
        delta_pp = delta_pct(candidate_pp, baseline_pp)
        hashes = [row.get("contentSha256") for row in selected]
        parity = len(selected) == expected_per_window and all(isinstance(value, str) and value for value in hashes) and len(set(hashes)) == 1
        per_window[window] = {
            "baselinePp": baseline_pp, "candidatePp": candidate_pp,
            "deltaPpPct": delta_pp,
            "ppGate": delta_pp is not None and delta_pp >= PP_GATE_MIN_PCT,
            "ppTarget": delta_pp is not None and delta_pp >= PP_GATE_TARGET_PCT,
            "baselineTg": baseline_tg, "candidateTg": candidate_tg,
            "deltaTgPct": delta_pct(candidate_tg, baseline_tg),
            "answerParity": parity,
            "baselineRuns": len(baseline), "candidateRuns": len(candidate),
            "abRuns": sum(row.get("order") == "AB" for row in selected),
            "baRuns": sum(row.get("order") == "BA" for row in selected),
        }
    counts = {
        "totalRuns": len(rows), "expectedRuns": len(windows) * len(orders) * 2,
        "baselineRuns": sum(row.get("side") == "baseline" for row in rows),
        "candidateRuns": sum(row.get("side") == "candidate" for row in rows),
        "perWindow": {window: {"baseline": values["baselineRuns"], "candidate": values["candidateRuns"]}
                      for window, values in per_window.items()},
    }
    answer_parity = all(values["answerParity"] for values in per_window.values())
    pp_gate = all(values["ppGate"] for values in per_window.values())
    pp_target = all(values["ppTarget"] for values in per_window.values())
    speed_gate_applicable = MAX_TOKENS >= MIN_COMPLETION_TOKENS
    return {
        "ok": failure is None and not parity_failures and counts["totalRuns"] == counts["expectedRuns"] and answer_parity and (not speed_gate_applicable or pp_gate),
        "failure": failure,
        "exe": str(CANDIDATE_EXE), "baselineExe": str(BASELINE_EXE),
        "baselineExeSha256": optional_sha256(BASELINE_EXE), "candidateExeSha256": optional_sha256(CANDIDATE_EXE),
        "root": str(ROOT), "model": str(MODEL),
        "routeEnv": {"baseline": SIDES["baseline"], "candidate": SIDES["candidate"], "trace": "0"},
        "speedGate": {
            "applicable": speed_gate_applicable,
            "metric": "medianPpDeltaPct",
            "minimumPct": PP_GATE_MIN_PCT,
            "targetPct": PP_GATE_TARGET_PCT,
            "pass": not speed_gate_applicable or pp_gate,
            "target": not speed_gate_applicable or pp_target,
        },
        "flags": {
            "maxTokens": MAX_TOKENS, "instruction": INSTRUCTION, "graph": True, "noThinking": True,
            "super": 8, "att": 256, "reserve": 512, "mtp": 0, "prefill": 2048,
            "kvType": "q4_0", "fa": -2, "faTile": 4,
        },
        "selectedWindows": list(windows), "selectedOrders": list(orders),
        "windows": {name: {**WINDOWS[name], "master": str(WINDOWS[name]["master"])} for name in windows},
        "counts": counts, "answerParity": answer_parity, "parityFailures": parity_failures,
        "perWindow": per_window, "rows": rows, "finishedAt": iso(),
    }


def append_ledger(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def run_matrix(out_dir: Path, windows: tuple[str, ...], orders: tuple[str, ...],
               continue_on_parity: bool, runner=run_point) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    ledger = out_dir / "ledger.jsonl"
    rows: list[dict[str, Any]] = []
    parity_failures: list[dict[str, Any]] = []
    failure = None
    for window in windows:
        for order in orders:
            pair: list[dict[str, Any]] = []
            for index, side in enumerate(ORDERS[order], 1):
                row = runner(out_dir, window, order, index, side)
                rows.append(row)
                pair.append(row)
                append_ledger(ledger, row)
                if not row_valid(row):
                    failure = f"invalid run: {row['runId']}"
                    break
            if failure:
                break
            if not pair_parity(pair):
                parity_failures.append({
                    "window": window, "order": order,
                    "runIds": [row["runId"] for row in pair],
                    "contentSha256": [row["contentSha256"] for row in pair],
                })
                if not continue_on_parity:
                    failure = f"content parity failed: {window}-{order}"
                    break
        if failure:
            break
    return rows, parity_failures, failure


def selftest() -> int:
    assert median([3.0, 1.0, 2.0]) == 2.0
    assert median([4.0, 1.0, 3.0, 2.0]) == 2.5
    assert pair_parity([{"contentSha256": "same"}, {"contentSha256": "same"}])
    assert not pair_parity([{"contentSha256": "one"}, {"contentSha256": "two"}])
    assert not pair_parity([{"contentSha256": "one"}])
    assert parse_selection("160k,200k", WINDOWS, "windows") == ("160k", "200k")
    assert parse_selection("BA", ORDERS, "orders") == ("BA",)
    for bad in ("", "160k,", "160k,160k", "32k"):
        try:
            parse_selection(bad, WINDOWS, "windows")
        except ValueError:
            pass
        else:
            raise AssertionError("invalid window selection accepted: " + bad)
    valid = {"rc": 0, "pp": 1.0, "tg": 1.0, "completionTokens": 256, "contentSha256": "hash"}
    assert row_valid(valid)
    assert not row_valid({**valid, "completionTokens": 255})
    assert not row_valid({**valid, "pp": None})
    for mode in CANDIDATE_MODES:
        set_candidate_mode(mode)
        with mock.patch.dict(os.environ, {"STRATA_Q36_ROUTE_SELECTOR": "int8", "STRATA_Q36_ROUTE_TRACE": "1"}):
            baseline = side_env("baseline")
            candidate = side_env("candidate")
            assert baseline["STRATA_Q36_ROUTE_SELECTOR"] == "default"
            assert candidate["STRATA_Q36_ROUTE_SELECTOR"] == mode
            assert baseline["STRATA_Q36_ROUTE_TRACE"] == candidate["STRATA_Q36_ROUTE_TRACE"] == "0"
            assert os.environ["STRATA_Q36_ROUTE_SELECTOR"] == "int8"
            assert os.environ["STRATA_Q36_ROUTE_TRACE"] == "1"
    set_candidate_mode("fused")
    try:
        set_candidate_mode("bad")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid candidate mode accepted")

    original_runtime = (EXE, ROOT, MAX_TOKENS, BASELINE_EXE, CANDIDATE_EXE)
    try:
        trace_exe = Path("trace-build/strata-q36.exe")
        trace_baseline_exe = Path("trace-baseline/strata-q36.exe")
        trace_root = Path("trace-candidate/terminal")
        configure_runtime(trace_exe, trace_root, 1, trace_baseline_exe, trace_exe)
        assert side_exe("baseline") == trace_baseline_exe.resolve()
        assert side_exe("candidate") == trace_exe.resolve()
        assert row_valid({**valid, "completionTokens": 1})
        assert not row_valid({**valid, "completionTokens": 0})
        trace_summary = build_summary([], None, ("160k",), ("AB",), [])
        assert trace_summary["exe"] == str(trace_exe.resolve())
        assert trace_summary["baselineExe"] == str(trace_baseline_exe.resolve())
        assert trace_summary["root"] == str(trace_root.resolve())
        assert trace_summary["flags"]["maxTokens"] == 1
        assert trace_summary["speedGate"]["applicable"] is False
        assert trace_summary["speedGate"]["pass"] is True
        try:
            configure_runtime(trace_exe, trace_root, 0)
        except ValueError:
            pass
        else:
            raise AssertionError("zero max-tokens accepted")
    finally:
        configure_runtime(*original_runtime)

    def fake_row(run_id: str, content: str, window: str, order: str, side: str) -> dict[str, Any]:
        return {"runId": run_id, "window": window, "order": order, "side": side,
                "rc": 0, "pp": 100.0 if side == "baseline" else 104.0, "tg": 1.0,
                "completionTokens": 256, "contentSha256": content}

    def same_runner(_out: Path, window: str, order: str, index: int, side: str) -> dict[str, Any]:
        return fake_row(f"{window}-{order}-{index}-{side}", "same", window, order, side)

    def mismatch_runner(_out: Path, window: str, order: str, index: int, side: str) -> dict[str, Any]:
        content = f"{order}-{index}" if order == "AB" else "same"
        return fake_row(f"{window}-{order}-{index}-{side}", content, window, order, side)

    with tempfile.TemporaryDirectory(prefix="manual-fused-selftest-") as temporary:
        root = Path(temporary)
        one = root / "one"
        one.mkdir()
        (one / "ledger.jsonl").write_text("", encoding="utf-8")
        rows, parity_failures, failure = run_matrix(one, ("160k",), ("AB",), False, same_runner)
        summary = build_summary(rows, failure, ("160k",), ("AB",), parity_failures)
        assert summary["counts"]["expectedRuns"] == 2 and summary["counts"]["totalRuns"] == 2
        assert summary["ok"] is True
        assert summary["speedGate"]["pass"] is True
        assert summary["speedGate"]["target"] is False

        below_gate = [fake_row("below-1", "same", "160k", "AB", "baseline"),
                      fake_row("below-2", "same", "160k", "AB", "candidate")]
        below_gate[1]["pp"] = 103.99
        below_summary = build_summary(below_gate, None, ("160k",), ("AB",), [])
        assert below_summary["perWindow"]["160k"]["ppGate"] is False
        assert below_summary["ok"] is False

        at_target = [fake_row("target-1", "same", "160k", "AB", "baseline"),
                     fake_row("target-2", "same", "160k", "AB", "candidate")]
        at_target[1]["pp"] = 105.0
        target_summary = build_summary(at_target, None, ("160k",), ("AB",), [])
        assert target_summary["perWindow"]["160k"]["ppTarget"] is True
        assert target_summary["ok"] is True

        continuing = root / "continuing"
        continuing.mkdir()
        (continuing / "ledger.jsonl").write_text("", encoding="utf-8")
        rows, parity_failures, failure = run_matrix(
            continuing, ("160k",), ("AB", "BA"), True, mismatch_runner,
        )
        summary = build_summary(rows, failure, ("160k",), ("AB", "BA"), parity_failures)
        assert len(rows) == 4 and len(parity_failures) == 1 and failure is None
        assert summary["counts"]["expectedRuns"] == 4 and summary["ok"] is False

        stopping = root / "stopping"
        stopping.mkdir()
        (stopping / "ledger.jsonl").write_text("", encoding="utf-8")
        rows, parity_failures, failure = run_matrix(
            stopping, ("160k",), ("AB", "BA"), False, mismatch_runner,
        )
        assert len(rows) == 2 and len(parity_failures) == 1 and failure is not None
    print("SELFTEST PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manual fused acceptance AB/BA на одном exe")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--exe", type=Path, default=EXE)
    parser.add_argument("--baseline-exe", type=Path, default=None)
    parser.add_argument("--candidate-exe", type=Path, default=None)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    parser.add_argument("--windows", default=",".join(WINDOWS))
    parser.add_argument("--orders", default=",".join(ORDERS))
    parser.add_argument("--candidate-mode", choices=CANDIDATE_MODES, default="fused")
    parser.add_argument("--continue-on-parity", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    windows = parse_selection(args.windows, WINDOWS, "windows")
    orders = parse_selection(args.orders, ORDERS, "orders")
    set_candidate_mode(args.candidate_mode)
    configure_runtime(args.exe, args.root, args.max_tokens, args.baseline_exe, args.candidate_exe)
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = out_dir / "ledger.jsonl"
    if ledger.exists() and ledger.stat().st_size:
        raise RuntimeError("ledger непустой; выберите новый --out, чтобы не смешивать runs")
    ledger.write_text("", encoding="utf-8")
    rows, parity_failures, failure = run_matrix(
        out_dir, windows, orders, args.continue_on_parity,
    )
    summary = build_summary(rows, failure, windows, orders, parity_failures)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps({"ok": summary["ok"], "counts": summary["counts"],
                      "speedGate": summary["speedGate"],
                      "parityFailures": len(summary["parityFailures"]),
                      "perWindow": summary["perWindow"]}, ensure_ascii=False), flush=True)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError, ValueError) as exc:
        print(json.dumps({"result": "blocked", "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(2)
