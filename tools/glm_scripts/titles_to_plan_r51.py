# -*- coding: utf-8 -*-
"""Сборка плана переименований из человеческих названий (раунд r51).

На входе - выход селектора (json с полями path/title/replica) и текстовый файл пар
`ИНДЕКС | название`. На выходе - план для гейта имён: записи path/title/slug, где slug без
дата-префикса, как его ждёт `rename_articles_r48_2026-12-06.py`.

Отличия от первого прогона траншей: сюда добавлена проверка направления, из-за которой транш 7
потребовал второй правки. Гейт имён блокирует только случай «новое имя остаётся началом реплики»,
а обратное направление - «заголовок начинается со слов реплики» - пропускает и оставляет карточку
в классе A. Здесь оно отсекается на сборе плана, а не после применения.

Вызов: python -X utf8 titles_to_plan_r51.py КАНДИДАТЫ НАЗВАНИЯ ПЛАН [КОРЕНЬ_DOCS]
"""
import json
import os
import re
import sys

DOCS = sys.argv[4] if len(sys.argv) > 4 else "C:/Projects/Strata-3060Ti/docs"
CRUDE = ("бля", "еб", "ган", "пид")
PUNCT = " \t.,;:!?«»\"'()[]{}–—-*`/%%"


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower()).strip(PUNCT)


def slugify(title):
    s = title.lower().replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9._-]+", "-", s)
    return re.sub(r"-{2,}", "-", s).strip("-.")[:70]


def words(text, n=3):
    return norm(text).split(" ")[:n]


def main():
    cand_path, titles_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cands = json.load(open(cand_path, encoding="utf-8"))
    want = {}
    for line in open(titles_path, encoding="utf-8"):
        if "|" not in line:
            continue
        idx, title = line.split("|", 1)
        want[int(idx.strip())] = title.strip()
    problems, plan = [], []
    seen_title, seen_slug = set(), set()
    for i, c in enumerate(cands, 1):
        if i not in want:
            continue
        title, rep = want[i], c.get("replica", "")
        slug = slugify(title)
        path = c["path"]
        newrel = "%s/%s" % (path.split("/")[0], slug) + ".md"
        if len(title) > 70:
            problems.append("%2d заголовок %d знаков: %s" % (i, len(title), title))
        if len(slug) < 3:
            problems.append("%2d slug короче 3: %r" % (i, slug))
        low = (title + " " + slug).lower()
        for cr in CRUDE:
            if cr in low:
                problems.append("%2d грубый токен %r в имени %s" % (i, cr, title))
        ntitle, nrep = norm(title), norm(rep)
        if nrep and (nrep.startswith(ntitle) or ntitle.startswith(nrep)):
            problems.append("%2d остаётся в классе A: имя и реплика совпадают как префиксы (%r)" % (i, rep))
        elif nrep and words(ntitle) == words(nrep):
            print("  предупреждение %2d: заголовок начинается с тех же трёх слов, что и реплика" % i)
        if title in seen_title or slug in seen_slug:
            problems.append("%2d дубликат имени: %s" % (i, title))
        if os.path.exists(os.path.join(DOCS, newrel)):
            problems.append("%2d целевой файл уже есть: %s" % (i, newrel))
        seen_title.add(title)
        seen_slug.add(slug)
        plan.append({"path": path, "title": title, "slug": slug})
    json.dump(plan, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    secs = {}
    for e in plan:
        key = e["path"].split("/")[0]
        secs[key] = secs.get(key, 0) + 1
    print("записей в плане: %d | разрезы: %s" % (len(plan), sorted(secs.items(), key=lambda x: -x[1])))
    print("длины заголовков: %d-%d, slug: %d-%d" % (
        min(len(e["title"]) for e in plan), max(len(e["title"]) for e in plan),
        min(len(e["slug"]) for e in plan), max(len(e["slug"]) for e in plan)))
    if problems:
        print("ПРОБЛЕМЫ: %d" % len(problems))
        for p in problems:
            print("  " + p)
        return 1
    print("СБОРКА OK: коллизий и отказов нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())
