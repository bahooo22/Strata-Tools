"""Печать правила рядом с числом для трёх знаменателей коллизий + сверка словаря tag-catalog (#94, W6).

Только чтение. Берёт каталог из живого data.js, тела - живым read_text (как w6_baseline.py A).
Каждое число печатается с формулировкой правила, по которому оно снято.
"""
import json
import pathlib
import re
import sys

DOCS = pathlib.Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import build_manifest as bm  # noqa: E402

raw = (DOCS / "data.js").read_text(encoding="utf-8", errors="replace")
recs = json.loads(raw.split("window.STRATA_DOCS =", 1)[1].rsplit(";", 1)[0])


def path_of(r):
    p = str(r.get("path", ""))
    return (DOCS.parent / p[3:]) if p.startswith("../") else (DOCS / p)


def head_of(r, chars=400):
    f = path_of(r)
    if not f.exists():
        return ""
    txt, _ = bm.read_text(f)
    return (txt or "")[:chars]


# 1. Маркер id= в шапке (первые 400 знаков тела), значение до пробела/запятой/скобки.
ids = {}
for r in recs:
    for m in re.finditer(r"(?<![0-9A-Za-z_-])id=([^ \t\r\n),;|>`]+)", head_of(r)):
        ids.setdefault(m.group(1), []).append(str(r.get("path")))
d_id = {k: v for k, v in ids.items() if len(v) > 1}
print("ПРАВИЛО 1: `id=<значение>` в первых 400 знаках тела (без учёта форм front-matter).")
print("  ключей-дублей: %d | файлов под ними: %d" % (len(d_id), sum(len(v) for v in d_id.values())))
print("  всего разных id=: %d | всего вхождений: %d" % (len(ids), sum(len(v) for v in ids.values())))

# 2. Хеш-хвост имени в 6 знаков (правило A: последние 6 шестнадцатеричных знаков stem).
tails = {}
for r in recs:
    stem = pathlib.Path(str(r.get("path", ""))).stem
    m = re.search(r"([0-9a-f]{6})$", stem)
    if m:
        tails.setdefault(m.group(1), []).append(str(r.get("path")))
d_tail = {k: v for k, v in tails.items() if len(v) > 1}
print("ПРАВИЛО 2: последние 6 знаков [0-9a-f] в имени файла без расширения.")
print("  хвостов-дублей: %d | файлов под ними: %d" % (len(d_tail), sum(len(v) for v in d_tail.values())))

# 3. Базовое имя файла целиком.
bases = {}
for r in recs:
    b = pathlib.Path(str(r.get("path", ""))).name
    if b:
        bases.setdefault(b, []).append(str(r.get("path")))
d_base = {k: v for k, v in bases.items() if len(v) > 1}
print("ПРАВИЛО 3: полное базовое имя файла (basename с расширением), путь не учитывается.")
print("  имён-дублей: %d | файлов под ними: %d" % (len(d_base), sum(len(v) for v in d_base.values())))

# 4. Словарь тегов: три разных знаменателя «ключей словаря».
cat = json.loads((DOCS / "tag-catalog.json").read_text(encoding="utf-8"))
reg = json.loads((DOCS / "article-tags.json").read_text(encoding="utf-8"))
top = set(cat.keys())
cat_tags = set((cat.get("tags") or {}).keys())
canon = set(t for p in reg.get("tags", {}) for t in reg["tags"][p])
print("ПРАВИЛО 4: словарь tag-catalog.json - ключи верхнего уровня против ключей секции tags.")
print("  ключей верхнего уровня: %d | ключей в секции tags: %d | канон article-tags: %d"
      % (len(top), len(cat_tags), len(canon)))
print("  сироты (в словаре, но нет путей-носителей): %d %s"
      % (len(cat_tags - canon), sorted(cat_tags - canon)))
print("  канон вне словаря: %d %s" % (len(canon - cat_tags), sorted(canon - cat_tags)))
for probe in ("topic:inbox", "topic:srp", "topic:xswitcher"):
    in_cat = probe in cat_tags
    in_reg = any(probe in v for v in reg.get("tags", {}).values())
    print("  %s: в словаре %s | в реестре путей %s" % (probe, "есть" if in_cat else "нет",
                                                       "есть" if in_reg else "нет"))
