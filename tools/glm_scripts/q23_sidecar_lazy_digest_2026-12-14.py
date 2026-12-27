"""Мера по вопросам 2 и 3 письма (УС-1 боковой бандл тел, УС-2 ленивый <script>), только чтение.

Считает: вес начальной загрузки витрины на file://, состав и вес бокового бандла, что меняется при
публикации бандла обычным тегом против отложенной вставки <script>. Артефакты — в сеансовом каталоге.
"""
import json
import os
import re
import statistics
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
GLM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(GLM, "2026-12-14_session", "sidecar-lazy")
SIDECAR = "process-bodies-strata.js"


def scripts_of_index():
    html = open(os.path.join(DOCS, "index.html"), encoding="utf-8").read()
    rows = []
    for m in re.finditer(r"<script[^>]*\bsrc=\"([^\"]+)\"[^>]*>", html):
        p = m.group(1)
        full = os.path.join(DOCS, p.replace("/", os.sep))
        rows.append((p, os.path.getsize(full) if os.path.exists(full) else None))
    inline = sum(len(m.group(1).encode("utf-8")) for m in re.finditer(r"<script>(.*?)</script>", html, re.S))
    css = [(m.group(1), os.path.getsize(os.path.join(DOCS, m.group(1).replace("/", os.sep))))
           for m in re.finditer(r"<link[^>]*href=\"([^\"]+\.css)\"", html)]
    return rows, inline, css


def sidecar_bundle():
    text = open(os.path.join(DOCS, SIDECAR), encoding="utf-8").read()
    glob = re.search(r"window\.(\w+)\s*=", text).group(1)
    payload = json.loads(text[text.index("{", text.index("=")):].rstrip().rstrip(";\n"))
    bodies = {k: len((v.get("body") or "").encode("utf-8")) for k, v in payload.items()}
    sections = {}
    for k in payload:
        sections[k.split("/")[0]] = sections.get(k.split("/")[0], 0) + 1
    return glob, len(text.encode("utf-8")), bodies, sections


def main():
    rows, inline, css = scripts_of_index()
    total = sum(s for _, s in rows if s) + inline
    glob, sb, bodies, sections = sidecar_bundle()
    app = open(os.path.join(DOCS, "app.js"), encoding="utf-8").read()
    refs = {
        "globalInApp": glob in app,
        "sidecarInIndex": SIDECAR in open(os.path.join(DOCS, "index.html"), encoding="utf-8").read(),
        "createElementScript": len(re.findall(r"createElement\(\s*[\"']script", app)),
        "fetchInApp": len(re.findall(r"\bfetch\s*\(", app)),
    }
    vals = sorted(bodies.values())
    med = statistics.median(vals) if vals else 0
    per_section_bytes = {}
    text = open(os.path.join(DOCS, SIDECAR), encoding="utf-8").read()
    payload = json.loads(text[text.index("{", text.index("=")):].rstrip().rstrip(";\n"))
    for k, v in payload.items():
        if "/" not in k:
            continue
        sec = k.split("/")[0]
        per_section_bytes[sec] = per_section_bytes.get(sec, 0) + len((v.get("body") or "").encode("utf-8"))
    L = []
    L.append("# Мера по УС-1 и УС-2 (боковой бандл тел и ленивая загрузка), 14.12, только чтение\n")
    L.append("Носитель: `glm/scripts/q23_sidecar_lazy_digest_2026-12-14.py`; источники: `docs/index.html`, "
             "`docs/app.js`, `docs/%s`, `docs/build_manifest.py`.\n" % SIDECAR)
    L.append("## Начальная загрузка витрины на `file://`")
    L.append("")
    L.append("| ресурс | байт |")
    L.append("|---|---|")
    for p, s in rows:
        L.append("| `%s` | %s |" % (p, "{:,}".format(s) if s else "НЕТ ФАЙЛА"))
    L.append("| инлайновые `<script>` в `index.html` | {:,} |".format(inline))
    for p, s in css:
        L.append("| `%s` (стиль) | {:,} |".format(s) % p)
    L.append("| **итого скрипты** | **{:,}** |".format(total))
    L.append("| бандл тел `%s` | **{:,}** |".format(sb) % SIDECAR)
    L.append("")
    L.append("## Что в бандле")
    L.append("")
    L.append("- глобальная переменная: `window.{}`, структура: путь → `{{body, disk_bytes}}`;".format(glob))
    L.append("- тел: {}; байт: {:,}; медианное тело {:,} Б; максимум {:,} Б; минимум {:,} Б;".format(
        len(bodies), sb, int(med), max(vals) if vals else 0, min(vals) if vals else 0))
    L.append("- разделы (файлов): {}.".format(", ".join(
        "%s %d (%s Б)" % (k, v, "{:,}".format(per_section_bytes.get(k) or 0)) for k, v in sorted(
            sections.items(), key=lambda kv: -kv[1]))))
    if any("/" not in k for k in payload):
        L.append("- ключей без раздела (не в каталоге секции): {} — считаются отдельно, в разрез по разделам не "
                 "входят.".format(", ".join("`{}`".format(k) for k in payload if "/" not in k)))
    L.append("")
    L.append("## Связь бандла с кодом (сегодня)")
    L.append("")
    L.append("| проверка | значение |")
    L.append("|---|---|")
    L.append("| `index.html` ссылается на бандл | {} |".format("да" if refs["sidecarInIndex"] else "нет"))
    L.append("| `app.js` читает `window.{}` | {} |".format(glob, "да" if refs["globalInApp"] else "нет"))
    L.append("| `createElement(\"script\")` в `app.js` | {} вхождений |".format(refs["createElementScript"]))
    L.append("| `fetch(` в `app.js` | {} вхождений |".format(refs["fetchInApp"]))
    L.append("")
    L.append("Комментарий `app.js:2` фиксирует ограничение платформы: «Запросов к файлам нет — на file:// "
             "браузер блокирует fetch», поэтому отложенная доставка возможна только вставкой тега `<script>`.")
    L.append("")
    L.append("## Три варианта доставки (число = байты, которые посетитель тянет до первого экрана)")
    L.append("")
    L.append("| вариант | начальные байт | дельта | когда тянется бандл |")
    L.append("|---|---|---|---|")
    L.append("| сейчас (бандл не подключён) | {:,} | — | никогда: файл весит {:,} Б на диске и не читается |".format(
        total, sb))
    L.append("| УС-1 без УС-2: обычный `<script src>` в `index.html` | {:,} | +{:,} Б (+{:.1f} %) | при каждой загрузке страницы |".format(
        total + sb, sb, 100.0 * sb / total))
    L.append("| УС-1 + УС-2: отложенная вставка `<script>` при открытии карточки процесса | {:,} | 0 Б | "
             "только у того, кто открыл карточку; один открыватель платит {:,} Б целиком |".format(total, sb))
    L.append("| УС-1 с shard-разрезом по разделам (вариант на будущее) | {:,} | 0 Б | от {:,} Б (самый лёгкий "
             "раздел) до {:,} Б (самый тяжёлый) за одно открытие |".format(
                total, min(per_section_bytes.values()), max(per_section_bytes.values())))
    L.append("")
    L.append("## Что это значит для второго и третьего слов")
    L.append("")
    L.append("- Второе слово (УС-1) без третьего ничего не меняет посетителю: бандл уже собран, уже сверяется "
             "гейтом (`build_manifest.py:75` `SIDECAR_PREFIX`, `:813` печать `window.{}`, `:393` — разрешённые "
             "имена), но `index.html` его не подключает и `app.js` не читает: {:,} Б на диске, 0 Б в выдаче.".format(
                 glob, sb))
    L.append("- Третье слово (УС-2) — это единственная правка, которая реально отдаёт тела: при обычном теге "
             "первая загрузка тяжелеет на {:.1f} % ({:,} → {:,} Б), при отложенном — остаётся {:,} Б и платит "
             "только открыватель карточки процесса.".format(
                 100.0 * sb / total, total, total + sb, total))
    L.append("- Прецедента динамической вставки в коде нет ({} вхождений `createElement(\"script\")`), поэтому "
             "УС-2 просит proof-of-concept на одной статье, а не переписывание загрузки.".format(
                 refs["createElementScript"]))
    L.append("- Цена одного тела: медиана {:,} Б против {:,} Б целиком — отложенная загрузка экономит ровно "
             "столько, сколько карточек процесса посетитель не открыл.".format(int(med), sb))
    nonmd = [k for k in payload if not k.endswith(".md")]
    L.append("- Состав бандла по типам: ключей {}, из них `.md` {}, без расширения markdown {} — {}".format(
        len(payload), sum(1 for k in payload if k.endswith(".md")), len(nonmd),
        ", ".join("`{}` ({:,} Б тела)".format(k, len((payload[k].get("body") or "").encode("utf-8")))
                  for k in nonmd) or "нет"))
    L.append("- Отдельная позиция: не-md-ключ — не статья, а исходник скрипта; при допуске УС-1 решение по нему "
             "принимается явно (он уезжает в выдачу вместе со всем бандлом), а не молча.")
    text_md = "\n".join(L) + "\n"
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "q23-sidecar-lazy-digest-2026-12-14.md"), "w", encoding="utf-8", newline="\n").write(text_md)
    json.dump({"total": total, "inline": inline, "scripts": rows, "sidecarBytes": sb,
               "bodies": len(bodies), "medianBody": int(med), "refs": refs,
               "perSectionBytes": per_section_bytes},
              open(os.path.join(OUT, "q23-sidecar-lazy-digest-2026-12-14.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(text_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
