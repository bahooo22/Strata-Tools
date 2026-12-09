# -*- coding: utf-8 -*-
"""Мера A по WIP-реестру таксономии (не зависит от отчётов H, но берёт канонические загрузчики).

Проверяет три условия вердикта N по #85:
  У1 левая граница: ни одна строка topic:logs не держится на вхождении алиаса внутрь слова;
  У2 окно тела: насколько меняется набор тегов между BODY_CHARS и чтением файла целиком;
  У3 пересборка из канона: --write в чистое место даёт байт-в-байт тот же реестр.
"""
import io
import json
import os
import re
import subprocess
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import tag_migrate as tm  # noqa: E402

OUT = os.environ.get("MEASURE_OUT", r"E:/tmp/tags_measure")
os.makedirs(OUT, exist_ok=True)

rep = {}
cat = tm.load_catalog(tm.DEFAULT_CATALOG)
reg = tm.load_registry(tm.DEFAULT_REGISTRY)
corpus = tm.load_data_corpus(tm.DATA)
by_path = {r.get("path"): r for r in corpus}
paths = set(by_path)
rep["docs_in_carrier"] = len(paths)
rep["registry_docs"] = len(reg["tags"])
rep["registry_rows"] = sum(len(v) for v in reg["tags"].values())
rep["registry_exempt"] = len(reg["exempt"])
rep["catalog_keys"] = len(cat)
rep["orphans"] = sorted(p for p in reg["tags"] if p not in paths)

# У1: подстрочные следы по ВСЕМ ключам словаря, не только topic:logs.
SUB_RE = re.compile(r"[а-яёa-z]+")
alias_hits = {}
for key, meta in cat.items():
    for a in meta.get("aliases", []) or []:
        for p, tags in reg["tags"].items():
            if key not in tags:
                continue
            rec = by_path.get(p)
            if rec is None:
                continue
            src = tm.sources_of(rec, use_body=True, limit=None)
            low = " ".join(src.values()).lower()
            if not tm.phrase_hit(low, a.lower()):
                m = re.search(re.escape(a.lower()), low)
                if m:
                    w = SUB_RE.findall(low[max(0, m.start() - 12):m.start()])
                    tail = SUB_RE.match(low, m.end())
                    word = (w[-1] if w else "") + a + (tail.group(0) if tail else "")
                    rec2 = alias_hits.setdefault(a.lower(), {})
                    rec2.setdefault(word, set()).add(p)
rep["alias_substring_only"] = {a: {w: sorted(p) for w, p in d.items()} for a, d in alias_hits.items()}
logs_rows = sum(1 for tags in reg["tags"].values() if "topic:logs" in tags)
rep["topic_logs_rows"] = logs_rows

# У2: цена окна — авто-слой при limit=BODY_CHARS против чтения целиком.
def auto_tags(limit):
    out = {}
    for p, rec in by_path.items():
        auto, _review, _scores = tm.classify_scored(rec, cat, use_body=True, limit=limit)
        out[p] = set(auto or [])
    return out

win = auto_tags(tm.BODY_CHARS)
full = auto_tags(None)
diff_docs = {p: (sorted(win[p] ^ full[p]), len(win[p]), len(full[p])) for p in full if win[p] != full[p]}
rep["body_chars"] = tm.BODY_CHARS
rep["window_changed_docs"] = len(diff_docs)
rep["window_delta_rows"] = sum(v[2] - v[1] for v in diff_docs.values())
rep["window_samples"] = sorted(diff_docs.items())[:10]
rep["auto_rows_window"] = sum(len(v) for v in win.values())
rep["auto_rows_full"] = sum(len(v) for v in full.values())

# У3: воспроизводимость --write в чистый каталог.
tmp = os.path.join(OUT, "rewrite")
os.makedirs(tmp, exist_ok=True)
for f in os.listdir(tmp):
    os.remove(os.path.join(tmp, f))
cmd = [sys.executable, "-X", "utf8", os.path.join(DOCS, "tag_migrate.py"), "--write",
       "--registry", os.path.join(tmp, "article-tags.json"),
       "--review", os.path.join(tmp, "article-tags.review.json"),
       "--report-json", os.path.join(tmp, "report.json"),
       "--report-md", os.path.join(tmp, "report.md"),
       "--manual", tm.DEFAULT_MANUAL]
proc = subprocess.run(cmd, cwd=DOCS, capture_output=True, text=True, encoding="utf-8", errors="replace")
rep["rewrite_rc"] = proc.returncode
rep["rewrite_tail"] = (proc.stdout or "").strip().splitlines()[-3:]
a = open(tm.DEFAULT_REGISTRY, "rb").read()
b = open(os.path.join(tmp, "article-tags.json"), "rb").read()
rep["registry_bytes_canon"] = len(a)
rep["registry_bytes_rewrite"] = len(b)
rep["registry_identical"] = a == b

for line in (proc.stderr or "").strip().splitlines()[-5:]:
    rep["rewrite_stderr_tail"] = line

print(json.dumps({k: v for k, v in rep.items() if k != "window_samples"},
                 ensure_ascii=False, indent=1))
with io.open(os.path.join(OUT, "measure.json"), "w", encoding="utf-8") as fh:
    json.dump(rep, fh, ensure_ascii=False, indent=1, sort_keys=True)
print("записано: %s" % os.path.join(OUT, "measure.json"))
