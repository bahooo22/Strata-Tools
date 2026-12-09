"""#94 R3: список путей без тегов и exempt + кандидаты для авторского (ручного) слоя.

Мера переиспользует штатные функции docs/tag_migrate.py (каталог, реестр, classify_scored),
чтобы не плодить свою копию правила. Носитель — таблица для решения хозяина: каждый путь
получает предложение "тег" (первый кандидат выше порога) или "exempt" с причиной.

Вызов: python -X utf8 plan94_r3_manual_layer_proposal_2026-12-04.py [--docs ДОCS] [--out ФАЙЛ]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DOCS = r"C:/Projects/Strata-3060Ti/docs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=DEFAULT_DOCS)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    sys.path.insert(0, args.docs)
    import tag_migrate as tm  # noqa: E402

    catalog = tm.load_catalog(os.path.join(args.docs, "tag-catalog.json"))
    registry = tm.load_registry(os.path.join(args.docs, "article-tags.json"))
    manual_path = os.path.join(args.docs, "article-tags.manual.json")
    manual = json.loads(open(manual_path, encoding="utf-8").read()) if os.path.isfile(manual_path) else {}
    docs = tm.read_data_docs(os.path.join(args.docs, "data.js"))
    if not docs:
        print("СБОЙ: data.js не читается — мера не состоялась", file=sys.stderr)
        return 2

    tagged = set(registry.get("tags", {}))
    exempt = set(registry.get("exempt", {}))
    md = [d for d in docs if str(d.get("path", "")).endswith(".md")]
    rest = [d for d in md if d["path"] not in tagged and d["path"] not in exempt]
    print("документов data.js %d | md %d | тегировано %d | exempt %d | без того и другого %d"
          % (len(docs), len(md), len(tagged), len(exempt), len(rest)))
    print("ручной слой: файлов %d | ключей tags %d | ключей exempt %d"
          % (1 if manual else 0, len(manual.get("tags", {})), len(manual.get("exempt", {}))))
    if len(md) != 927:
        print("СБОЙ: md-записей %d вместо ожидаемых 927 — база съёмки поехала" % len(md), file=sys.stderr)
        return 2
    in_manual = [d["path"] for d in rest if d["path"] in manual.get("tags", {})
                 or d["path"] in manual.get("exempt", {})]
    print("из остатка уже в ручном слое: %d" % len(in_manual))

    rows = []
    for d in sorted(rest, key=lambda r: r["path"]):
        rec = {"path": d["path"], "title": d.get("title", ""), "summary": d.get("summary", ""),
               "content": d.get("content", ""), "project": d.get("project", "")}
        auto, review, key_scores, details = tm.classify_scored(rec, catalog, with_details=True)
        def cell(key):
            srcs = ",".join((details.get(key) or {}).get("sources", []))
            return "%s (score %s, %s)" % (key, key_scores.get(key, "?"), srcs or "-")
        conversational = tm.title_is_conversational(tm.norm_text(rec["title"]))
        if auto:
            verdict = "тег: " + auto[0]
        elif conversational:
            verdict = "exempt: разговорный заголовок без сигналов"
        elif review and review[0][0] == "single-source-only":
            verdict = "тег по согласию: " + review[0][1].split(":")[0]
        else:
            verdict = "exempt: нет сигналов выше порога"
        rows.append((d["path"], d.get("project", "?"), verdict,
                     "; ".join(cell(k) for k in auto[1:]) or
                     ("; ".join("%s: %s" % (a, b) for a, b in review[:2]) or "-")))

    lines = ["# Предложение авторского слоя R3 (раунд 35, канон `1290496`)", "",
             "Пути без тегов и без exempt: **%d**. Первое предложение — штатный классификатор, " % len(rest),
             "право финального слова — за хозяином.", "",
             "| путь | проект | предложение | другие кандидаты |", "| --- | --- | --- | --- |"]
    for path, project, verdict, others in rows:
        lines.append("| `%s` | %s | %s | %s |" % (path, project, verdict, others))
    out = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(out)
        print("носитель: %s (%d строк)" % (args.out, len(lines)))
    else:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
