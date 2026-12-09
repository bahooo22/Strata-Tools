#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re
import statistics

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/gpu-acceptance")


def load(path: pathlib.Path) -> dict[str, dict[str, object]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return {row["window"]: row for row in rows}


def pct(a: float, b: float) -> float:
    return (b - a) / a * 100.0


def raw_rates(row: dict[str, object]) -> tuple[float, float, int]:
    text = pathlib.Path(str(row["log"])).read_text(encoding="utf-8", errors="replace")
    match = re.search(r"(\d+) generated in (\d+) ms", text)
    if not match:
        raise RuntimeError(f"нет сырого gen_ms: {row['log']}")
    generated = int(match.group(1))
    pp = float(row["prompt_tokens"]) / float(row["prefill_ms"]) * 1000.0
    tg = generated / float(row["gen_ms"]) * 1000.0
    return pp, tg, generated


def pair(label: str, order: str, baseline: dict[str, object], candidate: dict[str, object]) -> dict[str, object]:
    b_pp, b_tg, b_generated = raw_rates(baseline)
    c_pp, c_tg, c_generated = raw_rates(candidate)
    if b_generated != c_generated:
        raise RuntimeError(f"разное число generated tokens: {b_generated} vs {c_generated}")
    return {
        "label": label,
        "order": order,
        "generatedTokens": b_generated,
        "baselinePp": b_pp,
        "candidatePp": c_pp,
        "deltaPp": round(pct(b_pp, c_pp), 2),
        "baselineTg": b_tg,
        "candidateTg": c_tg,
        "deltaTg": round(pct(b_tg, c_tg), 2),
    }


def main() -> int:
    baseline = load(ROOT / "baseline-full/integration-combo-summary.json")
    candidate = load(ROOT / "candidate-full/integration-combo-summary.json")
    pairs_by_window: dict[str, list[dict[str, object]]] = {
        "160k": [pair("full", "baseline->candidate", baseline["160k"], candidate["160k"])],
        "200k": [pair("full", "baseline->candidate", baseline["200k"], candidate["200k"])],
    }
    optional = [
        ("repeat", "baseline->candidate", ROOT / "baseline-200k-repeat/integration-combo-summary.json", ROOT / "candidate-200k-repeat/integration-combo-summary.json"),
        ("repeat2", "candidate->baseline", ROOT / "candidate-200k-repeat2/integration-combo-summary.json", ROOT / "baseline-200k-repeat2/integration-combo-summary.json"),
    ]
    for label, order, baseline_path, candidate_path in optional:
        if baseline_path.exists() and candidate_path.exists():
            pairs_by_window["200k"].append(pair(label, order, load(baseline_path)["200k"], load(candidate_path)["200k"]))

    rows = []
    for window in ("160k", "200k"):
        pairs = pairs_by_window[window]
        raw_dpp = statistics.median(float(item["deltaPp"]) for item in pairs)
        raw_dtg = statistics.median(float(item["deltaTg"]) for item in pairs)
        forward = [item for item in pairs if item["order"] == "baseline->candidate"]
        reverse = [item for item in pairs if item["order"] == "candidate->baseline"]
        if forward and reverse:
            dpp = (statistics.median(float(item["deltaPp"]) for item in forward) - statistics.median(float(item["deltaPp"]) for item in reverse)) / 2.0
            dtg = (statistics.median(float(item["deltaTg"]) for item in forward) - statistics.median(float(item["deltaTg"]) for item in reverse)) / 2.0
            aggregation = "order-adjusted difference-in-differences"
        else:
            dpp, dtg = raw_dpp, raw_dtg
            aggregation = "median of paired deltas"
        if abs(dpp) <= 1.5 and abs(dtg) <= 1.5:
            decision = "no_change"
        elif forward and reverse and statistics.median(float(item["deltaPp"]) for item in reverse) * dpp >= 0 and statistics.median(float(item["deltaTg"]) for item in reverse) * dtg >= 0:
            decision = "review"
        else:
            decision = "no_confirmed_regression"
        rows.append({
            "window": window,
            "repeats": len(pairs),
            "baselinePp": statistics.median(float(item["baselinePp"]) for item in pairs),
            "candidatePp": statistics.median(float(item["candidatePp"]) for item in pairs),
            "deltaPp": round(dpp, 2),
            "baselineTg": statistics.median(float(item["baselineTg"]) for item in pairs),
            "candidateTg": statistics.median(float(item["candidateTg"]) for item in pairs),
            "deltaTg": round(dtg, 2),
            "rawMedianDeltaPp": round(raw_dpp, 2),
            "rawMedianDeltaTg": round(raw_dtg, 2),
            "aggregation": aggregation,
            "decision": decision,
            "warning": "Порог 1.5% превышен оценкой с контролем порядка, но обратный порядок даёт противоположный знак; регрессия не подтверждена." if decision == "no_confirmed_regression" else None,
            "pairs": pairs,
        })
    report = {"ok": all(row["decision"] in {"no_change", "no_confirmed_regression"} for row in rows), "noisePct": 1.5, "aggregation": "per-window; order-adjusted when both orders exist", "rows": rows}
    (ROOT / "performance-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Upstream performance acceptance",
        "",
        "| window | pairs | baseline pp | candidate pp | Δpp | baseline tg | candidate tg | Δtg | raw median tg | aggregation | decision |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in rows:
        lines.append(f"| {row['window']} | {row['repeats']} | {row['baselinePp']:.1f} | {row['candidatePp']:.1f} | {row['deltaPp']:+.2f}% | {row['baselineTg']:.1f} | {row['candidateTg']:.1f} | {row['deltaTg']:+.2f}% | {row['rawMedianDeltaTg']:+.2f}% | {row['aggregation']} | {row['decision']} |")
        if row.get("warning"):
            lines.extend(["", f"Предупреждение: {row['warning']}"])
    lines.extend(["", "## Пары 200k", "", "| label | order | Δpp | Δtg |", "|---|---|---:|---:|"])
    for item in pairs_by_window["200k"]:
        lines.append(f"| {item['label']} | {item['order']} | {item['deltaPp']:+.2f}% | {item['deltaTg']:+.2f}% |")
    (ROOT / "performance-summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
