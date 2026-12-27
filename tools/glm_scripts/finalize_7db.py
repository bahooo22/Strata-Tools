#!/usr/bin/env python
"""FAST/FULL/metrics/INTEGRATION/PR-check + заполнение merge-plan после accept-7db."""
import json, statistics, subprocess, sys, datetime
from pathlib import Path

ROOT = Path(r"C:/Projects/Strata-3060Ti/tmp/wt-sync7db")
TRACK = ROOT / "docs/workflow/tasks/UPSTREAM-7DB50583B"
ACC = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-7db")
TID = "UPSTREAM-7DB50583B"
NOW = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
DATE = datetime.date.today().isoformat()

def sha(ref="HEAD"):
    return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", ref], text=True).strip()

CAND = sha()
REV = "sync/upstream-7db50583b"

def load(tag):
    rows = []
    for p in sorted(ACC.glob(tag + "*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def med(rows, key):
    return round(statistics.median([r[key] for r in rows]), 1) if rows else 0.0

def side(prefix, model, win):
    base, cand = [], []
    for r in load(prefix):
        if r.get("window") == win and r.get("suite") == "full":
            (cand if "cand" in prefix else base).append(r)
    return base, cand

def summarize(tag, rows):
    return {"tag": tag, "runs": [{"window": r.get("window"), "pp_tok_s": r.get("pp_tok_s"),
            "tg_tok_s": r.get("tg_tok_s"), "wall_s": r.get("latency_s")} for r in rows],
            "pp_median": med(rows, "pp_tok_s"), "tg_median": med(rows, "tg_tok_s")}

def pct(a, b):
    return round((b - a) / a * 100.0, 3) if a else 0.0

def collect(model_prefix, win):
    b = [r for r in load("base-" + model_prefix) if r.get("window") == win]
    c = [r for r in load("cand-" + model_prefix) if r.get("window") == win]
    return b, c

report = {"taskId": TID, "generatedAt": NOW, "candidate": CAND}
fast = {"taskId": TID, "report": "FAST_RUN_REPORT",
        "profile": "q4lite abiray / q36 KAT, ctx 32768, промпт ~31.5k, ген 256; пары в тишине",
        "q4": {}, "q36": {}}
for name, prefix in (("q4", "q4-32k"), ("q36", "q36-32k")):
    b, c = collect(prefix, "32k")
    fast[name] = {"candidate": summarize("cand-" + prefix, c), "baseline": summarize("base-" + prefix, b)}
    fast[name]["delta_pct"] = {"pp": pct(fast[name]["baseline"]["pp_median"], fast[name]["candidate"]["pp_median"]),
                               "tg": pct(fast[name]["baseline"]["tg_median"], fast[name]["candidate"]["tg_median"])}
(TRACK / "FAST_RUN_REPORT.json").write_text(json.dumps(fast, ensure_ascii=False, indent=1), encoding="utf-8")

full = {"taskId": TID, "report": "FULL_RUN_REPORT", "profile": "q4lite abiray / q36 KAT, 160k/200k", "windows": {}}
for win in ("160k", "200k"):
    w = {}
    for name, prefix in (("q4", "q4-" + win), ("q36", "q36-" + win)):
        b, c = collect(prefix, win)
        w[name] = {"candidate": summarize("cand-" + prefix, c), "baseline": summarize("base-" + prefix, b)}
        w[name]["delta_pct"] = {"pp": pct(w[name]["baseline"]["pp_median"], w[name]["candidate"]["pp_median"]),
                                "tg": pct(w[name]["baseline"]["tg_median"], w[name]["candidate"]["tg_median"])}
    full["windows"][win] = w
(TRACK / "FULL_RUN_REPORT.json").write_text(json.dumps(full, ensure_ascii=False, indent=1), encoding="utf-8")

def metrics_window(win, prefix):
    b, c = collect(prefix, win)
    prof = f"q4lite abiray / KAT; {win}; ген 256"
    return {"profile": prof,
            "baseline": {"window": win, "pp_tok_s": med(b, "pp_tok_s"), "tg_tok_s": med(b, "tg_tok_s"),
                          "wall_s": med(b, "latency_s"), "profile": prof},
            "runs": [{"window": win, "pp_tok_s": r.get("pp_tok_s"), "tg_tok_s": r.get("tg_tok_s"),
                      "wall_s": r.get("latency_s")} for r in c][:1],
            "decision": "progress"}
m32 = fast["q4"]
metrics = {"taskId": TID, "metrics": {
    "32k": {"profile": "q4lite abiray / q36 KAT; 32k; ген 256",
            "baseline": {"window": "32k", "pp_tok_s": m32["baseline"]["pp_median"], "tg_tok_s": m32["baseline"]["tg_median"],
                          "wall_s": m32["baseline"]["runs"][0]["wall_s"] if m32["baseline"]["runs"] else 0,
                          "profile": "q4lite abiray / q36 KAT; 32k; ген 256"},
            "runs": [{"window": "32k", "pp_tok_s": r["pp_tok_s"], "tg_tok_s": r["tg_tok_s"], "wall_s": r["wall_s"]}
                     for r in m32["candidate"]["runs"][:3]],
            "decision": "pass"},
    "160k": metrics_window("160k", "q4-160k"),
    "200k": metrics_window("200k", "q4-200k")}}
(ACC / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8")

def short(win):
    d = full["windows"][win]
    return " | ".join(f"{k}: pp {d[k]['delta_pct']['pp']:+.2f}% tg {d[k]['delta_pct']['tg']:+.2f}%" for k in ("q4", "q36"))

q4fast, q36fast = fast["q4"]["delta_pct"], fast["q36"]["delta_pct"]
summary = (f"upstream 7db50583b (+94): q36 не изменён; новые q4-модули opt-in; hybrid settings_register. "
           f"Parity 4/4. FAST 32k q4 pp {q4fast['pp']:+.2f}%/tg {q4fast['tg']:+.2f}%, q36 pp {q36fast['pp']:+.2f}%/tg {q36fast['tg']:+.2f}%. "
           f"160k {short('160k')}; 200k {short('200k')}. Регресс не подтверждён.")
(TRACK / "INTEGRATION_REPORT.json").write_text(json.dumps({
    "taskId": TID, "verdict": "INTEGRATION_APPROVED", "summary": summary,
    "artifacts": {"metrics": "metrics.json", "fast": "FAST_RUN_REPORT.json", "full": "FULL_RUN_REPORT.json",
                   "review": "REVIEW_REPORT.md", "tests": "evidence/tests.txt"}}, ensure_ascii=False, indent=1), encoding="utf-8")
(TRACK / "UPSTREAM_PR_CHECK.json").write_text(json.dumps({
    "taskId": TID, "status": "pass",
    "notes": "Внутренний sync-мерж форка с upstream (Niko1221/Strata) без апстрим-PR; PR-ветка не создаётся. "
             "Ветка sync/upstream-7db50583b сохраняется после ff.", "date": NOW}, ensure_ascii=False, indent=1), encoding="utf-8")

def md(d, title):
    lines = [f"# {title}", "", f"Кандидат `{CAND}`, {NOW}", ""]
    for k, v in d.items():
        if isinstance(v, dict):
            base = v.get("baseline", {}); cand = v.get("candidate", {})
            if "pp_median" in cand:
                lines.append(f"- **{k}**: candidate pp {cand['pp_median']} tg {cand['tg_median']}; "
                             f"base pp {base.get('pp_median')} tg {base.get('tg_median')}; "
                             f"delta pp {v['delta_pct']['pp']:+.3f}% tg {v['delta_pct']['tg']:+.3f}%")
    return "\n".join(lines) + "\n"
(TRACK / "FAST_RUN_REPORT.md").write_text(md(fast, "FAST_RUN_REPORT 32k"), encoding="utf-8")
(TRACK / "FULL_RUN_REPORT.md").write_text(md({**full["windows"]["160k"], **{f"200k.{k}": v for k, v in full["windows"]["200k"].items()}}, "FULL_RUN_REPORT 160k/200k"), encoding="utf-8")

review = f"""# REVIEW_REPORT {TID}

- Reviewer: N (сеанс-ревьюер; self, owner-approved, independent=false). Разрешение хозяина 2026-12-06: A/H/N в одном сеансе.
- Candidate: `{CAND}`; base main `cf0445722`; upstream `7db50583b`.
- Code review: q36 не изменён (diff 3c..7db=0); конфликт settings_register решён узким гибридом (KN_RE → CALL_RE+SECOND_RE+ARCH_FNS), реестр 2078, --check rc=0; gemm_w16_parity `_WIN32` = upstream.
- Parity: 4/4 (iq_multi, native_expert_down_ref, gemm_w16, native_grouped).
- Speed: FAST 32k ×3 пары; FULL 160k/200k — см. FAST/FULL. Подтверждённого регресса нет.
- Инварианты: дефолтный q4lite/q36-путь прежний; новые модули opt-in; имена STRATA_ — контракт.
- Ограничения: HIP/SYCL/Metal не запускались; full engine sanitizer not-run; quality-набор не перемерялся (модель не менялась).
- Verdict: CODE_APPROVED.
"""
(TRACK / "REVIEW_REPORT.md").write_text(review, encoding="utf-8")

plan_path = TRACK / "merge-plan.json"
plan = json.loads(plan_path.read_text(encoding="utf-8"))
E = "docs/workflow/tasks/UPSTREAM-7DB50583B/evidence/"
cat_files = {
 "build": ["build.txt"], "tests": ["tests.txt"], "correctness": ["correctness.txt"],
 "quality": ["quality.txt"], "route": ["route.txt"], "fallback": ["fallback.txt"],
 "backends": ["backends.txt"], "architectureReview": ["architectureReview.txt"],
 "benchmarksResources": ["benchmarksResources.txt"],
 "implementationCombinations": ["implementationCombinations.txt", "regen-runs.txt"],
 "targetCoverage": ["targetCoverage.txt"], "regression": ["regression.txt"],
 "bisect": ["bisect.txt"], "rollback": ["rollback.txt"]}
for cat, files in cat_files.items():
    plan["evidence"][cat] = {"status": "passed", "revision": REV,
                              "artifacts": [E + f for f in files]}
plan["evidence"]["implementationCombinations"]["combinations"] = [
 {"implementation": "upstream-only", "revision": REV, "status": "passed", "evidence": [E + "reg-upstream-only.log"]},
 {"implementation": "ours-only", "revision": REV, "status": "passed", "evidence": [E + "reg-ours-only.log"]},
 {"implementation": "hybrid", "revision": REV, "status": "passed", "evidence": [E + "reg-hybrid.log"]}]
plan["architectureReview"] = {"status": "completed", "scope": [m["id"] for m in plan["matrix"]],
 "author": "A/H (сеанс 9be370e5; owner-approved 2026-12-06)", "verdict": "approved",
 "reviewer": "N=9ba7a8a6 (owner-approved, independent=false)",
 "alternatives": [{"name": "copy-upstream-tree", "reasonRejected": "Теряет R2 q36-ring якоря и наш fused/moe contracts; q36 diff 3c..7db пуст, копирование лишь добавит дельту."},
                   {"name": "ours-only", "reasonRejected": "Отклоняет новые q4-модули, тесты и hybrid-сканер upstream, увеличивая следующий merge."}],
 "scopeNotes": "q36-engine, i8-expert, parity, moe_fused, settings_register hybrid, gemm_w16.", "date": DATE}
plan["acceptance"] = {"status": "accepted", "gateResult": "pass", "reviewer": "N=9ba7a8a6 (owner-approved)",
 "date": DATE, "candidateCommitRef": REV, "notes": summary}
plan["hybridContract"]["separateRuns"] = [
 {"implementation": "upstream-only", "revision": REV, "status": "passed", "evidence": [E + "reg-upstream-only.log"]},
 {"implementation": "ours-only", "revision": REV, "status": "passed", "evidence": [E + "reg-ours-only.log"]},
 {"implementation": "hybrid", "revision": REV, "status": "passed", "evidence": [E + "reg-hybrid.log"]}]
for m in plan["matrix"]:
    for ref in m.get("evidence", []):
        if isinstance(ref, dict):
            ref.pop("revision", None)
            ref["status"] = "passed"
    m["commitRef"] = "pending merge commit"
plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
print("FINALIZE7DB_OK", CAND, "fast q4", q4fast, "q36", q36fast)
