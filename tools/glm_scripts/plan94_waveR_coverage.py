"""#94 волна R: покрытие каноническими тегами на живом каноне (пересъём старых чисел 363/414 и 229).

Старые цифры плана (363 авто-статей из 414 с каноническим `topic:*` и 229 путей без тегов) сняты 03.12
при словаре 48 и до пересъёмки реестра. Мера переиспользует живые читающие функции
`tag_migrate.py` (`read_data_docs`, `load_registry`) и `inbox-index.js` как есть.

Вызов: python -X utf8 plan94_waveR_coverage.py [--docs КАНОН]
"""
import json
import os
import re  # noqa: F401  оставлен: файл читается через raw_decode
import sys

DEFAULT_DOCS = r"C:/Projects/Strata-3060Ti/docs"


def main():
    ap = sys.argv[1:]
    docs = DEFAULT_DOCS
    if "--docs" in ap:
        docs = ap[ap.index("--docs") + 1]
    sys.path.insert(0, docs)
    import tag_migrate as tm  # noqa: E402

    registry = tm.load_registry(os.path.join(docs, "article-tags.json"))
    tags = registry.get("tags", {})
    exempt = registry.get("exempt", {})
    docs_list = tm.read_data_docs(os.path.join(docs, "data.js"))
    if not docs_list:
        print("СБОЙ: data.js не читается - мера не состоялась", file=sys.stderr)
        return 2

    auto = 0
    auto_tagged = 0
    catalog_paths = {d["path"] for d in docs_list}
    tagged_paths = {p for p, v in tags.items() if v}
    untagged = sorted(p for p in catalog_paths if p not in tagged_paths and p not in exempt)

    idx = os.path.join(docs, "inbox-index.js")  # строки живут в window.STRATA_INBOX
    if os.path.isfile(idx):
        raw = open(idx, encoding="utf-8").read()
        i = raw.find("[")
        rows, _ = json.JSONDecoder().raw_decode(raw[i:]) if i >= 0 else ([], 0)
        for r in rows:
            p = r.get("adopted_path") or r.get("path") or r.get("cardPath") or ""
            if not p.endswith(".md"):
                continue
            auto += 1
            if any(k.startswith("topic:") for k in (tags.get(p) or [])):
                auto_tagged += 1
        print("записей авто-слоя в `inbox-index.js`: %d | с каноническим topic: %d"
              % (auto, auto_tagged))
    else:
        print("записей авто-слоя: файл `inbox-index.js` отсутствует")

    md = [d for d in docs_list if str(d.get("path", "")).endswith(".md")]
    print("каталог: записей %d | md %d | тегировано %d | exempt %d | без того и другого %d"
          % (len(docs_list), len(md), len(tagged_paths), len(exempt), len(untagged)))
    print("база плана (03.12, словарь 48): авто 363 из 414 | путей без тегов 229")
    if untagged:
        ext = [p for p in untagged if p.startswith("../")]
        print("из них внешних целей `../`: %d | локальных: %d" % (len(ext), len(untagged) - len(ext)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
