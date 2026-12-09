#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
GPU = ROOT / "gpu-acceptance"
BASELINE_QUALITY = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-24_session/upstream-merge-prep/quality-32k/upstream-merge-raw.jsonl")
BASELINE_KV_QUALITY = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/kvq-q4fix/raw.json")


def load(path: pathlib.Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_jsonl(path: pathlib.Path) -> dict[str, object]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise RuntimeError(f"пустой JSONL: {path}")
    return rows[-1]


def quality_failures(record: dict[str, object]) -> list[str]:
    return sorted(str(item["task"]) for item in record.get("tasks", []) if not item.get("ok"))


def main() -> int:
    performance = load(GPU / "performance-summary.json")
    static = load(ROOT / "static-acceptance/summary.json")
    smoke = load(GPU / "summary-smoke.json")
    build = load(ROOT / "build-acceptance.json")
    identity = load(ROOT / "performance-build-identity.json")
    quality = load(GPU / "summary-quality.json")
    quality_general_run = load(GPU / "summary-quality-general.json")
    quality_general = latest_jsonl(GPU / "quality-general-32k/upstream-2af30cca-raw.jsonl")
    quality_baseline = latest_jsonl(BASELINE_QUALITY)
    resources_run = load(GPU / "summary-resources.json")
    resources = load(GPU / "resources-32k/summary.json")
    mtp_run = load(GPU / "summary-mtp-route.json")
    accepted = []
    answers = []
    for name in ("baseline", "candidate"):
        engine_text = (GPU / f"{name}-mtp2-route-engine.log").read_text(encoding="utf-8", errors="replace")
        console_text = (GPU / f"{name}-mtp2-route.log").read_text(encoding="utf-8", errors="replace")
        draft_match = re.search(r"drafts accepted (\d+) of (\d+)", engine_text)
        answer_match = re.search(r"answer ok: (.*)", console_text)
        accepted.append(f"{name} {draft_match.group(1)}/{draft_match.group(2)}" if draft_match else f"{name} missing")
        answers.append(answer_match.group(1).strip() if answer_match else "")
    token_diff = 0 if len(answers) == 2 and answers[0] and answers[0] == answers[1] else 1

    kv_quality = load(GPU / "kv-quality/raw.json")
    baseline_kv_quality = load(BASELINE_KV_QUALITY)
    kv_row = kv_quality.get("q4_0_fdec0", {})
    baseline_kv_row = baseline_kv_quality.get("q4_0_fdec0", {})
    quality_score = quality_general.get("score", {})
    baseline_score = quality_baseline.get("score", {})
    failures = quality_failures(quality_general)
    baseline_failures = quality_failures(quality_baseline)
    needle = next((item for item in quality_general.get("tasks", []) if item.get("task") == "needle24k"), {})
    checks = {
        "performance": bool(performance.get("ok")),
        "static": bool(static.get("ok")),
        "smoke": bool(smoke.get("ok")),
        "build": build.get("configureRc") == 0 and build.get("buildRc") == 0 and build.get("hygieneRc") == 0,
        "buildIdentity": bool(identity.get("ok")),
        "kvQuality": bool(quality.get("ok")),
        "kvQualityNoRegression": kv_row.get("steps") == baseline_kv_row.get("steps") and kv_row.get("top1") == baseline_kv_row.get("top1") and float(kv_row.get("kl_mean", 999)) <= float(baseline_kv_row.get("kl_mean", 0)) * 1.1 and int(str(kv_row.get("top5", "0/1")).split("/")[0]) >= int(str(baseline_kv_row.get("top5", "0/1")).split("/")[0]),
        "qualityGeneralRun": bool(quality_general_run.get("ok")),
        "qualityGeneralNoRegression": float(quality_score.get("rate", 0)) >= float(baseline_score.get("rate", 0)),
        "needle": bool(needle.get("ok")),
        "resourcesRun": bool(resources_run.get("ok")),
        "resourcesCases": resources.get("fa", {}).get("rc") == 0 and resources.get("default", {}).get("rc") == 0,
        "mtpRun": bool(mtp_run.get("ok")),
        "mtpDraftsParsed": len(accepted) == 2 and all("missing" not in item for item in accepted),
        "mtpRouteActive": all(not item.endswith(" 0/0") for item in accepted),
        "mtpAnswersEqual": token_diff == 0,
    }
    report = {
        "ok": all(checks.values()),
        "checks": checks,
        "performance": performance,
        "static": {"ok": static.get("ok"), "checks": len(static.get("checks", []))},
        "smoke": smoke,
        "build": build,
        "buildIdentity": identity,
        "kvQuality": {"run": quality, "raw": kv_quality, "baselineRaw": baseline_kv_quality},
        "qualityGeneral": {
            "run": quality_general_run,
            "score": quality_score,
            "baselineScore": baseline_score,
            "failures": failures,
            "baselineFailures": baseline_failures,
            "needle": needle,
        },
        "resources": {"run": resources_run, "summary": resources},
        "mtp": {"run": mtp_run, "accepted": accepted, "answers": answers, "tokenDiff": token_diff, "cliDiagnostic": "mtp_accept.py завершился 0xC0000409 одинаково на baseline/candidate; принятие идёт через штатный serve launcher."},
        "notRunOrBaseline": {
            "toolsCheck": "docs links/settings register fail identically on main and candidate; cmake/pytest/Node/torch steps not run",
            "hip": "not run: HIP toolchain/hardware absent; upstream HIP changes covered by static tests and N review",
            "mtpCliDiagnostic": "mtp_accept.py завершился 0xC0000409 одинаково на baseline/candidate; обязательный MTP2 route smoke выполнен через штатный serve launcher.",
        },
    }
    (ROOT / "acceptance-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Upstream 2af30cca acceptance",
        "",
        f"Вердикт: {'PASS' if report['ok'] else 'REVIEW'}.",
        "",
        "| Проверка | Результат |",
        "|---|---|",
    ]
    for name, ok in checks.items():
        lines.append(f"| {name} | {'PASS' if ok else 'REVIEW'} |")
    lines.extend([
        "",
        "## Performance",
        "",
        "| window | pairs | Δpp | Δtg | decision |",
        "|---|---:|---:|---:|---|",
    ])
    for row in performance.get("rows", []):
        lines.append(f"| {row['window']} | {row['repeats']} | {row['deltaPp']:+.2f}% | {row['deltaTg']:+.2f}% | {row['decision']} |")
    lines.extend([
        "",
        "## Quality",
        "",
        f"- General hard: {quality_score.get('pass_w')}/{quality_score.get('total_w')} ({quality_score.get('rate')}); baseline {baseline_score.get('pass_w')}/{baseline_score.get('total_w')} ({baseline_score.get('rate')}).",
        f"- Failures: {', '.join(failures) or 'нет'}; baseline: {', '.join(baseline_failures) or 'нет'}.",
        f"- needle24k: {'PASS' if needle.get('ok') else 'REVIEW'}.",
        "",
        "## MTP и ресурсы",
        "",
        f"- MTP accepted base/test: {accepted}; token diff: {report['mtp']['tokenDiff']}.",
        f"- Resource cases rc: FA={resources.get('fa', {}).get('rc')}, default={resources.get('default', {}).get('rc')}.",
        "",
        "## Ограничения",
        "",
        "- `tools/check`: docs links/settings register падают идентично на main/candidate; cmake/pytest/Node/torch шаги not-run.",
        "- HIP: not-run без HIP toolchain/hardware; upstream HIP delta покрыта static tests и N review.",
        "- MTP CLI diagnostic: `mtp_accept.py` упал 0xC0000409 одинаково на baseline/candidate; принятие выполнено через штатный serve launcher.",
    ])
    (ROOT / "acceptance-summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "failed": [name for name, ok in checks.items() if not ok]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
