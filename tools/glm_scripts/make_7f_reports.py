#!/usr/bin/env python
"""make_7f_reports.py — отчёты трека UPSTREAM-7F7DDA380 из каталога speed-sync7f."""
import json
import pathlib

T = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/docs/workflow/tasks/UPSTREAM-7F7DDA380")
S = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/speed-sync7f")

TAGS_32 = {
    "q4cand": [f"cand-q4-32k-{i}" for i in (1, 2, 3)],
    "q4base": [f"base-q4-32k-{i}" for i in (1, 2, 3)],
    "q36cand": [f"cand-q36-32k-{i}" for i in (1, 2, 3)],
    "q36base": [f"base-q36-32k-{i}" for i in (1, 2, 3)],
    "q36tgcand": ["cand-q36-tg-1", "cand-q36-tg-2"],
    "q36tgbase": ["base-q36-tg-1", "base-q36-tg-2"],
}
FULL = {"q4c160": "cand-q4-160k", "q4b160": "base-q4-160k", "q4c200": "cand-q4-200k", "q4b200": "base-q4-200k",
        "q36c160": "cand-q36-160k", "q36b160": "base-q36-160k", "q36c200": "cand-q36-200k", "q36b200": "base-q36-200k"}


def summ(tag):
    p = S / (tag + "-summary.json")
    if not p.exists():
        return None
    j = json.loads(p.read_text(encoding="utf-8"))
    return {"tag": tag, "pp_tok_s": j.get("pp_median"), "tg_tok_s": j.get("tg_median"), "wall_s": j.get("wall_s"),
            "hits": j.get("hits")}


def med(vals):
    v = sorted(x for x in vals if x)
    return v[len(v) // 2] if v else None


def block(tags):
    rows = [r for r in (summ(t) for t in tags) if r]
    return {"runs": rows, "pp_median": med([r["pp_tok_s"] for r in rows]), "tg_median": med([r["tg_tok_s"] for r in rows])}


fast = {"taskId": "UPSTREAM-7F7DDA380", "report": "FAST_RUN_REPORT",
        "profile": "q4lite abiray (ctx 32768, kv fp16, spec 2, prefill 4096) и q36 KAT (super-chunk, kv q4_0); промпт ~26.4k, ген 256",
        "q4": {"candidate": block(TAGS_32["q4cand"]), "baseline": block(TAGS_32["q4base"])},
        "q36": {"candidate": block(TAGS_32["q36cand"]), "baseline": block(TAGS_32["q36base"])},
        "q36_tg512": {"candidate": block(TAGS_32["q36tgcand"]), "baseline": block(TAGS_32["q36tgbase"])},
        "note": "первый прогон кандидата q4 (239.7 pp) — холодный старт (прогрев 9.4 с), выброс; медианы по повторам"}
(T / "FAST_RUN_REPORT.json").write_text(json.dumps(fast, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

full = {"taskId": "UPSTREAM-7F7DDA380", "report": "FULL_RUN_REPORT",
        "160k": {"q4": {"baseline": summ(FULL["q4b160"]), "candidate": summ(FULL["q4c160"])},
                 "q36": {"baseline": summ(FULL["q36b160"]), "candidate": summ(FULL["q36c160"])}},
        "200k": {"q4": {"baseline": summ(FULL["q4b200"]), "candidate": summ(FULL["q4c200"])},
                 "q36": {"baseline": summ(FULL["q36b200"]), "candidate": summ(FULL["q36c200"])}},
        "profile": "q4lite kv fp16(32k)/q4_0(160k/200k), prefill 4096; q36 kv q4_0, super-chunk, no-graph на длинных",
        "note": "needle: q36 160k/200k hit у обеих сторон; q4 hits 0 у обеих (не регресс — обе стороны равны)"}
(T / "FULL_RUN_REPORT.json").write_text(json.dumps(full, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def delta(a, b):
    if not a or not b:
        return None
    return round(100.0 * (a - b) / b, 2)


lines = ["# FAST_RUN_REPORT UPSTREAM-7F7DDA380", "",
         "| блок | pp медиана | tg медиана |", "|---|---|---|",
         f"| q4 cand | {fast['q4']['candidate']['pp_median']} | {fast['q4']['candidate']['tg_median']} |",
         f"| q4 base | {fast['q4']['baseline']['pp_median']} | {fast['q4']['baseline']['tg_median']} |",
         f"| q36 cand | {fast['q36']['candidate']['pp_median']} | {fast['q36']['candidate']['tg_median']} |",
         f"| q36 base | {fast['q36']['baseline']['pp_median']} | {fast['q36']['baseline']['tg_median']} |",
         f"| q36 tg512 cand | {fast['q36_tg512']['candidate']['pp_median']} | {fast['q36_tg512']['candidate']['tg_median']} |",
         f"| q36 tg512 base | {fast['q36_tg512']['baseline']['pp_median']} | {fast['q36_tg512']['baseline']['tg_median']} |", ""]
(T / "FAST_RUN_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

lines = ["# FULL_RUN_REPORT UPSTREAM-7F7DDA380", "", "| окно | q4 base pp/tg | q4 cand pp/tg | q36 base pp/tg | q36 cand pp/tg |", "|---|---|---|---|---|"]
for w in ("160k", "200k"):
    q4b, q4c = summ(FULL["q4b" + w[0:1] + "60" if False else ""]) if False else summ(FULL["q4b" + ("160" if w == "160k" else "200")]), summ(FULL["q4c" + ("160" if w == "160k" else "200")])
    q36b, q36c = summ(FULL["q36b" + ("160" if w == "160k" else "200")]), summ(FULL["q36c" + ("160" if w == "160k" else "200")])
    lines.append(f"| {w} | {q4b['pp_tok_s']}/{q4b['tg_tok_s']} | {q4c['pp_tok_s']}/{q4c['tg_tok_s']} | {q36b['pp_tok_s']}/{q36b['tg_tok_s']} | {q36c['pp_tok_s']}/{q36c['tg_tok_s']} |")
lines += ["", "Дельты (cand vs base): q4 160k pp %+.2f %%/tg %+.2f %% (hits %d/%d); q4 200k pp %+.2f %%/tg %+.2f %% (hits %d/%d); "
          "q36 160k pp %+.2f %%/tg %+.2f %% (hits %d/%d); q36 200k pp %+.2f %%/tg %+.2f %% (hits %d/%d)" % (
    delta(summ(FULL["q4c160"])["pp_tok_s"], summ(FULL["q4b160"])["pp_tok_s"]),
    delta(summ(FULL["q4c160"])["tg_tok_s"], summ(FULL["q4b160"])["tg_tok_s"]),
    summ(FULL["q4c160"])["hits"], summ(FULL["q4b160"])["hits"],
    delta(summ(FULL["q4c200"])["pp_tok_s"], summ(FULL["q4b200"])["pp_tok_s"]),
    delta(summ(FULL["q4c200"])["tg_tok_s"], summ(FULL["q4b200"])["tg_tok_s"]),
    summ(FULL["q4c200"])["hits"], summ(FULL["q4b200"])["hits"],
    delta(summ(FULL["q36c160"])["pp_tok_s"], summ(FULL["q36b160"])["pp_tok_s"]),
    delta(summ(FULL["q36c160"])["tg_tok_s"], summ(FULL["q36b160"])["tg_tok_s"]),
    summ(FULL["q36c160"])["hits"], summ(FULL["q36b160"])["hits"],
    delta(summ(FULL["q36c200"])["pp_tok_s"], summ(FULL["q36b200"])["pp_tok_s"]),
    delta(summ(FULL["q36c200"])["tg_tok_s"], summ(FULL["q36b200"])["tg_tok_s"]),
    summ(FULL["q36c200"])["hits"], summ(FULL["q36b200"])["hits"])]
(T / "FULL_RUN_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("reports written")
