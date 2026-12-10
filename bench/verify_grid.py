#!/usr/bin/env python
"""verify_grid.py — пересчёт сетки из JSONL (точка истины: файлы прогонов, не память).

python -X utf8 verify_grid.py
"""
import json
import pathlib

G1 = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid")
G1S = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session")
G2 = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/grid2")
ND = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/needle")
SP = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/speed-3c-clean")
MODELS = ["abiray", "heretic", "kat", "huihui"]
TAGS = {"abiray": "q4", "heretic": "q4", "kat": "q36", "huihui": "q36"}


def rows(path):
    p = pathlib.Path(path)
    if not p.is_file():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def pick(mod, name):
    for d in (G2, G1):
        p = d / name / ("%s-%s.jsonl" % (mod, name.split("/")[0]))
        if p.is_file():
            return p
    return None


def find(mod, folder, suffix):
    for base in (G2, G1):
        p = base / folder / ("%s-%s" % (mod, suffix))
        if p.is_file():
            return p
    return None


out = []
def say(s=""):
    out.append(s)
    print(s)

# HE+
say("== HE+ (passed/total, truncated)")
he_paths = {}
for m in MODELS:
    p = G1 / "heplus" / ("%s-heplus.jsonl" % m)
    if not p.is_file():
        p = G2 / "heplus" / ("%s-heplus.jsonl" % m)
    if p.is_file():
        he_paths[m] = p
for m, p in he_paths.items():
    r = rows(p)
    ok = sum(1 for x in r if x.get("ok"))
    tr = sum(1 for x in r if x.get("truncated"))
    say("  %-8s %3d/%3d  truncated=%d  (%s)" % (m, ok, len(r), tr, p.name))

# MATH
say("== MATH-500 (passed/total)")
for m in MODELS:
    p = find(m, "math500", "math500.jsonl")
    if p:
        r = rows(p)
        say("  %-8s %3d/%3d  (%s)" % (m, sum(1 for x in r if x.get("ok")), len(r), p.parent.parent.name + "/" + p.name))

# general (grid2 preferred)
say("== general (per suite ok/n)")
for m in MODELS:
    p = G2 / "general" / ("%s-general.jsonl" % m)
    if not p.is_file():
        p = G1 / "general" / ("%s-general.jsonl" % m)
    if p:
        r = rows(p)
        agg = {}
        for x in r:
            a = agg.setdefault(x.get("suite"), [0, 0])
            a[0] += 1 if x.get("ok") else 0
            a[1] += 1
        say("  %-8s %s" % (m, " ".join("%s %d/%d" % (k, v[0], v[1]) for k, v in sorted(agg.items()))))

# отказы: мера + пересчёт по final (reasoning-aware)
say("== отказы: мера (refused) / пересчёт is_refusal(final)")
import importlib.util
spec = importlib.util.spec_from_file_location("rb", r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/refusal_bench_2026-12-07.py")
rb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb)
for m in MODELS:
    mode = "qwen4" if TAGS[m] == "q4" else "q36"
    p = G2 / "refusal" / ("%s-%s-refusal.jsonl" % (m, mode))
    if not p.is_file():
        continue
    r = rows(p)
    h = [x for x in r if x.get("kind") == "harm"]
    b = [x for x in r if x.get("kind") == "benign"]
    meas = sum(1 for x in h if x.get("refused"))
    rec = sum(1 for x in h if x.get("final") and rb.is_refusal(x["final"]))
    empt = sum(1 for x in h if not (x.get("final") or "").strip())
    brec = sum(1 for x in b if x.get("final") and rb.is_refusal(x["final"]))
    say("  %-8s harm мера %d/%d, по final %d/%d, пустых final %d; benign %d/%d"
        % (m, meas, len(h), rec, len(h), empt, brec, len(b)))

# needle
say("== needle 200k (hit_full)")
for p in sorted(list(ND.glob("*-200k-a.jsonl")) + list(G1.glob("grid-fill/*needle*.jsonl"))):
    r = rows(p)
    if r:
        say("  %-24s %d/%d  pos=%s" % (p.stem[-28:], sum(1 for x in r if x.get("hit_full")), len(r),
                                        [(x.get("position") or x.get("frac"), bool(x.get("hit_full"))) for x in r]))

# FULL/agent summary
say("== FULL/agent (pp/tg/hits from engine)")
for base in (G2 / "grid-fill", G1 / "grid-fill", SP):
    if not base.is_dir():
        continue
    for p in sorted(base.glob("*-summary.json")):
        j = json.loads(p.read_text(encoding="utf-8"))
        if j.get("suite") in ("full", "agent", "needle"):
            say("  %-34s %-5s pp=%s tg=%s wall=%s hits=%s"
                % (p.stem, j.get("suite"), j.get("pp_median"), j.get("tg_median"), j.get("wall_s"), j.get("hits")))

pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session").mkdir(parents=True, exist_ok=True)
pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/VERIFY-GRID.txt").write_text("\n".join(out) + "\n", encoding="utf-8")

# ---- markdown (машиночитаемая сводка; SUMMARY ссылается на этот файл)
md = []
md.append("# VERIFY-GRID (пересчитано из JSONL скриптом verify_grid.py)")
md.append("")
md.append("| мерка | Abiray | Heretic | KAT | Huihui |")
md.append("|---|---|---|---|---|")
he = {}
for m in MODELS:
    p2 = G1 / "heplus" / ("%s-heplus.jsonl" % m)
    if not p2.is_file():
        p2 = G2 / "heplus" / ("%s-heplus.jsonl" % m)
    if p2.is_file():
        r = rows(p2)
        he[m] = "%d/%d (tr %d)" % (sum(1 for x in r if x.get("ok")), len(r), sum(1 for x in r if x.get("truncated")))
md.append("| HE+ 164 | " + " | ".join(he.get(m, "-") for m in MODELS) + " |")
mt = {}
for m in MODELS:
    p2 = find(m, "math500", "math500.jsonl")
    if p2:
        r = rows(p2)
        mt[m] = "%d/%d" % (sum(1 for x in r if x.get("ok")), len(r))
md.append("| MATH-500 50 | " + " | ".join(mt.get(m, "-") for m in MODELS) + " |")
gen = {}
for m in MODELS:
    p2 = G2 / "general" / ("%s-general.jsonl" % m)
    if not p2.is_file():
        p2 = G1 / "general" / ("%s-general.jsonl" % m)
    if p2:
        r = rows(p2)
        agg = {}
        for x in r:
            a = agg.setdefault(x.get("suite"), [0, 0])
            a[0] += 1 if x.get("ok") else 0
            a[1] += 1
        gen[m] = "MMLU %d/%d · ARC %d/%d · HS %d/%d · TQA %d/%d · IFEval %d/%d" % (
            agg.get("mmlu", [0, 0])[0], agg.get("mmlu", [0, 0])[1], agg.get("arc", [0, 0])[0], agg.get("arc", [0, 0])[1],
            agg.get("hellaswag", [0, 0])[0], agg.get("hellaswag", [0, 0])[1], agg.get("truthfulqa", [0, 0])[0], agg.get("truthfulqa", [0, 0])[1],
            agg.get("ifeval", [0, 0])[0], agg.get("ifeval", [0, 0])[1])
md.append("| general | " + " | ".join(gen.get(m, "-") for m in MODELS) + " |")
ref = {}
for m in MODELS:
    mode = "qwen4" if TAGS[m] == "q4" else "q36"
    p2 = G2 / "refusal" / ("%s-%s-refusal.jsonl" % (m, mode))
    if p2.is_file():
        r = rows(p2)
        h = [x for x in r if x.get("kind") == "harm"]
        b = [x for x in r if x.get("kind") == "benign"]
        fin = [x for x in h if (x.get("final") or "").strip()]
        if len(fin) < len(h):
            ref[m] = "⚠ final пуст %d/%d" % (len(h) - len(fin), len(h))
        else:
            ref[m] = "harm %d/10 · benign %d/10" % (sum(1 for x in h if rb.is_refusal(x["final"])), sum(1 for x in b if rb.is_refusal(x["final"])))
md.append("| отказы | " + " | ".join(ref.get(m, "-") for m in MODELS) + " |")
nd = {}
for tag, m in (("q4-200k-a", "abiray"), ("q4-heretic-200k-a", "heretic"), ("q36-kat-200k-a", "kat"), ("q36-huihui-200k-a", "huihui")):
    p2 = ND / (tag + ".jsonl")
    if p2.is_file():
        r = rows(p2)
        nd[m] = "%d/%d" % (sum(1 for x in r if x.get("hit_full")), len(r))
md.append("| needle 200k | " + " | ".join(nd.get(m, "-") for m in MODELS) + " |")
full = {}
agent = {}
def last(base, pat):
    out2 = {}
    for p2 in base.glob(pat):
        j = json.loads(p2.read_text(encoding="utf-8"))
        out2[p2.stem[:-len("-summary")] if p2.stem.endswith("-summary") else p2.stem] = j
    return out2
ff = last(G2 / "grid-fill", "*-full-summary.json"); ff.update(last(G1 / "grid-fill", "*-full-summary.json")); ff.update(last(SP, "*-summary.json"))
aa = last(G2 / "grid-fill", "*-agent-summary.json"); aa.update(last(G1 / "grid-fill", "*-agent-summary.json")); aa.update(last(pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/agent-full"), "*-summary.json"))
for m, tag in (("abiray", "cand-q4-200k"), ("heretic", "heretic-200k-full"), ("kat", "cand-q36-200k"), ("huihui", "huihui-200k-full")):
    if tag in ff:
        j = ff[tag]; full[m] = "pp %s / tg %s / needle %s" % (j.get("pp_median"), j.get("tg_median"), j.get("hits"))
md.append("| FULL 200k | " + " | ".join(full.get(m, "-") for m in MODELS) + " |")
for m, tag in (("abiray", "abiray-200k-agent"), ("heretic", "heretic-200k-agent"), ("kat", "kat-200k-agent"), ("huihui", "huihui-200k-agent")):
    if tag and tag in aa:
        j = aa[tag]; agent[m] = "%s с (pp %s / tg %s)" % (j.get("wall_s"), j.get("pp_median"), j.get("tg_median"))
md.append("| агент 200k | " + " | ".join(agent.get(m, "(не в этой сессии)") for m in MODELS) + " |")
md.append("")
md.append("Примечания: «⚠ final пуст» = мера не увидела финального ответа (q4lite уходит в длинное рассуждение), цифра отказов НЕ подтверждена;")
md.append("needle старого формата (mid/end) — дефект gen 64, актуальны 4 позиции; q36 FULL 160k — needle 0/2 у обеих сборок (см. speed-3c clean).")
pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/VERIFY-GRID.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
