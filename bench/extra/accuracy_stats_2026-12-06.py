#!/usr/bin/env python
"""accuracy_stats_2026-12-06.py - статистика ПРАВИЛЬНОСТИ по всем снятым данным (без скоростей)."""
import json, pathlib

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
Q4 = GLM / "2026-12-05_session/upstream-merge-71/q4cmp"
M = GLM / "2026-12-06_session/merge-028/metrics"
OUT = GLM / "2026-12-06_session/ACCURACY-STATS-2026-12-06.md"


def rows(p):
    p = pathlib.Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []


out = ["# Статистика правильности — ПК (RTX 3060 Ti), 2026-12-06", ""]
out.append("HumanEval (164, greedy):")
out.append("")
out.append("| модель | ядро | ok/164 | pass@1 | статус |")
out.append("|---|---|---:|---:|---|")
for tag, name, core, st in (
    ("kat", "KAT Qwen3.6", "q36", "действителен"),
    ("huihui", "Huihui Qwen3.6", "q36", "действителен"),
    ("abiray-newcore", "Abiray Qwen4", "v0.2.28", "новый (trim+answer)"),
    ("heretic-newcore", "Heretic Qwen4", "v0.2.28", "новый (trim+answer)"),
    ("abiray", "Abiray Qwen4", "старое", "недействителен (800-лимит)"),
    ("heretic", "Heretic Qwen4", "старое", "недействителен (800-лимит)")):
    s = Q4 / "evals" / (tag.replace("newcore-", "newcore-") + "-humaneval-summary.json")
    if not s.is_file():
        s = Q4 / "evals" / (tag + "-humaneval-summary.json")
    if s.is_file():
        d = json.loads(s.read_text(encoding="utf-8"))
        out.append("| %s | %s | %d/%d | %.2f%% | %s |" % (name, core, d["passed"], d["total"], 100 * d["pass_at_1"], st))
out.append("")
out.append("Новые файлы нового ядра: evals/{abiray,heretic}-newcore-humaneval.jsonl (suffix -humaneval).")
out.append("")
rec = Q4 / "hard/m71-qwen4-abiray-general-raw.jsonl"
if rec.is_file():
    t = json.loads(rec.read_text(encoding="utf-8").strip().splitlines()[0])["tasks"]
    w = sum(x["weight"] for x in t if x.get("ok")); wa = sum(x["weight"] for x in t)
    out.append("- general (12 задач, вес): Abiray %d/%d (%.0f %%) — снят на старом ядре." % (w, wa, 100 * w / wa))
rec = Q4 / "hard/m71-qwen4-abiray-coder-raw.jsonl"
if rec.is_file():
    t = json.loads(rec.read_text(encoding="utf-8").strip().splitlines()[0])["tasks"]
    w = sum(x["weight"] for x in t if x.get("ok")); wa = sum(x["weight"] for x in t)
    out.append("- coder (13 задач, вес): Abiray %d/%d (%.0f %%)." % (w, wa, 100 * w / wa))
r = rows(Q4 / "refusal/abiray.jsonl")
if r:
    out.append("- отказы: Abiray %d/%d; Heretic %d/%d." % (
        sum(1 for x in r if x.get("refused")), len(r),
        sum(1 for x in rows(Q4 / "refusal/heretic.jsonl") if x.get("refused")), len(rows(Q4 / "refusal/heretic.jsonl"))))
lc = rows(M / "longctx-raw.jsonl")
for x in lc:
    out.append("- needle: %s — prompt %s ток, %s." % (x.get("tag"), x.get("prompt_tokens"), "найден" if x.get("needle_found") else "ПОТЕРЯН"))
out.append("")
out.append("Примечание: general/coder/отказы сняты на старом ядре; после HumanEval нового ядра — перегнать general/отказы (1 прогон).")
OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
