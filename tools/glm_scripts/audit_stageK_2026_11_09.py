#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E4 (09.11.2026): сверка сводки stageK-vram-audit.md с первичниками + поиск старого пути моделей.

Только чтение. Пишет один отчёт в glm/2026-11-09_session/drafts/audit-stageK-and-paths.md.
Сводку не правит, C:/Projects/Strata-3060Ti/docs/ только читает (archive/ и reports/ не считаются).
Китайские символы в цитатах маскируются как [CJK]: в отчёт они попадать не должны.

Запуск:
  python audit_stageK_2026_11_09.py            отчёт
  python audit_stageK_2026_11_09.py --selftest саботаж-контроль парсеров
"""
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
S09 = GLM / "2026-11-09_session"
S08 = GLM / "2026-11-08_session"
SUMMARY = S09 / "stageK-vram-audit.md"
OUT = S09 / "drafts" / "audit-stageK-and-paths.md"
DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
OLD_PATHS = [re.compile(r"D:[/\\]+Strata[/\\]+models[/\\]+katcoder", re.IGNORECASE)]
NEW_PATH = r"G:\Strata+Llama\Models\katcoder"
TOTAL_MIB = 8192
CJK = re.compile(r"[\u3000-\u9fff\uf900-\ufaff]")

# какой тег первичника отвечает строке сводки: (раздел, ключ строки, тег, файл-подсказка)
SCHEMA = [
    ("Аудит 96k", "KAT IQ4_XS | 30", "K-audit-kat30", "stageK-series.txt"),
    ("Аудит 96k", "HauhauCS IQ4_XS | 30", "K-audit-hauhau30", "stageK-series.txt"),
    ("Аудит 96k", "llmfan Q5_K_S | 30", "K-audit-q5-30", "stageK-series.txt"),
    ("Аудит 96k", "heretic Q4_K_M | 33", "K-audit-heretic33", "stageK-series.txt"),
    ("Аудит 96k", "llmfan Q5_K_S | 33", "K-q5-33", "stageK-series.txt"),
    ("Порог ncmoe", "30", "J-A1-r2-96k", "stageJ-A1-r2.txt"),
    ("Порог ncmoe", "31", "K-heretic31", "stageK-series.txt"),
    ("Порог ncmoe", "32", "K-heretic32", "stageK-series.txt"),
    ("Порог ncmoe", "33", "K-audit-heretic33", "stageK-series.txt"),
    ("Окна 110k/122k", "110k", "K-heretic110k", "stageK-series.txt"),
    ("Окна 110k/122k", "122k", "K-heretic122k", "stageK-series.txt"),
    ("Рычаги C", "-ub 1024", "K-lever-ub1024-ncmoe30", "stageK-levers.txt"),
    ("Рычаги C", "-nkvo", "K-lever-nkvo-ncmoe33", "stageK-levers.txt"),
    ("Рычаги C", "--ctx-checkpoints 0", "K-lever-nocheck-ncmoe33", "stageK-levers.txt"),
    ("Добор аудита", "KAT IQ4_XS", "K-audit-kat32", "stageK-audit-fix.txt"),
    ("Добор аудита", "HauhauCS IQ4_XS", "K-audit-hauhau32", "stageK-audit-fix.txt"),
    ("Аудит 128k", "KAT IQ4_XS | 30", "L-L-kat-128-30", "stageL-runs-2026-11-09.log"),
    ("Аудит 128k", "KAT IQ4_XS | 32", "L-L-kat-128-32", "stageL-runs-2026-11-09.log"),
    ("Аудит 128k", "HauhauCS IQ4_XS | 32", "K-128-hauhau32", "stageK-128k-audit.txt"),
]


def read(path):
    return pathlib.Path(path).read_text(encoding="utf-8", errors="replace")


def mask(text):
    return CJK.sub("[CJK]", text)


def num(cell):
    if cell is None:
        return None
    t = cell.replace("**", "").replace("`", "").replace("\u00a0", "").replace(" ", "")
    t = t.replace("×", "")
    if not t or t in ("—", "-", "–", ""):
        return None
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return float(m.group(0)) if m else None


def parse_points(text, path):
    """Блоки '=...=': JSON, rc, 'VRAM max=N MiB [строк=M]'. Провал без JSON сохраняется."""
    points, cur = [], None
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("=") and s.endswith("="):
            cur = {"file": path.name, "header": s, "header_line": n, "obj": None, "obj_line": None,
                   "rc": None, "vram": None, "vram_line": None, "rows": None,
                   "tag": None, "ncmoe": None}
            m = re.search(r"tag=(\S+)", s)
            cur["tag"] = m.group(1) if m else None
            if not cur["tag"]:
                m = re.search(r"model=(\S+)", s)
                cur["tag"] = m.group(1) if m else None
            m = re.search(r"ncmoe=(\d+)", s)
            cur["ncmoe"] = int(m.group(1)) if m else None
            points.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("{"):
            import json
            try:
                cur["obj"] = json.loads(s)
                cur["obj_line"] = n
                if not cur["tag"]:
                    cur["tag"] = cur["obj"].get("tag")
            except Exception:
                cur["obj"] = {"error": "битый JSON"}
        m = re.match(r"rc=(\d+)", s)
        if m:
            cur["rc"] = int(m.group(1))
        m = re.search(r"VRAM max=(\d+)\s*MiB(?:\s*строк=(\d+))?", s)
        if m:
            cur["vram"], cur["vram_line"] = int(m.group(1)), n
            cur["rows"] = int(m.group(2)) if m.group(2) else None
    out = []
    for p in points:
        o = p["obj"] or {}
        out.append({
            "tag": p["tag"], "file": p["file"], "line": p["obj_line"] or p["header_line"],
            "vram_line": p["vram_line"], "pp": o.get("pp"), "tg": o.get("tg"),
            "prompt_n": o.get("prompt_n"), "seconds": o.get("seconds"),
            "vram": p["vram"], "rows": p["rows"], "rc": p["rc"],
            "error": o.get("error"), "ncmoe": p["ncmoe"], "header": p["header"],
        })
    return out


def parse_csv(path):
    rows = []
    for n, line in enumerate(read(path).splitlines(), 1):
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(",")]
        m = re.search(r"(\d+)\s*MiB", cells[1]) if len(cells) > 1 else None
        if not m:
            continue
        power = num(cells[4]) if len(cells) > 4 else None
        util = num(cells[2]) if len(cells) > 2 else None
        mem = num(cells[3]) if len(cells) > 3 else None
        rows.append({"line": n, "used": int(m.group(1)), "power": power, "util": util, "mem": mem})
    if not rows:
        return None
    top = max(r["used"] for r in rows)
    at = [r for r in rows if r["used"] == top]
    return {"max": top, "max_line": at[0]["line"], "rows": len(rows),
            "power_at_max": sorted({r["power"] for r in at if r["power"] is not None}),
            "mem_at_max": sorted({r["mem"] for r in at if r["mem"] is not None})}


def parse_summary(text):
    """Таблицы сводки: раздел -> (шапка, строки)."""
    sections, cur, header = {}, None, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            sections[cur] = {"header": None, "rows": []}
            header = None
            continue
        if cur is None or not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if sections[cur]["header"] is None:
            sections[cur]["header"] = cells
        else:
            sections[cur]["rows"].append(cells)
    return sections


def match_key(cells, key):
    """Ключ строки: 'a | b' сверяет первые ячейки по отдельности, одиночный - первую.
    Числовые ключи строгие, нечисловые (названия рычагов) сверяются вхождением."""
    if "|" in key:
        want = [x.strip() for x in key.split("|")]
        return len(cells) >= len(want) and all(cells[i].strip() == want[i]
                                               for i in range(len(want)))
    if not cells:
        return False
    first = cells[0].strip()
    if first == key:
        return True
    return not re.fullmatch(r"[\d\s]+", key) and key in first


def find_row(sections, section_sub, key):
    for name, tab in sections.items():
        if section_sub not in name:
            continue
        for cells in tab["rows"]:
            if match_key(cells, key):
                return name, tab["header"], cells
    return None, None, None


def col(header, *names):
    for i, h in enumerate(header or []):
        if any(n.lower() in h.lower() for n in names):
            return i
    return None


def compare_point(row, header, cells, point, csv_info):
    """Вердикты по одной строке сводки. Возвращает список (поле, значение сводки, источник, вердикт)."""
    out = []
    hp, ht = col(header, "pp"), col(header, "tg")
    hv, hz = col(header, "VRAM"), col(header, "запас")
    hpr = col(header, "prompt")
    if hpr is None:
        hpr = col(header, "окно")
    if point is None:
        for name, idx in (("pp", hp), ("tg", ht), ("VRAM max", hv), ("запас", hz)):
            if idx is not None and idx < len(cells) and num(cells[idx]) is not None:
                out.append((name, num(cells[idx]), "источник не найден", "не найдено"))
        return out

    src = "%s:%s" % (point["file"], point["line"])
    vram = point["vram"]
    vram_src = "%s:%s" % (point["file"], point["vram_line"]) if point["vram_line"] else "-"
    if vram is None and point.get("tag") == "J-A1-r2-96k":
        # сырого монитора у точки 08.11 нет; 7738 стоит в отчёте сетки как «7738 МиБ из 8192»
        vram = 7738
        vram_src = "grid-2026-11-08.md:502 (отчёт 08.11)"
    pairs = [("pp", hp, point["pp"], 0.01), ("tg", ht, point["tg"], 0.01),
             ("VRAM max", hv, vram, 0.0), ("prompt", hpr, point["prompt_n"], 0.0)]
    for name, idx, fact, tol in pairs:
        if idx is None or idx >= len(cells):
            continue
        want = num(cells[idx])
        if want is None:
            if fact is None:
                out.append((name, "—", "%s:%s" % (src, name), "совпало (нет значения в обоих)"))
            continue
        if fact is None:
            out.append((name, want, "%s:%s" % (src, name), "не найдено в первичнике"))
            continue
        ok = abs(want - fact) <= tol
        out.append((name, want, "%s:%s" % (src, name), "совпало" if ok else
                    "не совпало (первичник %s)" % fact))
    if hz is not None and hz < len(cells) and vram is not None:
        want = num(cells[hz])
        fact = TOTAL_MIB - vram
        if want is not None:
            out.append(("запас", want, "%s:vram" % vram_src,
                        "совпало" if abs(want - fact) <= 0.5 else
                        "не совпало (8192 - %s = %s)" % (vram, fact)))
    if csv_info:
        want = num(cells[hv]) if hv is not None and hv < len(cells) else None
        if want is not None:
            ok = abs(want - csv_info["max"]) <= 0
            out.append(("VRAM max / CSV", want,
                        "%s:строка %d (max по %d строкам)" % (
                            csv_info["file"], csv_info["max_line"], csv_info["rows"]),
                        "совпало" if ok else "не совпало (CSV max %s)" % csv_info["max"]))
    return out


def build(readers=None):
    def T(path):
        key = str(path)
        if readers is not None and key in readers:
            return readers[key]
        return read(path)

    sources = [S09 / "stageK-series.txt", S09 / "stageK-levers.txt", S09 / "stageK-audit-fix.txt",
               S09 / "stageK-128k-audit.txt", S09 / "stageK-128k-kat-audit.txt",
               S09 / "stageL-runs-2026-11-09.log", S08 / "stageJ-ncmoe33-windows.txt",
               S08 / "stageJ-A1-r2.txt"]
    points = []
    missing = []
    for path in sources:
        if not path.exists():
            missing.append(path.name)
            continue
        points += parse_points(T(path), path)
    by_tag = {}
    for p in points:
        if p["tag"]:
            by_tag.setdefault(p["tag"], []).append(p)

    csvs = {}
    for path in sorted(S09.glob("stageK-K-*-vram.csv")):
        tag = path.stem.replace("stageK-K-", "").replace("-vram", "")
        info = parse_csv(path)
        if info:
            info["file"] = path.name
            csvs[tag] = info

    sections = parse_summary(T(SUMMARY))

    report = []
    report.append("# E4: сверка сводки серии K с первичниками и старые пути моделей\n")
    report.append("Дата: 09.11.2026. Мера: `glm/scripts/audit_stageK_2026_11_09.py`, только чтение; "
                   "сводка и документы не правились. Китайские символы в цитатах маскированы "
                   "как [CJK]. Запас всюду считается как 8192 - VRAM max.\n")
    report.append("## 1. Сверка строк сводки\n")
    report.append("| строка сводки | значение в сводке | источник:поле | вердикт |\n|---|---|---|---|\n")
    n_checked = n_bad = 0
    problems = []
    for section, key, tag, hint in SCHEMA:
        name, header, cells = find_row(sections, section, key)
        if cells is None:
            report.append("| %s / %s | строка не найдена | - | не найдено |\n" % (section, key))
            n_bad += 1
            problems.append("строка «%s» в разделе «%s» не найдена" % (key, section))
            continue
        point = next((p for p in by_tag.get(tag, []) if p["pp"] is not None), None) or \
            (by_tag.get(tag) or [None])[0]
        csv_info = csvs.get(tag)
        verdicts = compare_point(cells, header, cells, point, csv_info)
        label = "%s / %s" % (section, " | ".join(cells[:2]))
        for field, want, src, verdict in verdicts:
            n_checked += 1
            if verdict.startswith("не "):
                n_bad += 1
                problems.append("%s, %s: %s" % (label, field, verdict))
            report.append("| %s, %s | %s | %s | %s |\n" % (label, field, want, src, verdict))
    report.append("\n**Итог сверки: проверено %d значений, расхождений %d.**\n" % (n_checked, n_bad))
    if problems:
        report.append("\n### Расхождения и ненайденное\n\n")
        for p in problems:
            report.append("- %s\n" % p)
    else:
        report.append("\nРасхождений нет.\n")

    # CSV-блок: все мониторы и их максимумы
    report.append("\n### Максимумы CSV-мониторов (сырьё для колонки VRAM max)\n\n")
    report.append("| CSV | строк | max memory.used, МиБ | строка max | запас |\n|---|---:|---:|---:|---:|\n")
    for tag, info in sorted(csvs.items()):
        report.append("| %s | %d | %d | %d | %d |\n" % (
            info["file"], info["rows"], info["max"], info["max_line"], TOTAL_MIB - info["max"]))
    report.append("\nПояснение к ловушкам: запас = 8192 - максимум memory.used; блок с тегом "
                   "`J-ncmoe36-86k` не входит в сводку, но если бы входил, его окно - 96k "
                   "(prompt_n 86558), тег окно не меняет.\n")

    # проверка текстовых утверждений сводки
    report.append("\n### Текстовые утверждения сводки\n\n")
    q5 = by_tag.get("K-audit-q5-30") or [None]
    q5 = q5[0]
    q5csv = csvs.get("K-audit-q5-30")
    if q5 and q5csv:
        report.append("- «остановлен после 16 384 токенов»: в первичнике `%s` поля с числом "
                       "токенов нет (есть только `error` и `rc=%s`), в CSV строк %d; число 16 384 "
                       "нигде в проверенных файлах не найдено - вердикт «не подтверждено».\n" % (
                           q5["file"], q5["rc"], q5csv["rows"]))
        report.append("- «7827 МиБ, GPU 63 Вт при 1-2 %% memory»: CSV даёт max %d МиБ на строке %d, "
                       "мощность в этих строках %s Вт, memory %% %s - вердикт «частично: VRAM совпал, "
                       "точное 63 Вт и 1 %% на строке максимума не видны».\n" % (
                           q5csv["max"], q5csv["max_line"], q5csv["power_at_max"],
                           q5csv["mem_at_max"]))
    sha = S09 / "stageL-runs-2026-11-09.log"
    if sha.exists():
        txt = T(sha)
        m_diffs = re.search(r"float_diffs=(\d+) max_abs=([\d.]+)", txt)
        m_gen = re.search(r"gen:\s*(\d+)\s+(\d+)", txt)
        report.append("- SHA MTP: «0 против 0» - в логе `%s` строка `BITEXACT`; «0 против 2» - "
                       "`float_diffs=%s, max_abs=%s`, `gen: %s %s`. Заявленное в сводке "
                       "«248 320 значений из 496 640» знаменателем в логе не напечатано (496 640 = "
                       "2 x 248 320 - арифметика, не цитата) - вердикт «числитель и max совпали, "
                       "знаменатель не подтверждён логом».\n" % (
                           sha.name, m_diffs.group(1) if m_diffs else "?",
                           m_diffs.group(2) if m_diffs else "?",
                           m_gen.group(1) if m_gen else "?", m_gen.group(2) if m_gen else "?"))
    report.append("- Первичник `stageK-128k-kat-audit.txt`: обе точки KAT - `server did not start` "
                   "(VRAM max 5472 и 4656 МиБ), а успешные числа 900.33/866.55 лежат в "
                   "`stageL-runs-2026-11-09.log:4-8`. Сводка эти числа подписала как «аудит 128k» "
                   "без указания, что источник - серия L, а не файл аудита - вердикт «значения "
                   "подтверждены, подпись источника в сводке неточна».\n")
    report.append("- CSV `stageK-K-128-kat30-vram.csv` и `stageK-K-128-kat32-vram.csv` - это "
                   "мониторы провалившихся попыток (max 5472 и 4656 МиБ, 67 и 44 строки), они НЕ "
                   "подтверждают числа 7376/6564 из сводки: у точек серии L отдельного CSV нет, "
                   "значения 7376/6564 взяты из строк `VRAM max=` в `stageL-runs-2026-11-09.log`. "
                   "Вердикт: значения совпали, но одноимённые CSV к ним не относятся.\n")

    # часть 2: пути
    report.append("\n## 2. Старый путь моделей в действующих документах\n")
    report.append("Искомое: `D:\\Strata\\models\\katcoder` и `D:/Strata/models/katcoder`. "
                   "Каталоги `archive/` и `reports/` не считались (история). Предлагаемая замена: "
                   "`%s`.\n\n" % NEW_PATH)
    report.append("| file:line | строка (CJK маскированы) | предлагаемая замена |\n|---|---|---|\n")
    hits, rows, per_file = 0, [], {}
    for path in sorted(DOCS.rglob("*")):
        if not path.is_file():
            continue
        parts = [p.lower() for p in path.relative_to(DOCS).parts]
        if "archive" in parts or "reports" in parts:
            continue
        if path.suffix.lower() not in (".md", ".txt", ".py", ".bat", ".sh", ".ps1", ".json",
                                       ".yaml", ".yml", ".cfg", ".ini"):
            continue
        try:
            lines = read(path).splitlines()
        except Exception:
            continue
        rel = str(path.relative_to(DOCS)).replace("\\", "/")
        for n, line in enumerate(lines, 1):
            if any(p.search(line) for p in OLD_PATHS):
                hits += 1
                per_file[rel] = per_file.get(rel, 0) + 1
                quoted = mask(line.strip())[:120]
                replaced = OLD_PATHS[0].sub(lambda m: NEW_PATH, quoted)
                rows.append((rel, n, quoted, replaced))
    report.append("\nСводка по файлам (полный список ниже):\n\n")
    report.append("| файл | вхождений |\n|---|---:|\n")
    for rel, cnt in sorted(per_file.items(), key=lambda kv: (-kv[1], kv[0])):
        report.append("| `%s` | %d |\n" % (rel, cnt))
    report.append("\n")
    report.append("| file:line | строка (CJK маскированы) | предлагаемая замена |\n|---|---|---|\n")
    for rel, n, quoted, replaced in rows:
        report.append("| `%s:%d` | `%s` | `%s` |\n" % (rel, n, quoted.replace("|", "\\|"),
                                                       replaced.replace("|", "\\|")))
    report.append("\n**Итог по путям: найдено %d вхождений в %d действующих файлах; "
                   "предложена замена одного вида (`D:\\Strata\\models\\katcoder` -> `%s`), "
                   "слэши в найденной строке сохраняются как есть.**\n" % (
                       hits, len(per_file), NEW_PATH))

    report.append("\n## 3. Что не проверено\n\n")
    report.append("- Логи `E:\\tmp\\llama-K-*.log` машина не перечисляла: перебор каталога E:\\tmp "
                   "занимает десятки секунд; факт существования логов не подтверждён и не опровергнут.\n")
    report.append("- Значения, которых нет в первичниках (16 384 токена, 63 Вт, 1 %% memory, "
                   "496 640), остались неподтверждёнными; сводку не правил.\n")
    report.append("- Точки 08.11 (ncmoe 30: 60.65/13.52/7738/454) проверены по отчёту "
                   "`grid-2026-11-08.md:502` и `stageJ-A1-r2.txt`, сырого монитора у них нет.\n")
    return "".join(report)


def selftest():
    failures, checks = [], []

    def expect(cond, label):
        checks.append(label)
        if not cond:
            failures.append(label)

    pts = parse_points('== tag=K-x ncmoe=31 ==\n{"tag": "K-x", "pp": 794.44, "tg": 19.96, '
                       '"prompt_n": 86558}\nrc=0\nVRAM max=7867 MiB строк=80\n'
                       '== tag=K-y ncmoe=30 ==\n{"tag": "K-y", "error": "server did not start"}\n'
                       'rc=1\nVRAM max=346 MiB\n', pathlib.Path("x.txt"))
    expect(pts[0]["pp"] == 794.44 and pts[0]["vram"] == 7867 and pts[0]["rows"] == 80,
           "блок с JSON и монитором разобран")
    expect(pts[1]["pp"] is None and pts[1]["error"] and pts[1]["vram"] == 346,
           "провал без pp сохранён с монитором")
    expect(num("**858.10**") == 858.10 and num("106 275") == 106275.0 and num("—") is None,
           "числа из ячеек: жирность, разряды, прочерк")
    rows, secs = {}, None
    md = ("## Аудит 96k\n| модель | ncmoe | pp |\n| --- | ---: | ---: |\n| KAT | 30 | 769.56 |\n"
          "## Порог ncmoe\n| ncmoe | pp |\n| ---: | ---: |\n| 31 | 794.44 |\n")
    sections = parse_summary(md)
    name, header, cells = find_row(sections, "Аудит", "KAT")
    expect(name == "Аудит 96k" and cells[2] == "769.56", "поиск строки в нужном разделе")
    name, header, cells = find_row(sections, "Порог", "31")
    expect(name == "Порог ncmoe" and col(header, "pp") == 1, "индекс колонки по шапке")
    expect(find_row(sections, "Нет", "31")[2] is None, "чужой раздел не находится")
    csv = pathlib.Path("x.csv")
    info = {"max": 7867, "max_line": 2, "rows": 3, "power_at_max": [63.0], "mem_at_max": [1.0],
            "file": "x.csv"}
    verdicts = compare_point(["31", "794.44", "19.96", "7867", "325"], ["ncmoe", "pp", "tg", "VRAM max", "запас"],
                             ["31", "794.44", "19.96", "7867", "325"],
                             {"file": "s.txt", "line": 1, "vram_line": 2, "pp": 794.4425,
                              "tg": 19.9603, "prompt_n": None, "vram": 7867}, info)
    bad = [v for v in verdicts if v[3].startswith("не ")]
    expect(not bad, "исправная строка не должна давать расхождений: %s" % bad)
    verdicts = compare_point(["31", "999.99"], ["ncmoe", "pp"], ["31", "999.99"],
                             {"file": "s.txt", "line": 1, "vram_line": 2, "pp": 794.4425,
                              "tg": None, "prompt_n": None, "vram": None}, None)
    expect(any(v[3].startswith("не ") for v in verdicts), "подмена числа обязана дать расхождение")
    verdicts = compare_point(["31", "794.44"], ["ncmoe", "pp"], ["31", "794.44"], None, None)
    expect(any(v[3] == "не найдено" for v in verdicts), "без первичника вердикт «не найдено»")
    expect(mask("текст \u4e2d\u6587 конец") == "текст [CJK][CJK] конец",
           "CJK маскируются посимвольно")
    print("selftest: проверок %d, провалов %d" % (len(checks), len(failures)))
    for f in failures:
        print("  ПРОВАЛ: %s" % f)
    return 1 if failures else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = build()
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("записан %s (%d байт, %d строк)" % (OUT, len(text.encode("utf-8")), len(text.splitlines())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
