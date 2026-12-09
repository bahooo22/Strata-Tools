"""Слияние ручного слоя разметки в реестр article-tags.json (пункт #80).

Реестр пишет генератор копии, поэтому ручная разметка накладывается СВЕРХ авто-результата:
авто-тег не перетирается, человеческий тег появляется только там, где автопрогон молчал,
exempt добавляется с причиной. Сериализация и логика updatedAt берутся у самой копии
(tag_migrate.write_registry), чтобы не заводить второй формат записи.

Вызов:
    python -X utf8 apply_manual_marking_2026-11-30.py --copy КАТАЛОГ_КОПИИ --manual FILE [--apply]
Без --apply только печатает, что изменится и сколько ошибок гейта остаётся.
"""
import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", required=True, help="каталог копии (содержит docs/ и inputs/)")
    ap.add_argument("--manual", required=True, help="manual-marking-2026-11-30.json")
    ap.add_argument("--apply", action="store_true", help="записать реестр (по умолчанию только отчёт)")
    args = ap.parse_args(argv[1:])

    docs = os.path.join(args.copy, "docs")
    tm = load_module("tag_migrate_under_merge", os.path.join(docs, "tag_migrate.py"))
    acc = load_module("accept_for_paths", os.path.join(HERE, "accept_article_tags_2026-11-30.py"))

    reg_path = os.path.join(docs, "article-tags.json")
    with open(reg_path, encoding="utf-8") as fh:
        reg = json.load(fh)
    with open(args.manual, encoding="utf-8") as fh:
        manual = json.load(fh)

    tags = dict(reg.get("tags") or {})
    exempt = dict(reg.get("exempt") or {})
    added_tags = [p for p, k in (manual.get("tags") or {}).items() if not tags.get(p)]
    for p in added_tags:
        tags[p] = manual["tags"][p]
    over = [p for p in (manual.get("tags") or {}) if tags.get(p) and p not in added_tags]
    added_exempt = [p for p, r in (manual.get("exempt") or {}).items() if p not in exempt]
    for p in added_exempt:
        exempt[p] = manual["exempt"][p]
    # Политика: ручной exempt сильнее авто-тега. Служебный скрипт не должен попадать в облако тем
    # только потому, что словарь стал шире, поэтому авто-тег с exempt-пути снимается явно, с числом
    # в отчёте, а не молча.
    conflict = [p for p in (manual.get("exempt") or {}) if tags.get(p)]
    for p in conflict:
        del tags[p]
    manual_tag_on_exempt = [p for p in (manual.get("tags") or {}) if p in exempt]

    merged = {"version": reg.get("version"), "updatedAt": reg.get("updatedAt"),
              "tags": tags, "exempt": exempt}
    catalog = tm.normalize_catalog(json.load(open(os.path.join(docs, "tag-catalog.json"),
                                                  encoding="utf-8")))
    paths, err = acc.datajs_paths(os.path.join(docs, "data.js"))
    errs_before = len(tm.check(reg, catalog, set(paths))) if not err else -1
    errs_after = len(tm.check(merged, catalog, set(paths))) if not err else -1

    print("ручной слой: тегов добавлено %d, exempt добавлено %d" % (len(added_tags), len(added_exempt)))
    print("реестр: записей %d -> %d, exempt %d -> %d"
          % (len(reg.get("tags") or {}), len(tags), len(reg.get("exempt") or {}), len(exempt)))
    if err:
        print("ГЕЙТ НЕ ИЗМЕРЕН: %s" % err)
        return 2
    print("ошибок TAGS: было %d, станет %d" % (errs_before, errs_after))
    if over:
        print("  теги уже даны автопрогоном (не перетёрты): %d" % len(over))
    if conflict:
        print("  exempt победил: авто-теги сняты с %d путей, примеры: %s"
              % (len(conflict), ", ".join(conflict[:4])))
    if manual_tag_on_exempt:
        print("  ОШИБКА СЛОЯ: ручная разметка даёт тег и exempt одному пути: %s"
              % ", ".join(manual_tag_on_exempt[:5]))
        return 1
    if not args.apply:
        print("только отчёт: реестр не изменён (нужен --apply)")
        return 0
    # write_registry возвращает байты и сам файл не трогает: запись на стороне вызывающего
    data = tm.write_registry(merged, reg_path)
    with open(reg_path, "wb") as fh:
        fh.write(data)
    back = json.load(open(reg_path, encoding="utf-8"))
    if len(back.get("tags") or {}) != len(tags) or len(back.get("exempt") or {}) != len(exempt):
        print("ЗАПИСЬ НЕ СОШЛАСЬ: тегов %d, exempt %d"
              % (len(back.get("tags") or {}), len(back.get("exempt") or {})))
        return 1
    print("записано: %s (тегов %d, exempt %d)" % (reg_path, len(back["tags"]), len(back["exempt"])))
    return 0 if errs_after == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
