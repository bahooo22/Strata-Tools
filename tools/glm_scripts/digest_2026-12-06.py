#!/usr/bin/env python
"""digest_2026-12-06.py - утренний дайджест сессии: собрать все замеры 2026-12-06 в один markdown."""
import json, pathlib, statistics

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
M = GLM / "2026-12-06_session/merge-028/metrics"
P = GLM / "2026-12-06_session/dflash2-port/probe"
OUT = GLM / "2026-12-06_session/SESSION-DIGEST-2026-12-06.md"


def rows(p):
    p = pathlib.Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []


lines = ["# Дайджест сессии 2026-12-06 (ночь)", ""]
# merge / 200k
probe = rows(M / "probe-raw.jsonl")
by = {}
for r in probe:
    by.setdefault(r["tag"], r)
lines.append("## 200k (merge-кандидат v0.2.28)")
lines.append("")
lines.append("| прогон | chunk | pp | tg | слоты |")
lines.append("|---|---:|---:|---:|---:|")
for tag in ("base-200k", "merge-200k", "base-200k-r1", "base-200k-r2", "base-200k-r3",
            "merge-200k-r1", "merge-200k-r2", "merge-200k-r3",
            "merge-200k-p3072", "merge-200k-p4096", "merge-200k-p4096-r2", "merge-200k-p4096-r3",
            "merge-ctx262-p4096"):
    r = by.get(tag)
    if r:
        lines.append("| %s | %s | %.1f | %.1f | %s |" % (tag, r.get("chunk"), r.get("pp_tok_s", 0), r.get("tg_tok_s", 0), r.get("slots")))
lines.append("")
# longctx
lc = rows(M / "longctx-raw.jsonl")
if lc:
    lines.append("## Длинный контекст (needle)")
    lines.append("")
    lines.append("| прогон | prompt tok | pp | tg | latency | needle |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for r in lc:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (r.get("tag"), r.get("prompt_tokens"),
                     r.get("pp_tok_s"), r.get("tg_tok_s"), r.get("latency_s"), r.get("needle_found")))
    lines.append("")
# agent
ag = rows(P / "agent-raw.jsonl")
if ag:
    lines.append("## Агентный сценарий (5 туров)")
    lines.append("")
    lines.append("| прогон | total s | cached (тур 4) | pp | tg |")
    lines.append("|---|---:|---:|---:|---:|")
    for r in ag:
        t = r["turns"][-1] if r.get("turns") else {}
        lines.append("| %s | %s | %s | %s | %s |" % (r.get("tag"), r.get("total_s"), t.get("cached_tokens"),
                     t.get("pp_tok_s"), t.get("tg_tok_s")))
    lines.append("")
lines.append("Полные данные: merge-028/metrics/*.jsonl, dflash2-port/probe/*.jsonl, REPORT-full-suite.md.")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("digest:", OUT, len(OUT.read_bytes()), "B")
