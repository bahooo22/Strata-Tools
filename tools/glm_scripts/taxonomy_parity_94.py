"""Парность таксономии: словарь, реестр путей, STRATA_TAGS и ручный слой в одном снимке.

Мера отвечает на четыре вопроса сразу:
  1) теги-сироты - ключи реестра, которых нет в словаре;
  2) пустые ключи - ключи словаря без единого носителя в реестре;
  3) расхождение словаря со STRATA_TAGS в собранном data.js;
  4) ссылки ручного слоя на несуществующие ключи.

Чтение только-только переснятого реестра (--registry из tag_audit_fixed_point.py) отделяет
«канон зелёный» от «реестр совпадает с тем, что правило производит на этом словаре».

Пример:
  python -X utf8 taxonomy_parity_94.py --docs C:/Projects/Strata-3060Ti/docs
  python -X utf8 taxonomy_parity_94.py --docs ... --registry E:/tmp/fp5/article-tags.json
"""
import argparse
import json
import os
import re
import sys


def jload(path):
    with open(path, "rb") as fh:
        return json.loads(fh.read().decode("utf-8"))


def strata_tags_keys(path):
    """Ключи STRATA_TAGS из собранного data.js без выполнения кода."""
    raw = open(path, "rb").read().decode("utf-8", "replace")
    m = re.search(r"STRATA_TAGS\s*=\s*(\{)", raw)
    if not m:
        return None, "STRATA_TAGS не найден"
    depth, i = 0, m.start(1)
    for k in range(i, len(raw)):
        if raw[k] == "{":
            depth += 1
        elif raw[k] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return sorted(json.loads(raw[i:k + 1])), None
                except Exception as exc:
                    return None, "разбор блока не удался: %s" % exc
    return None, "блок не закрыт"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True)
    ap.add_argument("--registry", help="переснятый реестр вместо канонического")
    ap.add_argument("--show", type=int, default=8)
    args = ap.parse_args()

    cat = jload(os.path.join(args.docs, "tag-catalog.json"))
    cat_keys = set(cat.get("tags", {}))
    reg_path = args.registry or os.path.join(args.docs, "article-tags.json")
    reg = jload(reg_path)
    tags = reg.get("tags", {})
    used = set()
    for lst in tags.values():
        used |= set(lst)
    carriers = {k: sum(1 for lst in tags.values() if k in lst) for k in cat_keys}

    print("источник реестра: %s" % reg_path)
    print("словарь: ключей %d | реестр: записей %d | unique тегов в реестре %d"
          % (len(cat_keys), len(tags), len(used)))

    orphans = sorted(used - cat_keys)
    empties = sorted(k for k, n in carriers.items() if n == 0)
    print("\n1) теги-сироты (нет в словаре): %d %s" % (len(orphans), orphans[:args.show]))
    print("2) пустые ключи словаря (ноль носителей): %d %s" % (len(empties), empties[:args.show]))

    data = os.path.join(args.docs, "data.js")
    keys, err = strata_tags_keys(data) if os.path.isfile(data) else (None, "data.js нет")
    if keys is None:
        print("3) STRATA_TAGS: %s" % err)
    else:
        ks = set(keys)
        print("3) STRATA_TAGS: ключей %d | против словаря: только в тегах %s | только в STRATA_TAGS %s"
              % (len(ks), sorted(cat_keys - ks)[:args.show], sorted(ks - cat_keys)[:args.show]))

    man_path = os.path.join(args.docs, "article-tags.manual.json")
    if os.path.isfile(man_path):
        man = jload(man_path)
        mtags, mex = man.get("tags") or {}, man.get("exempt") or {}
        mkeys = set()
        for lst in mtags.values():
            mkeys |= set(lst or [])
        if not mtags:
            print("   ВНИМАНИЕ: ручной слой прочитан пустым - проверь форму файла, "
                  "иначе «0 вне словаря» ложно")
        print("4) ручной слой: путей с тегами %d | exempt-строк %d | ключей упомянуто %d | "
              "вне словаря %s"
              % (len(mtags), len(mex), len(mkeys), sorted(mkeys - cat_keys)[:args.show]))

    ex = reg.get("exempt", {})
    print("5) exempt: %d записей" % (len(ex),))
    if carriers:
        top = sorted(carriers.items(), key=lambda kv: -kv[1])[:args.show]
        print("\nраспределение носителей (топ-%d): %s" % (args.show, top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
