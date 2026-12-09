#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенос тегов переименованной карточки в ручной слой канона.

Зачем: автоназначения `tag_migrate` считают алиасы словаря по названию и телу. Прежние имена
карточек - реплики чата - содержали термины («ggml», «llama-cpp», «quantization»), и после
осмысленного переименования часть тегов исчезает: по траншу 1 из 40 карточек 17 потеряли часть
набора, 3 - весь. Содержание файла при этом не менялось, поэтому потеря тега есть следствие
косметики имени, а не новый факт о статье. Ручной слой (`article-tags.manual.json`) - штатный
носитель таких решений: он переживает `--write` и объединяется с автопрогоном.

Использование:
    python carry_renamed_tags.py --root DOCS --plan PLAN.json [--base-ref HEAD]
                                 (--check | --apply | --selftest)
"""
import argparse
import json
import os
import re
import subprocess
import sys

DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")


def new_path_of(item):
    """Путь карточки после переименования: дата-префикс сохраняется, хвост заменяется слагом."""
    raw = item["path"].replace("\\", "/")
    d = os.path.dirname(raw)
    m = DATE_PREFIX.match(os.path.basename(raw))
    prefix = (m.group(1) + "-") if m else ""
    return (d + "/" if d else "") + prefix + item["slug"] + ".md"


def read_registry(repo, ref=None):
    """Реестр тегов: из коммита (ref) или с диска."""
    path = "article-tags.json"
    if ref:
        out = subprocess.run(("git", "-C", repo, "show", "%s:%s" % (ref, path)),
                             capture_output=True, text=True, encoding="utf-8")
        if out.returncode != 0:
            raise SystemExit("реестр не читается из %s: %s" % (ref, out.stderr.strip()[:200]))
        return json.loads(out.stdout)
    return json.load(open(os.path.join(repo, path), encoding="utf-8"))


def read_manual(repo):
    path = os.path.join(repo, "article-tags.manual.json")
    if not os.path.isfile(path):
        raise SystemExit("ручной слой не найден: %s" % path)
    return json.load(open(path, encoding="utf-8")), path


def plan_delta(repo, plan, base_ref):
    """Пара (путь -> недостающие теги) и сводка, без записи."""
    base = read_registry(repo, base_ref)["tags"]
    cur = read_registry(repo)["tags"]
    manual, _ = read_manual(repo)
    rows, lost_all, shrunk, same = [], 0, 0, 0
    for item in plan:
        old = set(base.get(item["path"], []) or [])
        now = set(cur.get(new_path_of(item), []) or [])
        manual_now = set(manual.get("tags", {}).get(new_path_of(item), []) or [])
        missing = sorted(old - now - manual_now)
        if not missing:
            same += 1
            continue
        if not now:
            lost_all += 1
        else:
            shrunk += 1
        rows.append({"path": new_path_of(item), "was": sorted(old), "now": sorted(now),
                     "add": missing})
    return {"сохранили_или_обогатили": same, "потеряли_часть": shrunk,
            "потеряли_всё": lost_all, "строк_в_manual": len(rows), "rows": rows}


def write_manual(repo, rows, base_ref):
    """Дописывает недостающие теги в ручной слой, сохраняя стиль файла и порядок ключей."""
    manual, mpath = read_manual(repo)
    tags = manual.setdefault("tags", {})
    added = 0
    for row in rows:
        prev = set(tags.get(row["path"], []) or [])
        merged = sorted(prev | set(row["add"]))
        if merged != sorted(prev):
            tags[row["path"]] = merged
            added += 1
    manual["tags"] = dict(sorted(tags.items()))
    raw = json.dumps(manual, ensure_ascii=False, indent=1) + "\n"
    open(mpath, "w", encoding="utf-8", newline="\n").write(raw)
    return mpath, added


def selftest():
    """Проверка на искусственном дереве: дельта считается, повтор не добавляет ничего."""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="carry-selftest-")
    repo = os.path.join(tmp, "docs")
    os.makedirs(os.path.join(repo, "imported"))
    old = "imported/2026-11-04-реплика-про-квантизацию-9e7f25.md"
    plan = [{"path": old, "slug": "квантизация-kv-по-профилю-q36", "title": "Квантизация KV"}]
    newp = new_path_of(plan[0])
    for name, tags in (("article-tags.json", {old: ["topic:quantization", "topic:kv"]}),):
        json.dump({"version": 1, "updatedAt": "2026-12-06T00:00:00+00:00", "tags": tags,
                   "exempt": {}}, open(os.path.join(repo, name), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    json.dump({"version": 1, "updatedAt": "2026-12-06T00:00:00+00:00", "note": "тест",
               "tags": {}, "exempt": {}},
              open(os.path.join(repo, "article-tags.manual.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # Новый путь ещё не размечен: база по старому пути даёт два тега, дельта обязана их вернуть.
    d = plan_delta(repo, plan, None)
    assert d["потеряли_всё"] == 1 and d["строк_в_manual"] == 1, d
    mpath, added = write_manual(repo, d["rows"], None)
    m = json.load(open(mpath, encoding="utf-8"))
    assert m["tags"][newp] == ["topic:kv", "topic:quantization"], m["tags"]
    assert added == 1, added
    d2 = plan_delta(repo, plan, None)
    mpath2, added2 = write_manual(repo, d2["rows"], None)
    assert d2["строк_в_manual"] == 0 and added2 == 0, (d2, added2)
    m2 = json.load(open(mpath2, encoding="utf-8"))
    assert m2["tags"][newp] == ["topic:kv", "topic:quantization"], m2["tags"]
    assert open(mpath2, encoding="utf-8").read() == open(mpath, encoding="utf-8").read(), \
        "повторный запуск изменил файл"
    # Дата-префикс обязан сохраниться, а хвост-хеш - исчезнуть.
    assert newp.startswith("imported/2026-11-04-") and "9e7f25" not in newp, newp
    print("SELFTEST: PASS (6 проверок: дельта, запись, идемпотентность набора, байтовая "
          "неизменность файла, отсутствие пустой дельты, дата-префикс)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Перенос тегов переименованной карточки в manual")
    ap.add_argument("--root", default="C:/Projects/Strata-3060Ti/docs")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--base-ref", default=None,
                    help="коммит-база реестра (по умолчанию рабочий реестр равен базе, дельта пуста)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.plan or not os.path.isfile(a.plan):
        raise SystemExit("план не найден: %s" % a.plan)
    plan = json.load(open(a.plan, encoding="utf-8"))
    if not a.base_ref:
        raise SystemExit("нужен --base-ref: без базы нечем мерять потерянные теги")
    d = plan_delta(a.root, plan, a.base_ref)
    print("дельта: сохранили_или_обогатили %d | потеряли_часть %d | потеряли_всё %d | строк в manual %d"
          % (d["сохранили_или_обогатили"], d["потеряли_часть"], d["потеряли_всё"],
             d["строк_в_manual"]))
    for row in d["rows"][:5]:
        print("   ", row["path"][:58], "+", row["add"])
    if a.apply:
        mpath, added = write_manual(a.root, d["rows"], a.base_ref)
        print("записано строк manual: %d -> %s" % (added, mpath))
    return 0


if __name__ == "__main__":
    sys.exit(main())
