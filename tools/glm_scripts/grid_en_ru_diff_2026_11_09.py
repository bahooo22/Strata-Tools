#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E3 серии K (09.11.2026): сверка разделов 2 и 5 в grid-2026-11-08.md (RU) и .en.md (EN).

Только чтение обоих файлов и запись одного отчёта в glm/2026-11-09_session/. Правки в документы
не вносятся.

Что сравнивается и как:
- границы разделов, подзаголовки (по номеру), число строк и строк таблиц;
- числа: нормализуются разряды и дробная запятая (1 308,9 = 1308.9 = 1,308.9);
- даты: три формы (08.11 в RU, 11-08 и 2026-11-08 в EN) приводятся к ММ-ДД и сравниваются отдельным
  списком, иначе каждая дата даёт ложное расхождение в числах;
- строки таблиц: по числовому отпечатку строки, а не по тексту ячеек, потому что шапка и подписи
  переведены («окно» против «window») и текстовое сравнение выдавало бы перевод за потерю;
- sha-подобные токены из чисел исключены.

Допущение, которое надо помнить: в RU пара двухзначных чисел через точку считается датой, если первое
поле 01-12, а второе 01-31. Замер вида 11.08 в таблицах этого документа не встречается (pp/tg там
либо меньше 10, либо больше 13), но на другом материале это правило надо пересматривать.

Запуск:
  python grid_en_ru_diff_2026_11_09.py            собрать отчёт
  python grid_en_ru_diff_2026_11_09.py --selftest саботаж-контроль на синтетике
"""
import collections
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/measurements")
RU = DOCS / "grid-2026-11-08.md"
EN = DOCS / "grid-2026-11-08.en.md"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session/grid-en-ru-diff.md")
WANTED = ("2", "5")

NUM = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?")
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DASH = re.compile(r"\b(\d{2})-(\d{2})\b")
DOT = re.compile(r"\b(\d{2})\.(\d{2})\b")


def norm_num(tok):
    t = tok.replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    return t


def pull_dates(line):
    """Вырезает даты из строки, возвращает (остаток, список ММ-ДД). Порядок: ISO, дефис, точка."""
    dates = []

    def iso(m):
        dates.append("%s-%s" % (m.group(2), m.group(3)))
        return " "

    def dash(m):
        a, b = m.group(1), m.group(2)
        # диапазон с единицей измерения («12-18 %», «8-15 pp») датой не является
        tail = rest[m.end():]
        if re.match(r"\s*(%|s\b|pp\b|tg\b|tok|GB|MB|MiB)", tail):
            return m.group(0)
        if 1 <= int(a) <= 12 and 1 <= int(b) <= 31:
            dates.append("%s-%s" % (a, b))
            return " "
        return m.group(0)

    def dot(m):
        a, b = m.group(1), m.group(2)
        if 1 <= int(a) <= 12 and 1 <= int(b) <= 31:
            dates.append("%s-%s" % (b, a))
            return " "
        return m.group(0)

    rest = ISO.sub(iso, line)
    rest = DASH.sub(dash, rest)
    rest = DOT.sub(dot, rest)
    return rest, dates


def tokens(line):
    rest, dates = pull_dates(line)
    rest = SHA.sub(" ", rest)
    nums = [norm_num(t) for t in NUM.findall(rest)]
    return nums, dates


def split_sections(text):
    """Раздел = строка '## N. ...' до следующей строки '## ' (подразделы '### N.M' входят внутрь)."""
    lines = text.splitlines()
    starts = []
    for i, line in enumerate(lines):
        m = re.match(r"^##\s+(\d+)\.\s", line)
        if m:
            starts.append((i, m.group(1), line))
    out = {}
    for k, (i, num, title) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = lines[i:end]
        subs, rows, numbers, dates, heads = [], [], [], [], []
        for off, line in enumerate(body):
            ln = i + off + 1
            m = re.match(r"^###\s+(\d+\.\d+)\s*(.*)", line)
            if m:
                subs.append((m.group(1), m.group(2).strip(), ln))
            nums, dts = tokens(line)
            numbers += [(v, ln) for v in nums]
            dates += [(v, ln) for v in dts]
            if line.lstrip().startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if not cells or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    continue
                row_nums, row_dates = [], []
                for c in cells:
                    a, b = tokens(c)
                    row_nums += a
                    row_dates += b
                if not row_nums and not row_dates:
                    heads.append((ln, cells[0]))
                else:
                    rows.append((ln, tuple(row_nums), cells[0]))
        out[num] = {"title": title, "start": i + 1, "end": end, "lines": len(body),
                    "subs": subs, "rows": rows, "heads": heads,
                    "numbers": numbers, "dates": dates}
    return out


def only_left(left, right):
    """Элементы мультимножества left, которых нет в right (по значению, со строкой источника)."""
    rc = collections.Counter(v for v, _ in right)
    seen = collections.Counter()
    out = []
    for v, ln in left:
        seen[v] += 1
        if seen[v] > rc[v]:
            out.append((v, ln))
    return out


def fmt_list(items, limit=200):
    if not items:
        return "- нет\n"
    out = ["- `%s` (строка %d)" % (v, ln) for v, ln in items[:limit]]
    if len(items) > limit:
        out.append("- ... и ещё %d" % (len(items) - limit))
    return "\n".join(out) + "\n"


def build_report(ru_text, en_text):
    ru, en = split_sections(ru_text), split_sections(en_text)
    p = []
    p.append("# Сверка EN и RU: grid-2026-11-08, разделы 2 и 5\n\n")
    p.append("Мера: `glm/scripts/grid_en_ru_diff_2026_11_09.py`, только чтение; правки в документы не "
             "вносились. Числа нормализованы (разряды, дробная запятая), даты приведены к ММ-ДД и "
             "сравниваются отдельно, строки таблиц - по числовому отпечатку, sha-токены исключены.\n\n")
    p.append("| файл | байт | строк | раздел 2 | раздел 5 |\n|---|---:|---:|---|---|\n")
    for name, path, text, sec in (("RU", RU, ru_text, ru), ("EN", EN, en_text, en)):
        cells = []
        for num in WANTED:
            s = sec.get(num)
            cells.append("строки %d-%d (%d)" % (s["start"], s["end"], s["lines"]) if s else "РАЗДЕЛА НЕТ")
        p.append("| %s `%s` | %d | %d | %s | %s |\n" % (
            name, path.name, len(text.encode("utf-8")), len(text.splitlines()), cells[0], cells[1]))
    p.append("\n")
    for num in WANTED:
        r, e = ru.get(num), en.get(num)
        p.append("## Раздел %s\n\n" % num)
        if r is None or e is None:
            p.append("Раздел отсутствует в одном из файлов: RU=%s, EN=%s. Сравнение невозможно.\n\n"
                     % (r is not None, e is not None))
            continue
        p.append("| мера | RU | EN |\n|---|---:|---:|\n")
        for label, key in (("строк в разделе", "lines"), ("подзаголовков", "subs"),
                           ("строк таблиц с числами", "rows"), ("шапок таблиц", "heads"),
                           ("числовых токенов", "numbers"), ("дат", "dates")):
            rv = r[key] if key == "lines" else len(r[key])
            ev = e[key] if key == "lines" else len(e[key])
            p.append("| %s | %d | %d |\n" % (label, rv, ev))
        p.append("\n### Подзаголовки\n\n| номер | RU (строка) | EN (строка) |\n|---|---|---|\n")
        rsubs = {s[0]: s for s in r["subs"]}
        esubs = {s[0]: s for s in e["subs"]}
        for key in sorted(set(rsubs) | set(esubs), key=lambda x: [int(q) for q in x.split(".")]):
            a, b = rsubs.get(key), esubs.get(key)
            p.append("| %s | %s | %s |\n" % (
                key, "%s (%d)" % (a[1], a[2]) if a else "НЕТ",
                "%s (%d)" % (b[1], b[2]) if b else "НЕТ"))
        p.append("\n### Строки таблиц по числовому отпечатку\n\n")
        rk = [("|".join(v), ln) for ln, v, _ in r["rows"]]
        ek = [("|".join(v), ln) for ln, v, _ in e["rows"]]
        p.append("Отпечаток есть только в RU (числа строки, строка RU):\n\n")
        p.append(fmt_list(only_left(rk, ek)))
        p.append("\nОтпечаток есть только в EN (числа строки, строка EN):\n\n")
        p.append(fmt_list(only_left(ek, rk)))
        p.append("\n### Числа\n\n")
        for label, left, right, mine, other in (
                ("Только в RU", r["numbers"], e["numbers"], r, e),
                ("Только в EN", e["numbers"], r["numbers"], e, r)):
            p.append("%s: значение, строка-источник и все вхождения этого значения в обоих файлах "
                     "(так потеря отличается от разного числа повторов):\n\n" % label)
            items = only_left(left, right)
            if not items:
                p.append("- нет\n")
            for v, ln in items[:40]:
                ml = [str(x[1]) for x in mine["numbers"] if x[0] == v]
                ol = [str(x[1]) for x in other["numbers"] if x[0] == v]
                p.append("- `%s` (строка %d): здесь [%s], в парном файле [%s]\n" % (
                    v, ln, ", ".join(ml), ", ".join(ol) or "нет"))
            if len(items) > 40:
                p.append("- ... и ещё %d\n" % (len(items) - 40))
            p.append("\n")
        p.append("\n### Даты (ММ-ДД)\n\n")
        p.append("Только в RU:\n\n")
        p.append(fmt_list(only_left(r["dates"], e["dates"])))
        p.append("\nТолько в EN:\n\n")
        p.append(fmt_list(only_left(e["dates"], r["dates"])))
        p.append("\n")
    p.append("## Содержательная интерпретация\n\n")
    p.append("Этот раздел заполняется вручную после чтения пар строк. ВНИМАНИЕ: повторный прогон "
             "скрипта перезаписывает файл целиком и стирает ручную часть - перед пересборкой сохранить "
             "её отдельно.\n")
    return "".join(p)


def selftest():
    failures, checks = [], []

    def expect(cond, label):
        checks.append(label)
        if not cond:
            failures.append(label)

    expect(pull_dates("вечер 08.11 и 2026-11-08 и 11-08")[1] == ["11-08", "11-08", "11-08"],
           "три формы даты дают один ММ-ДД")
    expect(pull_dates("tg 21.02 и pp 1308.9")[1] == [], "замеры не должны приниматься за даты")
    expect(pull_dates("slower by 12-18 % and 8-15 pp")[1] == [], "диапазон с единицей - не дата")
    expect(pull_dates("heretic 64k, 11-08 (ncmoe 32)")[1] == ["11-08"], "дата в подписи строки таблицы")
    expect(norm_num("1 308,9") == "1308.9" and norm_num("64,641") == "64641",
           "нормализация разрядов и дробной запятой")
    expect(tokens("1,308.9")[0] == ["1308.9"],
           "EN-форма запятая-разряд + точка-дробь обязана быть одним токеном")
    ru = ("## 2. заголовок\n### 2.0 под\n| окно | pp |\n| --- | ---: |\n| 96k | 1 308,9 |\n"
          "вечер 08.11\n## 3. хвост\n")
    en = ("## 2. heading\n### 2.0 sub\n| window | pp |\n| --- | ---: |\n| 96k | 1,308.9 |\n"
          "evening 2026-11-08\n## 3. tail\n")
    a, b = split_sections(ru), split_sections(en)
    expect(set(a) == {"2", "3"} and a["2"]["lines"] == 6, "границы раздела")
    expect(not only_left(a["2"]["numbers"], b["2"]["numbers"]), "перевод шапки и формата числа не потеря")
    expect(not only_left(a["2"]["dates"], b["2"]["dates"]), "дата 08.11 равна 2026-11-08")
    expect([h[1] for h in a["2"]["heads"]] == ["окно"] and not a["2"]["rows"][0][1] == (),
           "шапка отделена от строки с числами")
    en2 = en.replace("1,308.9", "999.9")
    expect(bool(only_left(a["2"]["numbers"], split_sections(en2)["2"]["numbers"])),
           "саботаж числа обязан дать расхождение")
    en3 = en.replace("2026-11-08", "2026-11-05")
    expect(bool(only_left(a["2"]["dates"], split_sections(en3)["2"]["dates"])),
           "саботаж даты обязан дать расхождение в датах")
    rep = build_report(ru, en.replace("### 2.0 sub\n", ""))
    expect("НЕТ" in rep, "пропавший подзаголовок помечен НЕТ")
    print("selftest: проверок %d, провалов %d" % (len(checks), len(failures)))
    for f in failures:
        print("  ПРОВАЛ: %s" % f)
    return 1 if failures else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    ru_text = RU.read_text(encoding="utf-8", errors="replace")
    en_text = EN.read_text(encoding="utf-8", errors="replace")
    report = build_report(ru_text, en_text)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(report, encoding="utf-8", newline="\n")
    print("записан %s (%d байт, %d строк)" % (OUT, len(report.encode("utf-8")),
                                             len(report.splitlines())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
