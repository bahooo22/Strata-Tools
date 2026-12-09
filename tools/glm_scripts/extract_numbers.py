#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Выжимка чисел из замерных и отчётных таблиц docs/ - MVP графического конвейера (план 2.7).

Каждое число несёт источник вида файл:строка, как в chart_data.py. Чего в таблице нет - null,
а не выдуманное значение: единицу, окно и модель автомат выводит из шапки колонки, строки и
подписи/заголовка над таблицей; не вывел - число не публикуется как замер.

«Воспроизведение» графиков из произвольного чата здесь сознательно нет: неструктурированные
числа из переписки дают красивые, но лживые диаграммы.

Запуск:
  python extract_numbers.py                    сводка по корпусу docs/
  python extract_numbers.py --print-md         сводка плюс по каждому документу
  python extract_numbers.py --json ФАЙЛ        все числа с якорями
  python extract_numbers.py --charts ФАЙЛ      series для make_compare_charts / make_progress_charts
  python extract_numbers.py --digest-dir КАТ   выжимка на каждый документ зеркалом его пути + INDEX.md
  python extract_numbers.py --verify ФАЙЛ      перечитать каждый ctx и сверить число
  python extract_numbers.py --selftest         саботаж-контроль парсеров и меры
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
PROJECT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")

MODEL_HEADS = ("модель", "model", "линия", "line", "профиль", "profile", "сборка", "двигатель")
WINDOW_HEADS = ("окно", "window", "ctx", "контекст")
MODEL_WORDS = ("strata", "страта", "llama", "heretic", "кат", "kat", "hauhau", "llmfan",
               "q36", "ud-iq3", "iq4", "q4_k", "q5_k", "сток", "апстрим")


# --------------------------------------------------------------- разбор ячеек

def num(cell):
    """Число из ячейки: жирность, код-обратные-кавычки, пробелы-разделители, дробная запятая."""
    if cell is None:
        return None
    t = cell.replace("**", "").replace("`", "").strip()
    t = t.replace("&#8201;", "").replace(" ", "").replace(" ", "").replace(" ", "")
    if not t or t in ("—", "-", "–", "null", "нет"):
        return None
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return float(m.group(0)) if m else None


def pair(cell):
    """Пара pp/tg в одной ячейке: '1308.9 / 15.3', '962.3 pp / 23.2 tg', '16.7 -> 17.2'."""
    t = (cell or "").replace("**", "").replace("`", "")
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:pp)?\s*/\s*(\d+(?:[.,]\d+)?)", t)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:->|→)\s*(\d+(?:[.,]\d+)?)", t)
    if not m:
        return None, None
    return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))


def window_of(text):
    """Окно из строки: '96k', '96 k', 'окно 128k'. Голые токены (86568) окном не считаем."""
    m = re.search(r"(\d{1,4})\s*[kK]\b", text or "")
    return "%sk" % m.group(1) if m else None


def heading_window(lines, first):
    """Окно из заголовка раздела, если у таблицы нет колонки-окна.

    Сетка рычаг-под-сеткой («## 64k (prompt 53 950)», ниже строки движков) называет окно
    заголовком, а не колонкой: без этого все её pp/tg остаются без окна и в привязку не
    попадают. Берём только ближайший заголовок (# ...) - строки чужой таблицы выше окном быть
    не могут; заголовок с двумя разными окнами («96k и 128k») не трактуем.
    """
    k, steps = first - 1, 0
    while k >= 0 and steps < 12:
        t = lines[k].strip()
        if t:
            steps += 1
            if t.startswith("#"):
                toks = {"%sk" % m for m in re.findall(r"(\d{1,4})\s*[kK]\b", t)}
                return toks.pop() if len(toks) == 1 else None
        k -= 1
    return None


def numeric_cell(cell):
    """Ячейка начинается с числа: '1308.9', '**1308.9**', '+11.6 %', 'x1.43'. Метка с цифрой
    внутри ('UD-IQ3_S', 'ncmoe 33') замером не считается - иначе имя модели даёт ложное pp."""
    t = re.sub(r"^[\s*`~]+", "", cell or "")
    t = re.sub(r"^[+\u00d7\u2212\u2013\u2014~-]+", "", t)
    return bool(re.match(r"^\d", t))


# --------------------------------------------------------------- единицы колонок

def units_of(header):
    """Список единиц колонки по её заголовку; [] - единицу вывести нечем (пушка меры)."""
    h = norm_head(header)
    if not h or any(k in h for k in WINDOW_HEADS):
        return []
    spread = ("разброс" in h) or ("spread" in h)
    prose_pp = re.search(r"prompt processing|обработка промпта|\bprefill\b|прогрев", h)
    prose_tg = re.search(r"text generation|generation|decode|генерация текста|декод", h)
    per_sec = re.search(r"tok/s|toks/s|tokens per second|токенов в секунду|ток/с|\btokens\b|токенов", h)
    pp = re.search(r"\bpp\b|\bpp[,:]", h) or (prose_pp and per_sec)
    tg = re.search(r"\btg\b|\btg[,:]", h) or (prose_tg and per_sec)
    if pp and tg:
        return ["pp-spread", "tg-spread"] if spread else ["pp", "tg"]
    if pp:
        return ["pp-spread" if spread else "pp"]
    if tg:
        return ["tg-spread" if spread else "tg"]
    if variant_head(h):
        return []               # заголовок назван вариантом рычага - метрика не в заголовке
    rules = [
        (r"ttft", "ttft_s"),
        (r"стена|wall", "wall_s"),
        (r"prefill.*мс|prefill.*\bms\b", "prefill_ms"),
        (r"prefill.*сек|prefill.*\bs\b", "prefill_s"),
        (r"(генерация|generation|decode).*мс", "gen_ms"),
        (r"(генерация|generation|decode).*\b\u0441\b", "gen_s"),
        (r"prompt.?tokens|промпт, токенов|токенов в промпте", "prompt_tokens"),
        (r"ncmoe|n.cpu.moe", "ncmoe"),
        (r"vram|миб|gib|размер|size", "vram"),
        (r"%|доля|share", "percent"),
        (r"отношени|ratio|ускор", "ratio"),
        (r"попаданий|hits|число|повторов|repeats|points|записей|строк|файлов|байт", "count"),
    ]
    for pat, unit in rules:
        if re.search(pat, h):
            return [unit]
    return []


LEVER_RE = re.compile(r"ncmoe|n[ ._]?cpu[ ._]?moe|super[ ._]?chunk|\bchunk\b|\bmtp\b|\bab\b"
                      r"|\bub\b|att[ ._]?mb|reserve|\bkv\b|\bfa\b|\bb\s*=|\bn\s*=")


def norm_head(header):
    return (header or "").lower().strip().strip("*` ").replace("&#8201;", " ")


def variant_head(header):
    """Заголовок-вариант рычага: `ncmoe 33 (evening)`, `-ub` 2048, `N=4`.

    Это НЕ колонка значения рычага (`| окно | ncmoe | pp |`, где 33 и есть замер): после
    имени рычага осталось число, значит рычаг зафиксирован в имени колонки, а ячейки несут
    ту же метрику, что и весь остальной документ.
    """
    h = norm_head(header)
    m = LEVER_RE.search(h)
    if not m:
        return False
    return bool(re.search(r"\d", h[m.end():m.end() + 16]))


def slash_pair(cell):
    """Пара метрик через слэш: '92.0 / 24.56', '962.3 pp / 23.2 tg'.

    Форма со стрелкой ('18.7 -> 19.4') здесь отвергается: в рычажных таблицах стрелка значит
    «до/после», то есть одну метрику дважды, а не pp и tg рядом.
    """
    t = (cell or "").replace("**", "").replace("`", "")
    if re.search(r"->|→", t):
        return None, None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:pp)?\s*/\s*(\d+(?:[.,]\d+)?)", t)
    if not m:
        return None, None
    a, b = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
    low = t.lower()
    if "pp" in low and "tg" in low and low.index("pp") > low.index("tg"):
        return b, a
    return a, b


def pair_order(text):
    """Порядок метрик pp/tg по документу: из заголовков колонок, где метрика названа прямо."""
    for head, rows, first in iter_tables(text.splitlines()):
        pos = {}
        for i, h in enumerate(head):
            u = units_of(h)
            if u == ["pp"]:
                pos.setdefault("pp", i)
            elif u == ["tg"]:
                pos.setdefault("tg", i)
            elif u == ["pp", "tg"]:
                return ("pp", "tg")
        if "pp" in pos and "tg" in pos:
            return ("pp", "tg") if pos["pp"] < pos["tg"] else ("tg", "pp")
    return None


# --------------------------------------------------------------- линия строки

# Фасеты линии выводятся только из названных слов: движок, сборка, модель, квант. Ярлык-предложение
# (заголовок с обратными кавычками, длиннее шести слов) меркой label_of отвергается, но слова в нём
# есть, и они настоящие - поэтому принадлежность числа строке считается по фасетам, а не по ярлыку
# и не по значению (подбор по значению подменил бы «какое число к какой линии» гаданием).
ENGINE_PATS = [(r"\bstrata\b|страт\w*", "strata"), (r"\bllama(?:\.cpp)?\b|ллама", "llama"),
               (r"ik_llama", "llama")]
BUILD_PATS = [(r"\bstock\b|сток|\bas shipped\b", "stock"),
              (r"\bfork\b|форк|\bq36\b|super[ _-]?chunk", "fork"),
              (r"\bupstream\b|апстрим", "upstream")]
MODEL_PATS = [(r"\bheretic\b", "heretic"), (r"\bkat\b|\b\u043a\u0430\u0442\b|\bcoder\b", "kat"),
              (r"\bhauhau(?:cs)?\b", "hauhau"), (r"\bllmfan(?:46)?\b", "llmfan"),
              (r"\bud[- ]?iq3\b", "ud")]
# Квант весов - часть имени линии; квант KV-кэша («KV q4_0») именем линии не является, иначе
# колонка типа KV придумала бы серии другой квантовой линии. У IQ-семейства хвост приклеен к
# первей букве («IQ4_XS», «IQ3_S»), у Q-семейства идёт через подчёркивание («Q4_K_M»).
QUANT_PAT = re.compile(r"\b(?<![Kk][Vv][ _])(?:IQ\d_[A-Z]{1,2}"
                       r"|[QUXZ]\d_[KIS](?:_[SML])?|[QUXZ]\d_[01])\b", re.IGNORECASE)


def one_of(pats, text):
    """Первое совпадение, если оно ровно одно: два имени в одной строке текста - это сравнение,
    а не название линии, поэтому фасет остаётся пустым."""
    hits = {v for pat, v in pats if re.search(pat, text)}
    return hits.pop() if len(hits) == 1 else None


def facets_of(text):
    t = (text or "").lower().replace("`", "").replace("**", "")
    quants = {q.upper() for q in QUANT_PAT.findall(t)}
    return {"engine": one_of(ENGINE_PATS, t), "build": one_of(BUILD_PATS, t),
            "model": one_of(MODEL_PATS, t), "quant": quants.pop() if len(quants) == 1 else None}


def merge_facets(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if v:
            out[k] = v
    return out


def line_key(f):
    return "|".join(v for v in (f["engine"], f["build"], f["model"], f["quant"]) if v) or None


HEAD_LINE_RE = re.compile(r"^(?:#{1,6}\s+|\*\*[^*]+\*\*:?)\s*\S")


def facets_from_headings(lines, first):
    """Фасеты из заголовка/выделенной подписи над таблицей - ближайшего, где вообще что-то названо.

    Берутся только структурные строки (заголовок или выделенная метка): из обычного абзаца фасеты
    ловить нельзя, там слово «llama» может стоять в рассуждении про другую линию.
    """
    for t in nearby_text(lines, first):
        if not HEAD_LINE_RE.match(t):
            continue
        f = facets_of(t)
        if any(f.values()):
            return f
    return {"engine": None, "build": None, "model": None, "quant": None}


# --------------------------------------------------------------- разбор таблиц

def split_row(line):
    t = line.strip()
    if t.startswith("|"):
        t = t[1:]
    if t.endswith("|"):
        t = t[:-1]
    return [c.strip() for c in t.split("|")]


def is_table(lines, i):
    """Шапка обязана иметь следующую строку-разделитель: без неё это не таблица замеров."""
    if not lines[i].lstrip().startswith("|") or i + 1 >= len(lines):
        return False
    nxt = lines[i + 1].strip()
    return bool(SEP_RE.match(nxt) and "-" in nxt and "|" in nxt)


def iter_tables(lines):
    """[(шапка, [(номер_строки, ячейки)], индекс_шапки)] вне fenced-блоков."""
    out = []
    fence = 0
    i = 0
    while i < len(lines):
        st = lines[i].lstrip()
        if st.startswith("```") or st.startswith("~~~"):
            fence += 1
            i += 1
            continue
        if fence % 2 == 0 and is_table(lines, i):
            head = split_row(lines[i])
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append((j + 1, split_row(lines[j])))
                j += 1
            out.append((head, rows, i))
            i = j
            continue
        i += 1
    return out


def nearby_text(lines, first, want_unit=False):
    """Подпись/заголовок над таблицей (до 12 непустых строк) - источник единицы, окна и модели."""
    k = first - 1
    steps = 0
    hits = []
    while k >= 0 and steps < 12:
        t = lines[k].strip()
        if t:
            steps += 1
            hits.append(t)
        k -= 1
    if want_unit:
        for t in hits:
            u = units_of(re.sub(r"^#+\s*", "", t))
            if u:
                return u
        return []
    return hits


def label_of(line):
    """Короткая метка из строки контекста - заголовок или выделенный ярлык, но не предложение.

    Проза в поле model означала бы принадлежность числа, которой в документе нет: строка
    «The assumption did not hold: stock llama on CPU gives 318-351 pp...» - это вывод, а не
    название линии. Поэтому фраза отвергается целиком, а не усекается до удобного куска.
    """
    t = (line or "").strip()
    if not t or t.startswith(("<!--", "|", "```", "~~~", "> ", "#<!--")):
        return None
    t = re.sub(r"^#+\s*", "", t)
    t = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", t)
    bold = re.fullmatch(r"\*\*([^*]+)\*\*[:\s]*", t)
    if bold:
        t = bold.group(1).strip()
    elif "**" in t or "`" in t:
        return None                       # акцент или код в середине - это проза с вставкой
    if len(t) > 60 or len(t.split()) > 6:
        return None
    if re.search(r"[.!?…]", t) or ", and " in t.lower() or "«" in t:
        return None                       # предложение, а не ярлык
    low = t.lower()
    if not any(w in low for w in MODEL_WORDS):
        return None
    return t


def model_from_headings(lines, first):
    for t in reversed(nearby_text(lines, first)):
        lab = label_of(t)
        if lab:
            return lab
    return None


def extract_numbers(text, src):
    """[{value, unit, window, model, ctx, raw}] по markdown; ctx - файл:строка строки таблицы."""
    lines = text.splitlines()
    porder = pair_order(text)
    rel = []
    for head, rows, first in iter_tables(lines):
        col_units = [units_of(h) for h in head]
        is_var = [variant_head(h) for h in head]
        wcols = [i for i, h in enumerate(head) if any(k in h.lower() for k in WINDOW_HEADS)]
        mcols = [i for i, h in enumerate(head)
                 if any(k in h.lower().strip("*` ") for k in MODEL_HEADS)]
        table_unit = []
        if not any(col_units):
            table_unit = nearby_text(lines, first, want_unit=True)
        ctx_win = ((window_of(" ".join(nearby_text(lines, first)[:3])) if table_unit else None)
                   or (None if wcols else heading_window(lines, first)))
        ctx_model = model_from_headings(lines, first)
        ctx_line = facets_from_headings(lines, first)
        col_facs = [facets_of(h) for h in head]
        # колонки-метки (модель, линия, профиль, окно) числами не считаются: в fallback-единице
        # всего таблицы они иначе дают ложное число из имени
        label_cols = set(wcols) | set(mcols)
        for lineno, cells in rows:
            win = ctx_win
            model = ctx_model
            # ячейки-метки строки (не числа) называют линию: «| heretic Q4_K_M | ...»
            row_facs = facets_of(" ".join(c for c in cells if c and not numeric_cell(c)))
            for ci in wcols:
                if ci < len(cells) and (w := window_of(cells[ci])):
                    win = w
                    break
            for ci in mcols:
                if ci < len(cells) and re.search(r"[A-Za-z\u0410-\u044f]", cells[ci]):
                    cell = cells[ci].replace("**", "").replace("`", "").strip()
                    # ячейка колонки-метки тоже обязана быть ярлыком: предложение в примечании
                    # не название линии
                    if len(cell) > 72 or len(cell.split()) > 8 or re.search(r"[.!?…]\s|[.!?…]$", cell):
                        break
                    model = cell[:72]
                    break
            for ci, cell in enumerate(cells):
                if ci == 0 and re.fullmatch(r"[\s*]*\d{1,4}\s*[kK]\s*[\s*]*", cell):
                    win = window_of(cell)
                    continue
                # строка может быть шире шапки (битая таблица): колонок без шапки не существует
                col = col_units[ci] if ci < len(col_units) else []
                hcol = head[ci][:40] if ci < len(head) else ""
                line_merged = merge_facets(
                    merge_facets(ctx_line, col_facs[ci] if ci < len(col_facs) else {}), row_facs)
                line_facs = line_key(line_merged)
                var = ci < len(is_var) and is_var[ci] and ci not in label_cols and not col
                units = col or ([] if ci in label_cols else table_unit)
                # окно может быть именем колонки (транспонированная сетка) - только для этой колонки,
                # иначе следующее число получило бы чужое окно; у заголовка-варианта рычага
                # число в имени (40k в «KV 40k q8») окном строки не считается
                win_col = win if var else (
                    (window_of(head[ci]) if ci < len(head) and not col else None) or win)
                if var:
                    a, b = slash_pair(cell)
                    if a is None:
                        # одиночное число в колонке-варианте: метрику вывести нечем, не гадаем
                        continue
                    for u, v in zip(porder or ("pp|tg", "pp|tg"), (a, b)):
                        rel.append({"value": v, "unit": u, "window": win_col, "model": model,
                                    "line": line_facs, "facets": line_merged,
                                    "head": hcol, "ctx": "%s:%d" % (src, lineno),
                                    "raw": cell[:60]})
                    continue
                if not units or not numeric_cell(cell):
                    continue
                if units in (["pp", "tg"], ["pp-spread", "tg-spread"]):
                    a, b = pair(cell)
                    if a is not None:
                        vals = list(zip(units, (a, b)))
                    elif num(cell) is not None:
                        # одна метрика из двух возможных: число сохраняем, но не угадываем,
                        # какая из двух - в графики такая запись не попадает
                        vals = [("pp|tg", num(cell))]
                    else:
                        continue
                else:
                    vals = [(units[0], num(cell))]
                for unit, v in vals:
                    if v is None:
                        continue
                    rel.append({"value": v, "unit": unit, "window": win_col, "model": model,
                                "line": line_facs, "facets": line_merged,
                                "head": hcol, "ctx": "%s:%d" % (src, lineno), "raw": cell[:60]})
    return rel


def count_undetected(text):
    """Сколько таблиц с окнами-колонками остались без выведенной единицы (честный остаток меры)."""
    lines = text.splitlines()
    n = 0
    for head, rows, first in iter_tables(lines):
        if any(units_of(h) for h in head):
            continue
        if any(window_of(h) for h in head) and not nearby_text(lines, first, want_unit=True):
            n += 1
    return n


def count_variant_solo(text):
    """Одиночные числа в колонках-вариантах рычага - честный остаток: метрики не вывести."""
    lines = text.splitlines()
    n = 0
    for head, rows, first in iter_tables(lines):
        labels = {i for i, h in enumerate(head)
                  if any(m in h.lower().strip("*` ") for m in MODEL_HEADS + WINDOW_HEADS)}
        for i, h in enumerate(head):
            if i in labels or not variant_head(h) or units_of(h):
                continue
            for _, cells in rows:
                if i < len(cells) and numeric_cell(cells[i]) and slash_pair(cells[i])[0] is None:
                    n += 1
    return n


# --------------------------------------------------------------- обход корпуса

def read_strict(path):
    raw = path.read_bytes() if hasattr(path, "read_bytes") else path
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("не UTF-8: %s" % exc)


def corpus(docs, limit=None, extra=()):
    """Файлы корпуса. docs/ - витрина; extra - первичники вне неё (harness/reports и т. п.),
    их ctx пишется относительно корня проекта, чтобы якорь оставался одним путём."""
    files = []
    for sub in ("measurements", "reports", "research"):
        files += sorted((docs / sub).glob("*.md"))
    for root, prefix in extra:
        files += [(p, prefix) for p in sorted(pathlib.Path(root).glob("*.md"))]
    if limit:
        files = files[:limit]
    return files


def rel_name(f, docs):
    if isinstance(f, tuple):
        return "%s/%s" % (f[1], pathlib.PurePath(str(f[0])).name)
    return str(f.relative_to(docs)).replace("\\", "/")


def resolve_ctx(src, docs, project):
    p = pathlib.Path(src)
    if p.is_absolute():
        return p
    if src.replace("\\", "/").startswith("harness/"):
        return project / src
    return docs / src


def build(records):
    return sorted(records, key=lambda r: (r["ctx"], r["unit"], r["value"]))


# --------------------------------------------------------------- данные графиков

def median_pair(pairs):
    """Upper median повтором и якорь записи, несущей именно это значение.

    Среднее арифметическое двух разных замеров дало бы число, которого нет ни в одном первичнике,
    поэтому медиана берётся реальным значением, а при равенстве - минимальным якорем (детерминизм).
    Третье поле - число различных значений: больше одного значит, что серия неоднозначна.
    """
    if not pairs:
        return None, None, 0
    vals = sorted({v for v, _ in pairs})
    v = vals[len(vals) // 2]
    return v, min(c for val, c in pairs if val == v), len(vals)


def charts_data(records):
    """series [(линия, окно) -> pp/tg с якорями]. Отбора «какие две серии сравнить» здесь нет -
    он принадлежит графику: числа из данных, подписи из скрипта.

    Ключ серии - фасеты линии (движок/сборка/модель/квант), а не ярлык из заголовка: один и тот же
    замер в двух документах подписан по-разному, и по ярлыку серии не сливаются. Без фасета
    серия остаётся под ярлыком (или «-»), но не под выдуманным именем.
    """
    by = {}
    for r in records:
        if not r["window"]:
            continue
        key = (r.get("line") or r["model"] or "-", r["window"])
        d = by.setdefault(key, {"pp": [], "tg": [], "models": set()})
        if r["model"]:
            d["models"].add(r["model"])
        if r["unit"] in ("pp", "tg"):
            d[r["unit"]].append((r["value"], r["ctx"]))
    series = []
    for (line, win), d in sorted(by.items()):
        pp, pp_ctx, pp_k = median_pair(d["pp"])
        tg, tg_ctx, tg_k = median_pair(d["tg"])
        if pp is None and tg is None:
            continue
        series.append({"line": line, "model": line, "window": win, "pp": pp, "pp_ctx": pp_ctx,
                       "tg": tg, "tg_ctx": tg_ctx,
                       "pp_n": len(d["pp"]), "tg_n": len(d["tg"]),
                       "pp_distinct": pp_k, "tg_distinct": tg_k,
                       "labels": sorted(d["models"])[:4]})
    return {"generated_from": "docs/measurements, docs/reports, docs/research",
            "windows": WINDOWS, "series": series}


def digest_md(relp, recs):
    """Выжимка одного документа: каждое число с единицей, окном, линией и якорем файл:строка.

    Кладётся зеркалом относительных путей в хранилище сеанса, а не в docs/: витрина сканирует
    .md и .json, и 99 производных файлов сдвинули бы её счётчик и бюджет data.js.
    """
    rows = sorted(recs, key=lambda r: (r["ctx"], r["unit"], r["value"]))
    out = ["# Выжимка чисел: %s" % relp, "",
           "Чисел: %d. Источник каждого - колонка `якорь`; пустое окно значит, что автомат его не вывел."
           % len(rows), "",
           "| значение | единица | окно | линия | модель | якорь |",
           "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        out.append("| %s | %s | %s | %s | %s | %s |"
                   % (r["value"], r["unit"], r["window"] or "-", r.get("line") or "-",
                      r["model"] or "-", r["ctx"]))
    return "\n".join(out) + "\n"


def summary(records, undetected, variant_solo=0):
    by_unit = {}
    for r in records:
        by_unit[r["unit"]] = by_unit.get(r["unit"], 0) + 1
    docs = len({r["ctx"].split(":")[0] for r in records})
    lines = ["чисел распознано: %d в %d документах" % (len(records), docs)]
    lines += ["  %-13s %d" % kv for kv in sorted(by_unit.items(), key=lambda kv: (-kv[1], kv[0]))]
    lines.append("  %-13s %d" % ("без окна", sum(1 for r in records if not r["window"])))
    lines.append("таблиц с окнами-колонками без единицы: %d" % undetected)
    if variant_solo:
        lines.append("одиночных ячеек в колонках-вариантах рычага: %d" % variant_solo)
    return "\n".join(lines)


# --------------------------------------------------------------- verify

def verify(path, docs, project=PROJECT):
    p = pathlib.Path(path)
    if not p.exists():
        print("ПРОВАЛ: вход %s не найден - сверка не состоялась" % path)
        return 2
    obj = json.loads(p.read_text(encoding="utf-8"))
    recs = obj["records"] if isinstance(obj, dict) and "records" in obj else obj
    if not recs:
        print("ПРОВАЛ: пустой вход - сверка не состоялась")
        return 1
    cache = {}
    bad = []
    for r in recs:
        src, line = r["ctx"].rsplit(":", 1)
        f = resolve_ctx(src, docs, project)
        if not f.exists():
            bad.append("%s: файл не найден" % r["ctx"])
            continue
        if src not in cache:
            cache[src] = extract_numbers(read_strict(f.read_bytes()), src)
        if not any(x["ctx"] == r["ctx"] and x["unit"] == r["unit"]
                   and abs(x["value"] - r["value"]) < 1e-9 for x in cache[src]):
            bad.append("%s %s %r: числа больше нет в источнике" % (r["ctx"], r["unit"], r["value"]))
    for b in bad[:20]:
        print("  БИТО: %s" % b)
    print("сверено %d, битых %d" % (len(recs), len(bad)))
    return 1 if bad else 0


# --------------------------------------------------------------- selftest

T_OK = ("# Тест\n\n## heretic Q4_K_M, окно 96k\n\n"
        "| окно | prompt_tokens | pp, tok/s | tg, tok/s | TTFT, с |\n"
        "| --- | ---: | ---: | ---: | ---: |\n"
        "| 96k | 86,568 | **1308.9** | **15.3** | 66.0 |\n")
T_NOSEP = "| окно | pp, tok/s |\n| 96k | 1308.9 |\n"
T_FENCED = "```\n| окно | pp, tok/s |\n| --- | --- |\n| 96k | 1308.9 |\n```\n"
T_PAIR = "| окно | Страта pp/tg |\n| --- | --- |\n| 96k | 1504.0 / 18.1 |\n"
T_TRANSPOSED = ("## Мастер-таблица pp по окнам\n\n"
                "| линия | 64k | 96k |\n| --- | ---: | ---: |\n| Strata UD-IQ3_S | 1240.3 | 1099.8 |\n")
T_NOHINT = "| линия | 64k | 96k |\n| --- | ---: | ---: |\n| Strata UD-IQ3_S | 1240.3 | 1099.8 |\n"
T_SPREAD = ("| модель | медиана pp | разброс pp | медиана tg |\n| --- | --- | --- | --- |\n"
            "| heretic Q4_K_M | 1308.9 | 12.4 | 15.3 |\n")
T_WIDE = "| окно | pp, tok/s |\n| --- | --- |\n| 96k | 1308.9 | подпись без числа | 42 |\n"
T_PROSE = ("### 3.1 Prompt processing, tokens per second\n\n"
           "| line | 64k | 96k |\n| --- | ---: | ---: |\n| Strata fork, UD-IQ3_S | 1240.3 | 1099.8 |\n")
T_PROSE_RU = ("### 3.2 Генерация текста, токенов в секунду\n\n"
              "| линия | 64k | 96k |\n| --- | ---: | ---: |\n| Страта форк | 24.2 | 20.1 |\n")
T_BOTH = ("### pp и tg по окнам\n\n| линия | 64k |\n| --- | ---: |\n| Страта форк | 1240.3 |\n")
T_PROSE_MODEL = ("The assumption did not hold: stock llama on CPU gives 318-351 pp and 7.0-7.8 tg,\n"
                 "и heretic тут ни при чём.\n\n"
                 "| окно | pp, tok/s |\n| --- | ---: |\n| 96k | 1308.9 |\n")
T_LEVER_DOC = ("## heretic Q4_K_M, окно 96k\n\n"
               "| окно | prompt_tokens | pp, tok/s | tg, tok/s |\n"
               "| --- | ---: | ---: | ---: |\n| 96k | 86,568 | 1308.9 | 15.3 |\n\n"
               "| window | prompt_tokens | ncmoe 28/30 (morning) | ncmoe 33 (evening) |\n"
               "| ---: | ---: | ---: | ---: |\n"
               "| 128k | 121,777 | 140.9 / 17.79 | **799.3 / 18.87** |\n")
T_LEVER_ARROW = ("## Страта super-chunk\n\n"
                 "| окно | pp, tok/s | tg, tok/s | N=1 → N=4 |\n"
                 "| --- | ---: | ---: | --- |\n"
                 "| 96k | 1308.9 | 15.3 | 18.7 → 19.4 |\n")
T_LEVER_SOLO = ("## Страта super-chunk\n\n"
                "| окно | pp, tok/s | tg, tok/s | N=1 |\n"
                "| --- | ---: | ---: | ---: |\n"
                "| 96k | 1308.9 | 15.3 | 20.4 |\n")
T_FACET_COL = ("| окно | Страта pp / tg | llama pp / tg |\n| --- | ---: | ---: | ---: |\n"
               "| 96k | 1308.9 / 15.3 | 853.3 / 20.3 |\n")
T_FACET_ROW = ("## KAT IQ4_XS в Страте\n\n| модель | pp, tok/s |\n| --- | ---: | ---: |\n"
               "| heretic Q4_K_M | 1308.9 |\n")
T_FACET_PROSE = ("llama heretic Q4_K_M дала вот такие числа, разбираемся ниже.\n\n"
                 "| окно | pp, tok/s |\n| --- | ---: |\n| 96k | 1308.9 |\n")
T_REPEAT = ("## Страта heretic Q4_K_M\n\n| окно | pp, tok/s |\n| --- | ---: |\n"
            "| 96k | 1290.0 |\n| 96k | 1308.9 |\n")
T_HEAD_WINDOW = ("## 64k (prompt 53 950, n=256)\n\n| движок | настройка | pp | tg |\n"
                 "| --- | --- | ---: | ---: |\n| llama HauhauCS | ncmoe 28 | 901.0 | 19.47 |\n")
T_HEAD_TWO_WINDOWS = ("## 96k и 128k: сравнение\n\n| движок | настройка | pp | tg |\n"
                      "| --- | --- | ---: | ---: |\n| llama KAT | `-ub 2048` | 676.7 | 23.02 |\n")


def selftest():
    ok = total = 0

    def check(name, cond, note=""):
        nonlocal ok, total
        total += 1
        print("%s  %s%s" % ("PASS" if cond else "FAIL", name, (" | " + note) if note and not cond else ""))
        ok += 1 if cond else 0

    r = extract_numbers(T_OK, "t.md")
    got = {(x["unit"], x["value"]) for x in r}
    check("обычная таблица: pp, tg, TTFT, prompt_tokens",
          {("pp", 1308.9), ("tg", 15.3), ("ttft_s", 66.0), ("prompt_tokens", 86568.0)} <= got,
          str(sorted(got)))
    check("окно из строки, модель из заголовка",
          all(x["window"] == "96k" for x in r) and any("heretic" in (x["model"] or "").lower() for x in r))
    check("каждое число с якорем файл:строка", all(re.fullmatch(r"t\.md:\d+", x["ctx"]) for x in r))
    check("без строки-разделителя чисел нет", extract_numbers(T_NOSEP, "t.md") == [])
    check("число внутри fenced-блока не замер", extract_numbers(T_FENCED, "t.md") == [])
    pr = extract_numbers(T_PAIR, "t.md")
    check("пара pp/tg в ячейке даёт два числа",
          {x["unit"] for x in pr} == {"pp", "tg"} and {x["value"] for x in pr} == {1504.0, 18.1})
    tr = extract_numbers(T_TRANSPOSED, "t.md")
    check("окна как заголовки колонок плюс подпись над таблицей",
          {x["window"] for x in tr} == {"64k", "96k"} and {x["unit"] for x in tr} == {"pp"}
          and {x["value"] for x in tr} == {1240.3, 1099.8}
          and {(x["value"], x["window"]) for x in tr} == {(1240.3, "64k"), (1099.8, "96k")}
          and all(x["model"] == "Strata UD-IQ3_S" for x in tr), str(tr))
    check("без подсказки единицы число не фабрикуется", extract_numbers(T_NOHINT, "t.md") == [])
    check("undetected-счётчик видит пропущенную таблицу", count_undetected(T_NOHINT) == 1
          and count_undetected(T_TRANSPOSED) == 0)
    sp = {(x["unit"], x["value"]) for x in extract_numbers(T_SPREAD, "t.md")}
    check("медиана и разброс не сливаются в одну единицу",
          {("pp", 1308.9), ("pp-spread", 12.4), ("tg", 15.3)} <= sp, str(sorted(sp)))
    wide = extract_numbers(T_WIDE, "t.md")
    check("строка шире шапки: не падает и лишнее не считает замером",
          {x["value"] for x in wide} == {1308.9}, str(wide))
    pe = extract_numbers(T_PROSE, "t.md")
    check("метрика прозой по-английски: 'Prompt processing, tokens per second' = pp",
          {x["unit"] for x in pe} == {"pp"} and {x["value"] for x in pe} == {1240.3, 1099.8}, str(pe))
    pr = extract_numbers(T_PROSE_RU, "t.md")
    check("метрика прозой по-русски: 'Генерация текста, токенов в секунду' = tg",
          {x["unit"] for x in pr} == {"tg"} and {x["value"] for x in pr} == {24.2, 20.1}, str(pr))
    both = extract_numbers(T_BOTH, "t.md")
    check("подпись с двумя метриками и одиночное число: не угадывается",
          {x["unit"] for x in both} == {"pp|tg"} and charts_data(both)["series"] == [], str(both))
    pm = extract_numbers(T_PROSE_MODEL, "t.md")
    check("вывод прозой над таблицей не становится меткой модели",
          {x["value"] for x in pm} == {1308.9} and all(x["model"] is None for x in pm), str(pm))
    check("правило метки не выродилось в «всегда None»",
          label_of("## heretic Q4_K_M, окно 96k") == "heretic Q4_K_M, окно 96k"
          and label_of(T_PROSE_MODEL.splitlines()[0]) is None
          and label_of("<!-- Архивный перенос: heretic -->") is None
          and label_of("| Strata fork 07.11 | `engine\\build` | main with FA") is None,
          repr(label_of(T_PROSE_MODEL.splitlines()[0])))
    fc = {x["value"]: x["line"] for x in extract_numbers(T_FACET_COL, "t.md")}
    check("движок из заголовка колонки: сравнение в одной строке не сливается в одну линию",
          fc.get(1308.9) == "strata" and fc.get(853.3) == "llama", str(fc))
    fr = extract_numbers(T_FACET_ROW, "t.md")[0]
    check("метка строки важнее заголовка: строка о другой модели не получает её квант",
          fr["line"] == "strata|heretic|Q4_K_M", str(fr))
    fp = extract_numbers(T_FACET_PROSE, "t.md")[0]
    check("обычный абзац над таблицей фасетов не даёт (только заголовок или выделенная метка)",
          fp["line"] is None and fp["model"] is None, str(fp))
    check("фасеты не выдумывают линию там, где назван только рычаг или окно",
          facets_of("ncmoe 33 (evening)")["model"] is None
          and facets_of("окно")["quant"] is None
          and facets_of("**Страта, heretic Q4_K_M**")["model"] == "heretic"
          and facets_of("Stoka llama Q5_K_S")["engine"] == "llama"
          and one_of(ENGINE_PATS, "strata и llama") is None
          and one_of(ENGINE_PATS, "strata") == "strata", str(facets_of("ncmoe 33 (evening)")))
    check("квантовая лексика не пуста и не берёт тип KV за квант весов",
          facets_of("HauhauCS IQ4_XS")["quant"] == "IQ4_XS"
          and facets_of("heretic q4_k_m")["quant"] == "Q4_K_M"
          and facets_of("UD-IQ3_S")["quant"] == "IQ3_S"
          and facets_of("KAT Q5_K_S")["quant"] == "Q5_K_S"
          and facets_of("KV q4_0")["quant"] is None
          and facets_of("HauhauCS IQ4_XS, KV q4_0")["quant"] == "IQ4_XS"
          and facets_of("окно 96k, ncmoe 33")["quant"] is None, str(facets_of("KV q4_0")))
    za = extract_numbers(T_LEVER_DOC, "t.md")
    check("число в рычажной колонке несёт линию из заголовка раздела",
          za and all(x["line"] == "heretic|Q4_K_M" for x in za), str({x["line"] for x in za}))
    rp = extract_numbers(T_REPEAT, "t.md")
    rs = charts_data(rp)["series"]
    check("повторы одной линии и окна: число из данных, настоящий якорь, различие видно отдельным полем",
          len(rs) == 1 and rs[0]["pp"] == 1308.9 and rs[0]["pp_n"] == 2 and rs[0]["pp_distinct"] == 2
          and (rs[0]["pp_ctx"] or "").startswith("t.md:"), str(rs))
    check("median_pair не усредняет в число, которого нет в первичнике, и честно пуст на пустом входе",
          median_pair([]) == (None, None, 0)
          and median_pair([(7.0, "a:1")]) == (7.0, "a:1", 1)
          and median_pair([(1.0, "a:1"), (3.0, "a:2"), (2.0, "a:3")]) == (2.0, "a:3", 3)
          and median_pair([(1.0, "a:9"), (1.0, "a:2")]) == (1.0, "a:2", 1), str(median_pair([])))
    hw = extract_numbers(T_HEAD_WINDOW, "t.md")
    check("окно из заголовка раздела, когда у таблицы нет колонки-окна",
          bool(hw) and all(x["window"] == "64k" for x in hw)
          and {x["unit"] for x in hw} == {"pp", "tg"}
          and hw[0]["line"] == "llama|hauhau", str(hw))
    check("заголовок с двумя разными окнами окно не назначает",
          all(x["window"] is None for x in extract_numbers(T_HEAD_TWO_WINDOWS, "t.md")),
          str(extract_numbers(T_HEAD_TWO_WINDOWS, "t.md")))
    check("facets согласованы со строкой line: набор ключей и склейка непустых значений",
          rp and all(set(x["facets"]) == {"engine", "build", "model", "quant"} for x in rp)
          and rp[0]["facets"]["model"] == "heretic" and rp[0]["facets"]["engine"] == "strata"
          and "|".join(v for v in (rp[0]["facets"][k] for k in
                                   ("engine", "build", "model", "quant")) if v) == rp[0]["line"],
          str(rp[0] if rp else None))
    check("заголовок-вариант рычага не выдаётся за значение рычага",
          units_of("ncmoe 33 (evening)") == [] and units_of("ncmoe") == ["ncmoe"]
          and units_of("mtp=0, tg") == ["tg"] and units_of("N=4 pp") == ["pp"]
          and variant_head("-ub` 2048") and not variant_head("окно"), str(
              [units_of("ncmoe 33 (evening)"), units_of("ncmoe"), units_of("mtp=0, tg")]))
    check("порядок метрик берётся из колонок того же документа",
          pair_order(T_LEVER_DOC) == ("pp", "tg") and pair_order(T_LEVER_ARROW) == ("pp", "tg")
          and pair_order("| окно | pp, tok/s |\n| --- | --- |\n| 96k | 1308.9 |\n") is None,
          str(pair_order(T_LEVER_DOC)))
    lv = {(x["unit"], x["value"]): x for x in extract_numbers(T_LEVER_DOC, "t.md")}
    check("пара в колонке-варианте рычага даёт pp и tg с окном и моделью",
          ("pp", 799.3) in lv and ("tg", 18.87) in lv
          and lv[("pp", 799.3)]["window"] == "128k" and "heretic" in lv[("pp", 799.3)]["model"].lower()
          and ("pp", 140.9) in lv and ("tg", 17.79) in lv
          and "ncmoe" not in {x["unit"] for x in lv.values()}, str(sorted(lv)))
    la = extract_numbers(T_LEVER_ARROW, "t.md")
    check("форма со стрелкой в колонке-варианте - это до/после, не pp и tg",
          {x["value"] for x in la} == {1308.9, 15.3}, str(la))
    ls = extract_numbers(T_LEVER_SOLO, "t.md")
    ser = charts_data(ls)["series"]
    check("одиночное число в колонке-варианте не фабрикует метрику и учтено в остатке",
          {x["value"] for x in ls} == {1308.9, 15.3} and count_variant_solo(T_LEVER_SOLO) == 1
          and len(ser) == 1 and ser[0]["pp"] == 1308.9 and ser[0]["tg"] == 15.3, str(ls))
    check("корпус вне docs даёт якорь от корня проекта, а harness читается по этому якорю",
          rel_name((pathlib.PureWindowsPath(r"C:\Projects\Strata-3060Ti\harness\reports\profiles.md"),
                    "harness/reports"), DOCS) == "harness/reports/profiles.md"
          and resolve_ctx("harness/reports/profiles.md", DOCS, PROJECT) == PROJECT / "harness/reports/profiles.md"
          and resolve_ctx("measurements/grid-2026-11-08.md", DOCS, PROJECT) == DOCS / "measurements/grid-2026-11-08.md",
          str(rel_name(("x", "y"), DOCS)))
    check("не-UTF8 отличается от чистого входа", _probe_bytes() == "utf8-ok")
    print("саботаж-контроль: %d/%d зелёных" % (ok, total))
    return 0 if ok == total else 1


def _probe_bytes():
    """Зонд: тот же путь чтения, что у корпуса, на валидных байтах и на битых."""
    try:
        read_strict("ok".encode("utf-8"))
    except Exception:
        return "utf8-broken"
    try:
        read_strict(b"\xff\xfe\x00bad")
        return "silent"
    except ValueError:
        return "utf8-ok"


# --------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=str(DOCS))
    ap.add_argument("--project", default=str(PROJECT))
    ap.add_argument("--no-harness", action="store_true",
                    help="не добавлять harness/reports в корпус (по умолчанию первичник профилей входит)")
    ap.add_argument("--json")
    ap.add_argument("--charts")
    ap.add_argument("--verify")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--print-md", action="store_true")
    ap.add_argument("--digest-dir",
                    help="каталог-зеркало: выжимка на каждый документ рядом с его относительным путём")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    docs = pathlib.Path(args.docs)
    project = pathlib.Path(args.project)
    if args.verify:
        return verify(args.verify, docs, project)
    extra = [] if args.no_harness else [(project / "harness" / "reports", "harness/reports")]
    files = corpus(docs, args.limit, extra)
    if not files:
        print("ПРОВАЛ: корпус пуст (%s) - мера не состоялась" % docs)
        return 1
    records, undetected, vsolo, digests = [], 0, 0, []
    for f in files:
        relp = rel_name(f, docs)
        path = f[0] if isinstance(f, tuple) else f
        try:
            text = read_strict(pathlib.Path(path).read_bytes())
        except ValueError as exc:
            print("Битый вход %s: %s" % (relp, exc))
            return 2
        recs = extract_numbers(text, relp)
        if args.digest_dir:
            dp = pathlib.Path(args.digest_dir) / (relp + ".numbers.md")
            dp.parent.mkdir(parents=True, exist_ok=True)
            dp.write_text(digest_md(relp, recs), encoding="utf-8", newline="\n")
            digests.append((relp, len(recs), dp))
        records += recs
        undetected += count_undetected(text)
        vsolo += count_variant_solo(text)
        if args.print_md:
            by = {}
            for r in recs:
                by[r["unit"]] = by.get(r["unit"], 0) + 1
            print("### %s - %d чисел: %s" % (relp, len(recs),
                  ", ".join("%s %d" % kv for kv in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])))))
    records = build(records)
    print(summary(records, undetected, vsolo))
    if digests:
        base = pathlib.Path(args.digest_dir)
        rows = ["# Выжимки чисел по документам", "",
                "Документов: %d, чисел: %d. Путь выжимки повторяет относительный путь документа;"
                % (len(digests), sum(n for _, n, _ in digests)),
                "нулевая выжимка значит, что распознаваемых чисел в документе нет.", "",
                "| документ | чисел | выжимка |", "| --- | --- | --- |"]
        for relp, n, dp in sorted(digests):
            rows.append("| %s | %d | %s |" % (relp, n, dp.relative_to(base).as_posix()))
        (base / "INDEX.md").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
        print("выжимки: %d файлов + INDEX.md в %s" % (len(digests), base))
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({"records": records}, ensure_ascii=False, indent=1),
                                           encoding="utf-8", newline="\n")
        print("json: %s (%d записей)" % (args.json, len(records)))
    if args.charts:
        cd = charts_data(records)
        pathlib.Path(args.charts).write_text(json.dumps(cd, ensure_ascii=False, indent=1),
                                             encoding="utf-8", newline="\n")
        print("charts: %s (серий %d)" % (args.charts, len(cd["series"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
