"""Зонд №3: три определения границы алиаса на уровне финального реестра + порт project.

current = живой phrase_hit (ASCII по границам, прочее подстрокой);
left    = левая граница для фраз с буквенно-цифровыми краями любого письма (стемы живы);
both    = левая и правая границы (стемы «сборк», «памят» умирают).

Запуск: python -X utf8 probe3_left_boundary.py
"""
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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

CATALOG = tm.load_catalog(os.path.join(DOCS, "tag-catalog.json"))
ALIAS = {}
for key, meta in CATALOG.items():
    al = [a for a in (meta.get("aliases") or []) if a]
    if key not in al:
        al.append(key)
    ALIAS[key] = al

RX_C = {}
RX_L = {}
ORIG = tm.phrase_hit  # сохранённый живой матчер: патч tm.phrase_hit иначе зациклит current


def m_current(low, phrase):
    return ORIG(low, phrase)


def m_left(low, phrase):
    p = phrase.lower()
    if tm.WORDY.match(p):
        return m_current(low, p)
    if not (p and p[0].isalnum() and p[-1].isalnum()):
        return p in low
    rx = RX_L.get(p)
    if rx is None:
        rx = re.compile(r"(?<![^\W_])" + re.escape(p))
        RX_L[p] = rx
    return rx.search(low) is not None


def m_both(low, phrase):
    p = phrase.lower()
    if not (p and p[0].isalnum() and p[-1].isalnum()):
        return p in low
    rx = RX_C.get(p)
    if rx is None:
        rx = re.compile(r"(?<![^\W_])" + re.escape(p) + r"(?![^\W_])")
        RX_C[p] = rx
    return rx.search(low) is not None


_full = {}


def read_full(rel):
    if rel not in _full:
        full = os.path.normpath(os.path.join(DOCS, rel))
        text = ""
        if os.path.isfile(full):
            try:
                text = open(full, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
            except OSError:
                text = ""
        _full[rel] = tm.strip_provenance(tm.strip_frontmatter(text))
    return _full[rel]


corpus = [json.loads(l) for l in open(PIN, encoding="utf-8") if l.strip()]
old = tm.load_registry(os.path.join(DOCS, "article-tags.json"))

# --- project_of с учётом inline-тела против пина ---
data_text = open(os.path.join(DOCS, "data.js"), encoding="utf-8").read()
marker = "window.STRATA_DOCS = "
ddocs, _ = json.JSONDecoder().raw_decode(data_text[data_text.index(marker) + len(marker):])
byd = {d["path"]: d for d in ddocs}


def _project_of(path, section, hay):
    low = (path or "").lower()
    best, best_score = None, 0
    for pid, prefixes, keywords in PROJECTS:
        score = sum(4 for p in prefixes if low.startswith(p))
        score += sum(w for phrase, w in keywords if phrase in hay)
        if score > best_score:
            best, best_score = pid, score
    if best and best_score >= 4:
        return best
    return "strata" if section in STRATA_SECTIONS else "other"


bad = []
for rec in corpus:
    d = byd.get(rec["path"], {})
    calc = _project_of(rec["path"], d.get("section"), text_of(d))
    if calc != rec.get("project"):
        bad.append((rec["path"], rec.get("project"), calc))


print("[К2b] project_of (порт, с inline-телом) расходится с пином на %d из %d" % (len(bad), len(corpus)))
for row in bad[:6]:
    print("      ", row)

# --- Цены трёх матчеров на финальном реестре ---
for body_limit in (tm.BODY_CHARS, None):
    tag = "окно" if body_limit else "полное"
    for name, matcher in (("current", m_current), ("left", m_left), ("both", m_both)):
        tm.phrase_hit = matcher
        tm._BODY_CACHE.clear()
        for rec in corpus:
            if body_limit is None:
                tm._BODY_CACHE[rec["path"]] = read_full(rec["path"])
        known = {r["path"] for r in corpus}
        scores_by_path = {}
        for rec in corpus:
            auto, _rev, key_scores = tm.classify_scored(rec, CATALOG, True)
            if auto:
                scores_by_path[rec["path"]] = key_scores
            if name == "current" and body_limit == tm.BODY_CHARS:
                pass
        tags = tm.merge_by_base(scores_by_path, known)
        manual = tm.carry_manual(old.get("tags", {}), tags, known)
        exempt = dict(old.get("exempt", {}))
        tm.drop_exempt_tags(manual, exempt)
        tags.update(manual)
        tm.drop_exempt_tags(tags, exempt)
        logs = sorted(p for p, ks in tags.items() if "topic:logs" in ks)
        print("[%s/%s] записей %d, назначений %d, строк topic:logs %d" % (
            tag, name, len(tags), sum(len(v) for v in tags.values()), len(logs)))
        globals().setdefault("RES", {})[(tag, name)] = tags
    if body_limit == tm.BODY_CHARS:
        base = RES[("окно", "current")]
    else:
        base = RES[("полное", "current")]
    for name in ("left", "both"):
        got = RES[(tag, name)]
        cur_logs = {p for p, ks in base.items() if "topic:logs" in ks}
        new_logs = {p for p, ks in got.items() if "topic:logs" in ks}
        drops = sum(len(set(base[p]) - set(got.get(p, []))) for p in base if p in got)
        adds = sum(len(set(got[p]) - set(base.get(p, []))) for p in got if p in base)
        ch = sum(1 for p in base if p in got and base[p] != got[p])
        print("  [цена %s/%s] набор изменился у %d, назначений −%d/+%d, topic:logs %d->%d (−%d/+%d)" % (
            tag, name, ch, drops, adds, len(cur_logs), len(new_logs),
            len(cur_logs - new_logs), len(new_logs - cur_logs)))
