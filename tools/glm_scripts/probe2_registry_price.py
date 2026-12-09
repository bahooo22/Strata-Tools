"""Зонд №2: цена правки на уровне финального реестра и сверка носителей.

Сначала контроль непустоты: пересчёт реестра в памяти (те же matcher и окно, что в живом коде)
обязан дать побайтовый article-tags.json. Только после этого варьировать matcher/тело.

Запуск: python -X utf8 probe2_registry_price.py
"""
import hashlib
import json
import os
import re
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DOCS = "C:/Projects/Strata-3060Ti/docs"
PIN = "C:/Projects/Strata-3060Ti/_pinDinputs/corpus.jsonl"
sys.path.insert(0, DOCS)
import tag_migrate as tm  # noqa: E402

STRATA_SECTIONS = {"measurements", "research", "architecture", "guides", "plan", "issues", "upstream", "reports"}
PROJECTS = [
    ("strata", ["measurements/", "research/", "architecture/", "guides/", "plan/", "issues/", "upstream/", "reports/"],
     [("strata", 6), ("qwen35", 6), ("llama.cpp", 5), ("prefill", 2), ("decode", 2), ("ncmoe", 3), ("mtp", 2),
      ("h2d", 3), ("gguf", 3), ("cuda", 2), ("3060", 3)]),
    ("tezam-parser", [], [("tezam", 8), ("parserjob", 7), ("nextattemptat", 7), ("transactionbehavior", 7),
     ("botuiservice", 7), ("rebus", 5), ("multisave", 5), ("multi-save", 5), ("parser", 2)]),
    ("qoder-i18n", [], [("qoder-i18n", 8), ("qoder_i18n", 8), ("языковой пакет", 7), ("локализац", 6),
     ("l10n", 6), ("cjk", 5), ("перевод интерфейса", 6), ("qoder", 1)]),
    ("xswitcher", [], [("xswitcher", 9)]),
    ("github-desktop", [], [("github desktop", 8), ("github-desktop", 8), ("github_desktop", 8), ("electron", 2)]),
    ("resharper-languagepack", [], [("resharper", 8), ("languagepack", 7), ("language pack", 6), ("dotnet", 1)]),
    ("qoder-docs", ["meta/"], [("каталог документов", 7), ("docs/", 2), ("workflow", 4), ("glm", 3),
     ("qoder logs", 6), ("qoder-logs", 6), ("manifest.js", 5), ("data.js", 5), ("docs coverage", 6), ("reference scan", 5)]),
]


def text_of(doc):
    return " ".join([doc.get("title") or "", doc.get("summary") or "", doc.get("path") or "",
                     doc.get("content") or ""]).lower()


def project_of(doc, text=None):
    path = (doc.get("path") or "").lower()
    hay = text_of(doc) if text is None else text
    best, best_score = None, 0
    for pid, prefixes, keywords in PROJECTS:
        score = sum(4 for p in prefixes if path.startswith(p))
        score += sum(w for phrase, w in keywords if phrase in hay)
        if score > best_score:
            best, best_score = pid, score
    if best and best_score >= 4:
        return best
    return "strata" if doc.get("section") in STRATA_SECTIONS else "other"


RX = {}


def hit_edge(low, phrase):
    ph = phrase.lower()
    if ph not in low:  # граница — подмножество подстроки, префильтр безопасен
        return False
    rx = RX.get(ph)
    if rx is None:
        rx = re.compile(r"(?<![^\W_])" + re.escape(ph) + r"(?![^\W_])")
        RX[ph] = rx
    return rx.search(low) is not None


def hit_sub(low, phrase):
    return phrase.lower() in low


catalog = tm.load_catalog(os.path.join(DOCS, "tag-catalog.json"))
corpus = [json.loads(l) for l in open(PIN, encoding="utf-8") if l.strip()]
old = tm.load_registry(os.path.join(DOCS, "article-tags.json"))
ALIAS = {}
for key, meta in catalog.items():
    al = [a for a in (meta.get("aliases") or []) if a]
    if key not in al:
        al.append(key)
    ALIAS[key] = al

STOP = [s for s in tm.STOP_PHRASES]


def scored(rec, matcher, body_limit):
    """Копия score_doc/classify_scored с предвычисленными множествами попаданий."""
    srcs = tm.sources_of(rec, True)
    if body_limit is not None and not (rec.get("body") or rec.get("content")):
        srcs["body"] = tm.strip_provenance(read_full(rec["path"]))[:body_limit]
    elif body_limit is None:
        srcs["body"] = tm.strip_provenance(read_full(rec["path"])) if not (rec.get("body") or rec.get("content")) else srcs["body"]
    low = {k: (v or "").lower() for k, v in srcs.items()}
    title_low = low.get("title", "")
    conv = any(matcher(title_low, s) for s in STOP)
    if conv:
        low.pop("title", None)
    scores = {}
    for key, al in ALIAS.items():
        meta = catalog[key]
        stop = [s for s in (meta.get("stop") or []) if s]
        hits = []
        for name, text in low.items():
            if stop and any(matcher(text, s) for s in stop):
                continue
            matched = [a for a in al if matcher(text, a)]
            if matched:
                hits.append((name, matched))
        if not hits:
            continue
        scores[key] = {"score": sum(tm.WEIGHTS[n] for n, _ in hits),
                       "sources": sorted(n for n, _ in hits),
                       "matched": sorted({a for _, m in hits for a in m})}
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1]["score"], kv[0]))
    auto = []
    for key, s in ordered[: tm.CAP]:
        if not tm.project_ok(rec, catalog[key]):
            continue
        if s["score"] >= tm.AUTO_MIN_SCORE or len(s["sources"]) >= tm.AUTO_MIN_SOURCES:
            auto.append(key)
    return {k: scores[k]["score"] for k in auto}, scores, ordered[: tm.CAP]


_full = {}


def read_full(rel):
    if rel in _full:
        return _full[rel]
    full = os.path.normpath(os.path.join(DOCS, rel))
    text = ""
    if os.path.isfile(full):
        try:
            text = open(full, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
        except OSError:
            text = ""
    _full[rel] = tm.strip_frontmatter(text)
    return _full[rel]


def registry(matcher, body_limit):
    known = {rec["path"] for rec in corpus}
    scores_by_path = {}
    for rec in corpus:
        key_scores, _s, _o = scored(rec, matcher, body_limit)
        if key_scores:
            scores_by_path[rec["path"]] = key_scores
    tags = tm.merge_by_base(scores_by_path, known)
    manual = tm.carry_manual(old.get("tags", {}), tags, known)
    exempt = dict(old.get("exempt", {}))
    tm.drop_exempt_tags(manual, exempt)
    tags.update(manual)
    tm.drop_exempt_tags(tags, exempt)
    return {"version": tm.VERSION, "tags": tags, "exempt": exempt}, scores_by_path


# 1. Контроль: пересчёт живым matcher-ом и живым окном обязан совпасть с каноническим реестром.
base, base_scores = registry(hit_sub, tm.BODY_CHARS)
blob = tm.write_registry(base, os.path.join(DOCS, "article-tags.json"))
want = open(os.path.join(DOCS, "article-tags.json"), "rb").read()
print("[К1] пересчёт побайтово равен каноническому реестру: %s" % (blob == want))
if blob != want:
    print("     sha пересчёта %s\n     sha канона   %s" % (
        hashlib.sha256(blob).hexdigest()[:16], hashlib.sha256(want).hexdigest()[:16]))
    diff = [(p, base["tags"].get(p), old["tags"].get(p)) for p in
            sorted(set(base["tags"]) ^ set(old["tags"]))][:8]
    print("     расходящиеся пути (первые 8): %s" % diff)
    same_keys = sum(1 for p in set(base["tags"]) & set(old["tags"])
                    if base["tags"][p] == old["tags"][p])
    print("     путей в обоих: %d, из них с одинаковым набором: %d" % (
        len(set(base["tags"]) & set(old["tags"])), same_keys))

# 2. project_of из канона против пина.
bad = 0
for rec in corpus:
    if project_of({"path": rec["path"], "title": rec.get("title"), "summary": rec.get("summary"),
                   "section": rec.get("section"), "content": ""}) != rec.get("project"):
        bad += 1
print("\n[К2] project_of (порт) расходится с пином на %d из %d записей (без учёта content)" % (bad, len(corpus)))

# 3. Цена: варианты matcher × тело.
rows = {}
for name, (matcher, limit) in {
        "подстрока+окно (сейчас)": (hit_sub, tm.BODY_CHARS),
        "граница+окно (A)": (hit_edge, tm.BODY_CHARS),
        "подстрока+полное (B)": (hit_sub, None),
        "граница+полное (A+B)": (hit_edge, None)}.items():
    reg, sc = registry(matcher, limit)
    tag_assigns = sum(len(v) for v in reg["tags"].values())
    logs = sorted(p for p, ks in reg["tags"].items() if "topic:logs" in ks)
    rows[name] = (reg, sc, tag_assigns, logs)
    print("\n[%s] записей реестра %d, назначений тегов %d, exempt %d, строк topic:logs %d" % (
        name, len(reg["tags"]), tag_assigns, len(reg["exempt"]), len(logs)))

cur = rows["подстрока+окно (сейчас)"][0]["tags"]
for name in ("граница+окно (A)", "подстрока+полное (B)", "граница+полное (A+B)"):
    got = rows[name][0]["tags"]
    lost = {p for p in cur if p not in got}
    new = {p for p in got if p not in cur}
    changed = {p for p in cur if p in got and cur[p] != got[p]}
    drops = sum(len(set(cur[p]) - set(got.get(p, []))) for p in cur if p in got)
    adds = sum(len(set(got[p]) - set(cur.get(p, []))) for p in got if p in cur)
    cur_logs = {p for p, ks in cur.items() if "topic:logs" in ks}
    new_logs = {p for p, ks in got.items() if "topic:logs" in ks}
    print("\n[ЦЕНА %s] путей пропало %d, появилось %d, набор изменился у %d; "
          "назначений −%d/+%d; topic:logs %d -> %d (−%d/+%d)" % (
              name, len(lost), len(new), len(changed), drops, adds, len(cur_logs), len(new_logs),
              len(cur_logs - new_logs), len(new_logs - cur_logs)))
    if name.startswith("граница+окно"):
        print("   примеры потерянных topic:logs: %s" % sorted(cur_logs - new_logs)[:6])
        print("   пропавшие пути целиком: %s" % sorted(lost)[:6])
json.dump({k: {"rows": len(v[0]["tags"]), "assigns": v[2], "logs": len(v[3])}
           for k, v in rows.items()}, open("price_summary.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1, sort_keys=True)
print("\nsaved price_summary.json")
