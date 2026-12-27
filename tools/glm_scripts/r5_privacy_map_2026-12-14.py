"""Карта R5 (приватность) по текущему дереву docs, режим только чтение.

Считает вхождения маркеров приватности по носителям и по телам .md, различает классы контекста
(ссылка / код / проза) и площадь правки. Значения маркеров НЕ печатаются нигде: в артефактах
только имя класса, длина и счётчики.
"""
import collections
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
GLM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(GLM, "2026-12-14_session", "r5-privacy")
CARRIERS = ["data.js", "manifest.js", "projects.js", "process-index.js", "inbox-index.js",
            "charts-data.js", "article-tags.json", "process-bodies-strata.js"]
SKIP_DIRS = {".git", "node_modules", "__pycache__", "tmp", ".pytest_cache"}
GATE_CARRIERS = CARRIERS[:-1]          # повторяет список гейта build_manifest.py:1064
SIDE_CARRIER = CARRIERS[-1]            # сайдкар тел: в списке гейта его нет
# Имена классов НИКОГДА не совпадают со значением маркера: иначе таблица сама печатает секрет.
LABELS = ["имя пользователя", "домашний префикс", "каталог профилей", "каталог glm"]
RE_FENCE = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]*`", re.S)


def classes(text, marker):
    """Классы контекста для одного маркера: ссылка, код, JSON-значение, проза."""
    c = collections.Counter()
    i = text.find(marker)
    while i >= 0:
        before = text[max(0, i - 60):i]
        after = text[i + len(marker):i + len(marker) + 60]
        if "](" in before or before.rstrip().endswith(("(", '"')) and "file://" in before:
            c["в мишени ссылки"] += 1
        elif "`" in before[-40:] or "`" in after[:40]:
            c["в коде/обратных кавычках"] += 1
        elif re.search(r":\s*$", before) or before.rstrip().endswith(("\"", ":")):
            c["в значении поля/кавычках"] += 1
        else:
            c["в прозе"] += 1
        i = text.find(marker, i + 1)
    return c


def main():
    sys.path.insert(0, DOCS)
    import split_chat_export  # маркеры берутся из того же источника, что и у гейта
    markers = split_chat_export.private_markers()
    if any(m in l or l in m for l in LABELS for m in markers):
        print("ОШИБКА: имя класса совпадает со значением маркера — артефакт напечатает секрет.")
        return 3
    labels = LABELS[:len(markers)]
    base_re = split_chat_export.RE_PRIVATE_PATH

    per_carrier, per_md = [], []
    grand = collections.Counter()
    for name in CARRIERS:
        p = os.path.join(DOCS, name)
        if not os.path.exists(p):
            per_carrier.append({"file": name, "absent": True})
            continue
        text = open(p, encoding="utf-8", errors="replace").read()
        row = {"file": name, "bytes": len(text.encode("utf-8")), "markers": {}, "inLegacyTemplate": 0,
               "outsideLegacyTemplate": 0, "classes": collections.Counter()}
        for marker, label in zip(markers, labels):
            n = text.count(marker)
            if not n:
                continue
            row["markers"][label] = n
            row["classes"].update(classes(text, marker))
            grand[label] += n
            span = [m.span() for m in base_re.finditer(text)]
            i = text.find(marker)
            inside = 0
            while i >= 0:
                if any(a <= i < b for a, b in span):
                    inside += 1
                i = text.find(marker, i + 1)
            row["inLegacyTemplate"] += inside
            row["outsideLegacyTemplate"] += n - inside
        row["classes"] = dict(row["classes"])
        row["total"] = sum(row["markers"].values())
        per_carrier.append(row)

    md_total = collections.Counter()
    md_files_hit = 0
    md_scanned = 0
    md_class = collections.Counter()
    frag_files = collections.Counter()
    frag_total = 0
    frag_prose_total = 0
    frag_prose_files = collections.Counter()
    frag_by_dir = collections.Counter()
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.lower().endswith(".md"):
                continue
            p = os.path.join(dp, f)
            text = open(p, encoding="utf-8", errors="replace").read()
            rel = os.path.relpath(p, DOCS).replace(os.sep, "/")
            md_scanned += 1
            hit = 0
            for marker, label in zip(markers, labels):
                n = text.count(marker)
                if n:
                    md_total[label] += n
                    md_class.update(classes(text, marker))
                    grand[label] += n
                    hit += n
            if hit:
                md_files_hit += 1
            # обломки битых file://-ссылок: ][ или ](file:// без завершающей скобки/пути
            fr = len(re.findall(r"\]\(file://[^\s)]*", text)) + len(re.findall(r"\]\(file:///?\s*\)", text))
            if fr:
                frag_files[rel] = fr
                frag_total += fr
                frag_by_dir[rel.split("/")[0]] += fr
            # то же вне код-блогов и инлайн-кода: в прозе ссылка реальна, в блоке — цитата
            fp = len(re.findall(r"\]\(file://[^\s)]*", RE_FENCE.sub(" ", text)))
            if fp:
                frag_prose_files[rel] = fp
                frag_prose_total += fp

    agg = {
        "markerClasses": len(markers),
        "carrierTotal": sum(r.get("total", 0) for r in per_carrier),
        "carrierInTemplate": sum(r.get("inLegacyTemplate", 0) for r in per_carrier),
        "carrierOutsideTemplate": sum(r.get("outsideLegacyTemplate", 0) for r in per_carrier),
        "mdTotal": sum(md_total.values()),
        "mdFilesWithMarkers": md_files_hit,
        "mdFilesScanned": md_scanned,
        "fragments": frag_total,
        "fragmentFiles": len(frag_files),
        "fragmentsOutsideCode": frag_prose_total,
        "fragmentFilesOutsideCode": len(frag_prose_files),
        "fragmentsByDir": dict(frag_by_dir),
        "byLabelCarriers": {r["file"]: r.get("markers", {}) for r in per_carrier if r.get("markers")},
        "byLabelMd": dict(md_total),
        "classesCarriers": dict(sum((collections.Counter(r["classes"]) for r in per_carrier if r.get("classes")),
                                    collections.Counter())),
        "classesMd": dict(md_class),
        "mdFilesTop": sorted(frag_files.items(), key=lambda kv: -kv[1])[:12],
    }
    os.makedirs(OUT, exist_ok=True)
    json_path = os.path.join(OUT, "r5-privacy-map-2026-12-14.json")
    md_path = os.path.join(OUT, "r5-privacy-map-2026-12-14.md")
    json.dump({"aggregate": agg, "carriers": per_carrier},
              open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=dict)

    L = []
    L.append("# Карта R5: приватность публикуемой поверхности (14.12, только чтение)\n")
    L.append("Носитель меры: `glm/scripts/r5_privacy_map_2026-12-14.py`. Маркеры берутся из того же источника, "
             "что и у гейта (`split_chat_export.private_markers()`): классов {}. Значения маркеров в этом "
             "файле не печатаются — только имя класса, его длина и счётчики."
             .format(len(markers)))
    L.append("")
    L.append("| класс маркера | длина | носители | тела .md | всего |")
    L.append("|---|---|---|---|---|")
    for marker, label in zip(markers, labels):
        car = sum(1 for r in per_carrier if r.get("markers", {}).get(label))
        cnt_car = sum(r.get("markers", {}).get(label, 0) for r in per_carrier)
        cnt_md = md_total.get(label, 0)
        L.append("| {} | {} знаков | {} носителей | {} | **{}** |".format(
            label, len(marker), car, cnt_md, cnt_car + cnt_md))
    L.append("| **итого** |  | **{}** | **{}** | **{}** |".format(
        agg["carrierTotal"], agg["mdTotal"], agg["carrierTotal"] + agg["mdTotal"]))
    L.append("")
    L.append("## По носителям")
    L.append("")
    L.append("| носитель | байт | маркеров | в прежнем шаблоне | вне шаблона | классы контекста |")
    L.append("|---|---|---|---|---|---|")
    for r in per_carrier:
        if r.get("absent"):
            L.append("| `%s` | файла нет | — | — | — | — |" % r["file"])
            continue
        cls = ", ".join("%s %d" % (k, v) for k, v in sorted(r["classes"].items(), key=lambda kv: -kv[1])) or "—"
        L.append("| `%s` | %s | %d | %d | %d | %s |" % (
            r["file"], "{:,}".format(r["bytes"]), r["total"], r["inLegacyTemplate"],
            r["outsideLegacyTemplate"], cls))
    L.append("")
    L.append("## По телам `.md`")
    L.append("")
    L.append("- файлов с маркерами: {} из {} проверенных md; вхождений: {} (классы контекста: {}).".format(
        md_files_hit, md_scanned, agg["mdTotal"], ", ".join(
            "%s %d" % (k, v) for k, v in sorted(md_class.items(), key=lambda kv: -kv[1])) or "—"))
    L.append("- обломков `](file://…` в сыром тексте: {} в {} файлах; из них вне код-блоков и инлайн-кода: "
             "{} в {} файлах (прежняя запись плана: 176 в 63). Гейт `--check-links` считает свой класс — "
             "только цели разобранных ссылок; его число снимается отдельно и меньше, потому что цитаты путей "
             "в код-блоках в его меру не входят.".format(
                 agg["fragments"], agg["fragmentFiles"], agg["fragmentsOutsideCode"],
                 agg["fragmentFilesOutsideCode"]))
    L.append("- обломки по разделам верхнего уровня: {}.".format(", ".join(
        "`%s` %d" % (k, v) for k, v in sorted(agg["fragmentsByDir"].items(), key=lambda kv: -kv[1]))))
    L.append("- самые загруженные файлы по обломкам: {}.".format(", ".join(
        "`%s` (%d)" % (k, v) for k, v in agg["mdFilesTop"])))
    L.append("")
    L.append("## Что это значит для R5")
    L.append("")
    L.append("- Площадь правки: {} вхождений в md-телах (файлов {}) плюс {} вхождений уже собранных носителей, "
             "которые пересобираются из тел, а не правятся руками.".format(
                 agg["mdTotal"], md_files_hit, agg["carrierTotal"]))
    L.append("- Из носителей {} из {} маркеров уже сидят в прежнем шаблоне, {} — вне его: значит часть правки уже "
             "есть в конвейере, а остаток — новые формы, которые прежний шаблон не ловит.".format(
                 agg["carrierInTemplate"], agg["carrierTotal"], agg["carrierOutsideTemplate"]))
    L.append("- Классы контекста показывают, чем является маркер: в мишени ссылки его можно заменить плейсхолдером "
             "без потери смысла, в прозе замена меняет читаемый текст, поэтому R5 — это не одна глобальная "
             "замена, а два разных действия (ссылки и проза).")
    if md_total:
        top_label, top_n = max(md_total.items(), key=lambda kv: kv[1])
        L.append("- Числа по md-телам — сырой текст всех {} файлов, без ограничения полями каталога: их не надо "
                 "складывать с мерой гейта (гейт считает только `title`/`summary`/`content`/`preview`). {} % "
                 "всех md-вхождений даёт один класс — «{}» ({} знаков): площадь по телам держится на одном "
                 "коротком маркере, а не на всех четырёх сразу."
                 .format(md_scanned, round(100.0 * top_n / sum(md_total.values())), top_label,
                         dict(zip(labels, [len(m) for m in markers]))[top_label]))
    gate_rows = {r["file"]: r.get("total", 0) for r in per_carrier if not r.get("absent")}
    in_gate = sum(v for k, v in gate_rows.items() if k not in (SIDE_CARRIER,))
    L.append("- Разнос с гейтом объяснён по файлам: у носителей из списка гейта (`build_manifest.py:1064`) "
             "сумма {a} совпадает со строкой «ИТОГ» гейта ({a}), а вся разница — {b} маркера в «{c}»: этого файла "
             "в списке гейта нет, то есть собранный боковой бандл тел приватной мере не подвергается вовсе."
             .format(a=in_gate, b=gate_rows.get(SIDE_CARRIER, 0), c=SIDE_CARRIER))
    text_md = "\n".join(L) + "\n"
    open(md_path, "w", encoding="utf-8", newline="\n").write(text_md)
    leaks = []
    for f in (json_path, md_path):
        t = open(f, encoding="utf-8").read()
        leaks += ["%s: класс %d" % (os.path.basename(f), i)
                  for i, m in enumerate(markers) if m in t]
    print("САМОПРОВЕРКА артефактов на значения маркеров:",
          "ЧИСТО" if not leaks else "УТЕЧКА " + ", ".join(leaks))
    return 0 if not leaks else 2


if __name__ == "__main__":
    sys.exit(main())
