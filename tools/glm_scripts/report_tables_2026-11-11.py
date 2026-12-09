"""Таблицы сводного отчёта по всем замерам: строит блоки, сверяет их с первичником, проверяет документ.

    python -X utf8 report_tables_2026-11-11.py                    # все блоки в tables-<язык>-<дата>.md
    python -X utf8 report_tables_2026-11-11.py --lang en           # те же блоки с англоязычными шапками
    python -X utf8 report_tables_2026-11-11.py --check             # кросс-проверка реестра с первичником
    python -X utf8 report_tables_2026-11-11.py --verify ФАЙЛ       # блоки цифр обязаны стоять в документе
    python -X utf8 report_tables_2026-11-11.py --sweeps ncmoe      # приложение: сводка по семейству свипов
    python -X utf8 report_tables_2026-11-11.py --sweeps all        # все восемь семейств одним куском
    python -X utf8 report_tables_2026-11-11.py --selftest          # саботаж-контроли, 11 штук

Почему генератор, а не таблицы руками: сводка 09.11 уже ломалась на этом («128k full 6/7» при
перечислении 2/3+2/3+1/1). Здесь каждая цифра приходит из реестра
`glm\\2026-11-10_session\\evolution-data.json`, а реестр сверяется с первичником: точка несёт
`path` и `line`, и `--check` перечитывает эту строку и сравнивает pp/tg. Мера `--rejects`
устроена строже: число из строки таблицы обязано встречаться в той строке документа, на которую
строка ссылается, иначе якорь считается битым даже при живом файле.

Четыре правки предпосылок плана, все подтверждены первичником 10.11:
- TTFT Страты НЕ расчётный: serve пишет `read in 52131 ms` в той же строке, откуда взят pp, —
  поэтому в таблице он помечен как мерёный, а расчётным остаётся только TTFT llama-линий;
- произведение двух осей (код-фикс x профиль-тюнинг) не публикуется ни в одном блоке: колонки
  «ускорение» разнесены по DELTA_CODE и DELTA_PROFILE и перемножить их может только читатель;
- приложение по семействам читает записи разных эпох (`pp`/`window` в сетках и `pp_tok_s`/`ctx`
  в llama-свипах) и печатает `prompt_n` каждой группы: в ранних свипах промпт = 4 токена, и pp
  там не есть скорость предзаполнения длинного окна, поэтому строка помечается как неканон;
- «7 057 записей ранних свипов» из плана — ложная мера: в каталоге первичников лежат два файла
  логов сессий Qoder (6 738 строк, поле `type: session`, рабочая директория чужого проекта), а из
  четырёх файлов сеток 08–10.11 pp/tg вообще не читаются — там `src` это вложенный ответ API со
  стеной и числом токенов, не скорость предзаполнения. Приложение потому строится по восьми
  семействам с числами в теле записей, а каждый прочий файл каталога перечислен с причиной;
  `--check` краснеет, если в каталоге появляется файл, не попавший ни туда ни туда.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import statistics
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BENCH = REPO / "artifacts" / "benchmarks"
# каталог артефактов фиксирован планом, а не часами машины: имена отчётов тоже 2026-11-11,
# и ссылка на today() разъехалась бы с папкой, где реально лежит rejects.json
DATE = "2026-11-11"
ART = GLM / f"{DATE}_session"
DATA = GLM / "2026-11-10_session" / "evolution-data.json"
REJECTS = ART / "rejects.json"

# первичник страта-serve: одна строка даёт и pp, и мерёный prefill, и tg
SERVE = re.compile(r"prompt (\d+) tokens.*?read in (\d+) ms \(([\d.]+) tok/s\), "
                   r"(\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")
EMPTY = "—"
TOL = 0.15  # допуск сверки реестра с первичником: округление до 0.1

HEAD = {
    "ru": {"line": "линия", "win": "окно", "pp": "pp, ток/с", "tg": "tg, ток/с",
           "ttft": "TTFT prefill", "wall": "стена запроса", "prompt": "промпт, токенов",
           "before": "до фикса", "after": "после фикса", "ratio": "ускорение кода",
           "grid": "в сетке", "from": "было", "to": "стало", "pratio": "ускорение профиля",
           "changed": "что изменено в профиле", "hit": "попаданий", "tok": "токенов в промпте",
           "date": "снято", "lever": "рычаг", "claim": "что пробовали", "result": "замер",
           "verdict": "вердикт", "anchor": "первичник", "src": "строка первичника",
           "measured": "мерка", "computed": "расчёт", "drop": "причина отбраковки",
           "count": "точек", "family": "семейство", "median": "медиана pp", "spread": "разброс pp",
           "medtg": "медиана tg", "runs": "повторов", "path": "первичник", "note": "примечание",
           "fork": "дельта форк/сток", "model": "модель и параметры", "stock": "сток", "pos": "позиция", "share": "доля", "sec": "с",
           "total": "всего", "outside": "вне репозитория", "uncovered": "не закрыто",
           "ceiling": "это потолок, не дыра", "shelf": "ряд снят на короткой полке",
           "allclosed": "все узлы сетки закрыты",
           "notcanon": "pp неканон: промпт короче 1024 токенов"},
    "en": {"line": "line", "win": "window", "pp": "pp, tok/s", "tg": "tg, tok/s",
           "ttft": "prefill TTFT", "wall": "request wall", "prompt": "prompt tokens",
           "before": "before fix", "after": "after fix", "ratio": "code speed-up",
           "grid": "in grid", "from": "before", "to": "after", "pratio": "profile speed-up",
           "changed": "profile change", "hit": "hits", "tok": "prompt tokens",
           "date": "measured", "lever": "lever", "claim": "what was tried", "result": "measurement",
           "verdict": "verdict", "anchor": "source", "src": "source line",
           "measured": "measured", "computed": "computed", "drop": "drop reason",
           "count": "points", "family": "family", "median": "median pp", "spread": "pp spread",
           "medtg": "median tg", "runs": "repeats", "path": "source", "note": "note",
           "fork": "fork/stock delta", "model": "model and parameters", "stock": "stock", "pos": "position", "share": "share", "sec": "s",
           "total": "total", "outside": "outside repo", "uncovered": "not covered",
           "ceiling": "this is the machine ceiling, not a hole", "shelf": "ladder taken on the short shelf",
           "allclosed": "every grid node is covered",
           "notcanon": "pp off-canon: prompt shorter than 1024 tokens"},
}


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# Метки линий и список изменений профиля реестр хранит по-русски: реестр и первичник ведутся
# на одном языке. EN-блоки переводят их здесь, а не в реестре: вторая копия чисел разошлась бы
# с первой при первой же правке, а `--verify` сверяет строки таблицы дословно.
RU2EN = (("Страта форка", "Strata fork"), ("llama форка", "llama fork"),
         ("Страта сток", "Strata stock"), ("llama сток", "llama stock"),
         ("(эталон)", "(reference)"), (": нет>", ": off>"))


def lab(text: str, lang: str) -> str:
    if lang == "ru" or not text:
        return text
    for a, b in RU2EN:
        text = text.replace(a, b)
    return text


def txt(value, lang: str) -> str:
    """Поле реестра может быть либо строкой, либо парой {ru, en}: `result` у отвергнутых
    рычагов сначала был одной строкой, и в EN-документ он уезжал кириллицей."""
    if isinstance(value, dict):
        return value.get(lang) or value.get("ru", "")
    return value or ""


DROP_RU = re.compile(r"промпт (\d+) (токенов|символов) вместо канона (\d+)")


def drop_why(why: str, lang: str) -> str:
    """Причина отбраковки печатается в реестре по-русски одним из двух шаблонов. EN-ветка
    собирает ту же фразу латиницей; новый шаблон реестра не переводится молча — его ловит
    `check_bilingual()`."""
    if lang == "ru":
        return why
    m = DROP_RU.fullmatch(why)
    if not m:
        return why
    unit = "tokens" if m.group(2) == "токенов" else "characters"
    return f"prompt {m.group(1)} {unit} instead of canon {m.group(3)}"


def num(x, nd: int = 1) -> str:
    return EMPTY if x is None else f"{x:.{nd}f}"


# --------------------------------------------------------------- первичник

def published(point: dict) -> pathlib.Path:
    """Первичник для чтения и для якоря — копия в дереве витрины: только её видит
    `check_anchors.py`. Реестр хранит путь снятия, а `park_primaries_2026-11-11.py` сверил
    sha1 копии и источника, поэтому числа от этого не меняются."""
    name = point.get("file") or pathlib.Path(point.get("path", "")).name
    cand = BENCH / name
    return cand if name and cand.is_file() else pathlib.Path(point.get("path", ""))


def primary_line(point: dict) -> str | None:
    """Строка первичника, на которую ссылается точка реестра (`path` + `line`)."""
    p = published(point)
    if not point.get("line") or not p.is_file():
        return None
    try:
        with p.open(encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh, 1):
                if i == point["line"]:
                    return line.rstrip("\n")
    except OSError:
        return None
    return None


def from_primary(point: dict) -> dict | None:
    """pp/tg/TTFT непосредственно из первичника. Два формата: строка serve у Страты и
    структурированная запись у llama (там prefill не печатается, только стенка запроса)."""
    raw = primary_line(point)
    if raw is None:
        return None
    rec = json.loads(raw)
    src = rec.get("src", "")
    m = SERVE.search(src)
    if m:
        return {"kind": "measured", "prompt": int(m.group(1)), "ttft_ms": int(m.group(2)),
                "pp": float(m.group(3)), "answer": int(m.group(4)), "gen_ms": int(m.group(5)),
                "tg": float(m.group(6))}
    if "pp" in rec:
        prompt = rec.get("prompt_n") or rec.get("prompt_tokens")
        return {"kind": "computed", "prompt": prompt, "pp": round(float(rec["pp"]), 1),
                "tg": round(float(rec["tg"]), 2) if rec.get("tg") is not None else None,
                "ttft_ms": round(prompt / rec["pp"] * 1000) if prompt and rec.get("pp") else None,
                "wall": rec.get("seconds"), "answer": rec.get("n_predict")}
    return None


def check_primaries(data: dict) -> int:
    """Кросс-проверка: то, что печатает таблица, стоит в первичнике. Расхождение = rc 1."""
    bad = nofile = 0
    pts = [c["point"] for r in data["grid"] for c in r["cells"] if c["point"]]
    pts += [p for r in data["q3"] for p in (r["before"], r["after"], r.get("in_grid")) if p]
    pts += [s[k] for s in data["q3_profile"] for k in ("from", "to")]
    seen = set()
    for p in pts:
        key = (p.get("path"), p.get("line"))
        if key in seen:
            continue
        seen.add(key)
        got = from_primary(p)
        if got is None:
            nofile += 1
            print(f"[НЕТ ПЕРВИЧНИКА] {p.get('file')}:{p.get('line')} не читается")
            continue
        for field in ("pp", "tg"):
            a, b = p.get(field), got.get(field)
            if a is None or b is None:
                continue
            if abs(float(a) - float(b)) > (TOL if field == "pp" else 0.3):
                bad += 1
                print(f"[РАСХОЖДЕНИЕ] {p.get('file')}:{p.get('line')} {field}: "
                      f"реестр {a} против первичника {b}")
    total = len(seen)
    print(f"точек сверено: {total}, первичников не найдено: {nofile}, расхождений: {bad}")
    return 1 if (bad or nofile) else 0


def anchor_of(point: dict) -> str:
    """Якорь первичника. Внутри репозитория — относительный путь, его проверяет check_anchors.py;
    вне — абсолютный с пометкой, такую точку нельзя выдавать за проверяемую."""
    p = published(point)
    try:
        rel = p.resolve().relative_to(REPO.resolve())
    except (ValueError, OSError):
        return f"{p.as_posix()}:{point['line']} (вне репозитория)"
    return f"{rel.as_posix()}:{point['line']}"


def in_repo(point: dict) -> bool:
    try:
        published(point).resolve().relative_to(REPO.resolve())
        return True
    except (ValueError, OSError):
        return False


# ------------------------------------------------------------------ блоки

def _table(headers: list[str], rows: list[list[str]], right: int) -> list[str]:
    align = ["| --- |"] + [" ---: |" if i < right else " --- |" for i in range(1, len(headers))]
    return ["| " + " | ".join(headers) + " |", "".join(align)] + \
           ["| " + " | ".join(r) + " |" for r in rows]


ALIGN_CELL = re.compile(r"^:?-{3,}:?$")


def table_shape_problems(md: str) -> list[str]:
    """Формат markdown-таблиц: разделитель обязан иметь столько же ячеек, сколько заголовок, и
    каждая его ячейка — только тире с возможными двоеточиями. Слитый вид `| --- ---: |` глазами
    не заметен, но таблица перестаёт быть таблицей и в витрине, и на GitHub, поэтому проверка
    стоит в генераторе, а не в вычитке."""
    lines = md.splitlines()
    problems = []
    for i, line in enumerate(lines):
        s = line.strip()
        if not (s.startswith("|") and s.endswith("|")):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not all(c and set(c) <= set("-: ") for c in cells):
            continue
        if i == 0:
            problems.append(f"строка {i + 1}: разделитель без заголовка")
            continue
        head = [c.strip() for c in lines[i - 1].strip().strip("|").split("|")]
        if len(cells) != len(head):
            problems.append(f"строка {i + 1}: разделитель на {len(cells)} ячеек против "
                            f"заголовка на {len(head)}")
        problems += [f"строка {i + 1}, ячейка {k + 1}: не чистое выравнивание"
                     for k, c in enumerate(cells) if not ALIGN_CELL.match(c)]
    return problems


def block_master_pp(data: dict, lang: str) -> list[str]:
    h, w = HEAD[lang], data["windows"]
    rows = [[lab(r["label"], lang)] + [num(c["point"]["pp"]) if c["point"] else EMPTY for c in r["cells"]]
            for r in data["grid"]]
    return _table([h["line"]] + w, rows, len(w))


def block_master_tg(data: dict, lang: str) -> list[str]:
    h, w = HEAD[lang], data["windows"]
    rows = [[lab(r["label"], lang)] + [num(c["point"]["tg"]) if c["point"] else EMPTY for c in r["cells"]]
            for r in data["grid"]]
    return _table([h["line"]] + w, rows, len(w))


def block_master_ttft(data: dict, lang: str) -> list[str]:
    """TTFT отдельным блоком, потому что у него разная природа: строка serve даёт мерёные
    миллисекунды, а llama-запись — только стенку запроса, и prefill там делится pp."""
    h, w = HEAD[lang], data["windows"]
    rows = []
    for r in data["grid"]:
        cells = []
        for c in r["cells"]:
            p = c["point"]
            if not p:
                cells.append(EMPTY)
                continue
            got = from_primary(p)
            if not got or got.get("ttft_ms") is None:
                cells.append(EMPTY)
                continue
            mark = h["measured"] if got["kind"] == "measured" else h["computed"]
            cells.append(f"{got['ttft_ms'] / 1000:.1f} {h['sec']} ({mark})")
        rows.append([lab(r["label"], lang)] + cells)
    return _table([h["line"]] + w, rows, len(w))


def block_delta_code(data: dict, lang: str) -> list[str]:
    """Ось кода: одна сборка против другой при совпадающем профиле рычагов."""
    h = HEAD[lang]
    rows = []
    for r in data["q3"]:
        b, a, g = r["before"], r["after"], r.get("in_grid")
        rows.append([r["window"], num(b["pp"]) if b else EMPTY, num(a["pp"]) if a else EMPTY,
                     f"x{r['ratio']:.1f}" if r.get("ratio") else EMPTY,
                     num(g["pp"]) if g else EMPTY])
    return _table([h["win"], h["before"], h["after"], h["ratio"], h["grid"]], rows, 4)


def block_delta_profile(data: dict, lang: str) -> list[str]:
    """Ось профиля: соседние наборы рычагов внутри ОДНОЙ сборки. Эти шаги нельзя
    перемножать с осью кода — для этого они и лежат в отдельном блоке."""
    h = HEAD[lang]
    rows = [[s["window"], num(s["from"]["pp"]), num(s["to"]["pp"]), f"x{s['ratio']:.2f}",
             ", ".join(lab(x, lang) for x in s["changed"])] for s in data["q3_profile"]]
    if not rows:
        rows = [[EMPTY] * 5]
    return _table([h["win"], h["from"], h["to"], h["pratio"], h["changed"]], rows, 3)


def block_delta_stock(data: dict, lang: str) -> list[str]:
    """Форк против стока по окнам. Стек-строка есть только для KAT IQ4_XS у llama и только
    короткая лесенка у стоковой Страты: сравнимые клетки считаются по модели, остальные — прочерк."""
    h, w = HEAD[lang], data["windows"]
    grid = {(r["engine"], r["model"]): r for r in data["grid"]}
    pairs = [("llama-fork", "ud-iq3s", "llama-stock", "k/iq4xs"),
             ("llama-fork", "heretic-q4km", "llama-stock", "k/iq4xs"),
             ("llama-fork", "hauhaucs-iq4xs", "llama-stock", "k/iq4xs")]
    rows = []
    for fe, fm, se, sm in pairs:
        f, s = grid.get((fe, fm)), grid.get((se, sm))
        if not f or not s:
            continue
        cells = []
        for i, win in enumerate(w):
            fp = f["cells"][i]["point"]
            sp = s["cells"][i]["point"]
            if not fp or not sp:
                cells.append(EMPTY)
            else:
                cells.append(f"x{fp['pp'] / sp['pp']:.2f}")
        fl = next((c["point"] for c in s["cells"] if c["point"]), None)
        rows.append([lab(f["label"], lang), lab(s["label"], lang) if fl else EMPTY] + cells)
    return _table([h["line"], h["stock"]] + w, rows, len(w))


def block_needles(data: dict, lang: str) -> list[str]:
    h = HEAD[lang]
    rows = [[nrec["run"], f"{nrec['hit']}/{nrec['total']}",
             ", ".join(f"{t:,}".replace(",", " ") for t in nrec["tokens"]) or EMPTY,
             ", ".join(nrec["dates"]) or EMPTY,
             ", ".join(f"artifacts/benchmarks/{pathlib.Path(f).name}" for f in nrec["files"])]
            for nrec in data["needles"]]
    return _table([h["line"], h["hit"], h["tok"], h["date"], h["src"]], rows, 2)


def block_needle_positions(data: dict, lang: str) -> list[str]:
    """Попадания по позициям иглы внутри промпта: читатель должен видеть, что промахнулся
    не «весь контекст», а конкретная позиция."""
    h = HEAD[lang]
    hits = collections.defaultdict(lambda: [0, 0])
    for nrec in data["needles"]:
        for f in nrec["files"]:
            p = _find_needle_file(f)
            if not p:
                continue
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                pos = rec.get("position") or "?"
                hits[pos][1] += 1
                hits[pos][0] += int(rec.get("hit") or 0)
    rows = [[pos, f"{a}/{b}", f"{100 * a / b:.0f} %" if b else EMPTY]
            for pos, (a, b) in sorted(hits.items())]
    return _table([h["pos"], h["hit"], h["share"]], rows, 3)


NEEDLE_DIRS = [GLM / f"{d}_session" for d in
               ("2026-11-05", "2026-11-07", "2026-11-08", "2026-11-09", "2026-11-10", "2026-11-11")]


def _find_needle_file(name: str) -> pathlib.Path | None:
    """Ищем сначала опубликованную копию, потом в хранилище: таблица ссылается на первую."""
    cand = BENCH / pathlib.Path(name).name
    if cand.is_file():
        return cand
    for d in NEEDLE_DIRS:
        p = d / name
        if p.is_file():
            return p
    return None


def check_needle_files(data: dict) -> int:
    """Каждый файл, названный в таблице игл, обязан лежать в дереве витрины: иначе строка
    «первичник» остаётся обещанием, а не ссылкой, которую читатель может открыть."""
    cited = [pathlib.Path(f).name for nrec in data["needles"] for f in nrec.get("files", [])]
    missing = [f for f in cited if not (BENCH / f).is_file()]
    print(f"игл названо файлов: {len(cited)}, вне дерева: {len(missing)}")
    for f in missing:
        print(f"[ПЕРВИЧНИК НЕ В ДЕРЕВЕ] {f}")
    return 1 if missing else 0


def block_off_prompt(data: dict, lang: str) -> list[str]:
    """Отбракованные точки: не прятать дыру, а назвать причину и количество."""
    h = HEAD[lang]
    cnt = collections.Counter(drop_why(r.get("why", ""), lang) for r in data["off_prompt"])
    rows = [[why, str(k)] for why, k in cnt.most_common()]
    rows.append([h["total"], str(len(data["off_prompt"]))])
    return _table([h["drop"], h["count"]], rows, 1)


def block_rejects(rejects: list[dict], lang: str) -> list[str]:
    h = HEAD[lang]
    rows = [[txt(r["name"], lang), txt(r["claim"], lang), txt(r["result"], lang),
             txt(r["verdict"], lang), r["anchor"]] for r in rejects]
    return _table([h["lever"], h["claim"], h["result"], h["verdict"], h["anchor"]], rows, 0)


def check_rejects(rejects: list[dict]) -> int:
    """Каждый ряд таблицы «что не сработало» обязан нести число и якорь, в строке которого
    это число написано. Якорь жив, но числа в строке нет — ряд подложен, и мера красная."""
    bad = 0
    for r in rejects:
        if not r.get("digits"):
            print(f"[РЯД БЕЗ ЧИСЛА] {r['name']['ru']}: «каждой строкой с числом» не выполнено")
            bad += 1
            continue
        path, _, ln = r["anchor"].rpartition(":")
        f = pathlib.Path(path)
        if not f.is_absolute():
            f = REPO / path
        if not f.is_file() or not ln.isdigit():
            print(f"[БИТЫЙ ЯКОРЬ] {r['anchor']}")
            bad += 1
            continue
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        i = int(ln)
        if i > len(lines):
            print(f"[ЯКОРЬ ЗА КОНЕЦ] {r['anchor']}, строк {len(lines)}")
            bad += 1
            continue
        text = lines[i - 1].replace(",", ".")
        for d in r["digits"]:
            if d not in text and d.replace(".", ",") not in lines[i - 1]:
                print(f"[ЧИСЛА НЕТ В СТРОКЕ] {r['anchor']}: ждали {d}")
                bad += 1
    print(f"рядов сверено: {len(rejects)}, расхождений: {bad}")
    return 1 if bad else 0


def block_sourcemap(data: dict, lang: str) -> list[str]:
    """Карта первичника: клетка -> файл:строка. Строки вне репозитория помечены, потому что
    check_anchors.py их не увидит, — это список того, что надо завести в artifacts."""
    h = HEAD[lang]
    rows, outside = [], 0
    for r in data["grid"]:
        for c in r["cells"]:
            p = c["point"]
            if not p:
                continue
            if not in_repo(p):
                outside += 1
            rows.append([f"{lab(r['label'], lang)} / {c['window']}", num(p["pp"]), num(p["tg"]),
                         f"{p['date']}", anchor_of(p)])
    rows.append([f"{h['outside']}: {outside}", "", "", "", ""])
    return _table([h["line"], h["pp"], h["tg"], h["date"], h["anchor"]], rows, 2)


def block_holes(data: dict, lang: str) -> list[str]:
    h = HEAD[lang]
    ladder = {(s["engine"], s["model"]): s["points"] for s in data.get("stock_ladder", [])}
    out = []
    for row in data["grid"]:
        missing = [c["window"] for c in row["cells"] if not c["point"]]
        if not missing:
            continue
        pts = ladder.get((row["engine"], row["model"]))
        name = lab(row["label"], lang)
        if pts:
            have = ", ".join(f"{p['window']} ({p['pp']:.1f})" for p in pts)
            out.append(f"- {name} — {h['uncovered']}: {', '.join(missing)} — {h['ceiling']}: "
                       f"{h['shelf']} {have}")
        else:
            out.append(f"- {name} — {h['uncovered']}: {', '.join(missing)}")
    return out or ["- " + h["allclosed"]]


BLOCKS = {
    "MASTER_PP": block_master_pp, "MASTER_TG": block_master_tg,
    "MASTER_TTFT": block_master_ttft, "DELTA_CODE": block_delta_code,
    "DELTA_PROFILE": block_delta_profile, "DELTA_STOCK": block_delta_stock,
    "NEEDLES": block_needles, "NEEDLE_POS": block_needle_positions,
    "OFFPROMPT": block_off_prompt, "HOLES": block_holes,
}


def blocks(data: dict, rejects: list[dict], lang: str) -> dict[str, list[str]]:
    out = {name: fn(data, lang) for name, fn in BLOCKS.items()}
    out["REJECTS"] = block_rejects(rejects, lang)
    out["SOURCEMAP"] = block_sourcemap(data, lang)
    return out


def verifiable_blocks() -> set[str]:
    """Блоки, которые `--verify` сверяет дословно: всё, что печатает генератор, кроме HOLES
    (там проза по пустым клеткам, а не цифры)."""
    return (set(BLOCKS) | {"REJECTS", "SOURCEMAP"}) - {"HOLES"}


ANCHOR_LINE = re.compile(r"^<!-- ([A-Z_]+) -->\s*$", re.M)


def declared_anchors(text: str) -> set[str]:
    """Якоря проверяемых блоков, объявленные в документе. GLOSSARY и прочие служебные метки
    генератор не печатает, поэтому в сравнение не входят."""
    return {a for a in ANCHOR_LINE.findall(text)} & verifiable_blocks()


def markdown(data: dict, rejects: list[dict], lang: str) -> str:
    parts = [f"<!-- {name} -->\n" + "\n".join(block)
             for name, block in blocks(data, rejects, lang).items()]
    return "\n\n".join(parts) + "\n"


CYR = re.compile(r"[Ѐ-ӿ]")


def check_bilingual(data: dict, rejects: list[dict]) -> int:
    """EN-вывод меры обязан быть латиницей: метка линии, единица или причина отбраковки,
    уехавшие в англоязычный документ кириллицей, значат, что локализации не хватает.
    Смотрим на фактически напечатанные строки, а не на поля реестра: поле может быть
    русским и быть переведённым на печати."""
    bad = 0
    for name, rows in blocks(data, rejects, "en").items():
        for line in rows:
            if CYR.search(line):
                print(f"[КИРИЛЛИЦА В EN] {name}: {line[:100]}")
                bad += 1
    print(f"EN-строк с кириллицей: {bad}")
    return 1 if bad else 0


# ------------------------------------------------------------------ sweeps

# Семейства приложения: список glob'ов первичника + поля, которые в этом семействе менялись.
# Разные эпохи пишут одно и то же по-разному: llama-свипы — `pp_tok_s` и `ctx`, сетки llama 10.11 —
# `pp` и `window`, лесенка Страты держит признак (mtp, reserve, квант) только в имени файла.
# Без этой таблицы приложение по семействам выходило пустым: читалось только поле `pp`.
FAMILIES = {
    "ncmoe":          (("sweep-iq4xs-ncmoe*.jsonl",), ("ncmoe", "ub", "b")),
    "ub":             (("sweep-matrix*.jsonl",), ("ub", "b", "ncmoe")),
    "kv-types":       (("sweep-iq4xs-kv*.jsonl", "sweep-iq4xs-q8*.jsonl"), ("ctk", "ctv")),
    "by-model":       (("sweep-coder30b*.jsonl", "sweep-heretic-q4km.jsonl",
                        "sweep-hauhau-q4km.jsonl"), ("ub", "b", "ncmoe")),
    "reserve":        (("strata-window-*.jsonl",), ("reserve",)),
    "windows-ladder": (("stock-strata-*.jsonl",), ()),
    "stock":          (("stock-llama-*.jsonl",), ()),
    "grid-llama":     (("grid-heretic-q4km-2026-11-10.jsonl",
                        "grid-hauhaucs-iq4xs-2026-11-10.jsonl"),
                       ("ncmoe", "ub", "tb", "np")),
}
# Первичники, которые в приложение НЕ входят, — с причиной по каждому. Мера `check_sweeps()`
# краснеет на любом файле каталога, не попавшем ни в семейство, ни в этот список: молча
# «забыть» 109 записей сетки опаснее, чем пустое семейство.
NOT_APPENDIX = [
    ("needle-", "иглы: блоки NEEDLES и NEEDLE_POS", "needles: the NEEDLES and NEEDLE_POS blocks"),
    ("ab-", "A/B-сеты: блоки AB_*", "A/B sets: the AB_* blocks"),
    ("grid-", "pp/tg в JSONL нет: у этих записей `src` — вложенный ответ API (секунды, токены, "
              "стена), а pp/tg взяты из логов движка и стоят в мастер-таблицах и SOURCEMAP",
     "pp/tg are absent from JSONL: `src` here is a nested API answer (seconds, tokens, wall), "
     "while pp/tg come from the engine logs and already sit in the master tables and SOURCEMAP"),
    ("hf-model-scan", "скан репозиториев HF: каталог файлов, не скорость",
     "HF repository scan: a file inventory, not a speed measurement"),
    ("code-probe", "качество ответа на коде, не скорость", "code-answer quality, not speed"),
    ("ds_main", "не замер: лог сессии Qoder (`type: session`) осел в каталоге первичников",
     "not a benchmark: a Qoder session log (`type: session`) left in the sources directory"),
    ("ds_sub", "не замер: лог под-агента Qoder осел в каталоге первичников",
     "not a benchmark: a Qoder sub-agent log left in the sources directory"),
]
NAME_LEVERS = re.compile(r"(mtp\d+|reserve\d+|fp32|q\d_\d|q8_0|grid|stock-cpu|stock-gpu)")
# pp на коротком промпте — это не скорость предзаполнения длинного окна: ранние llama-свипы
# гоняли prompt_n = 4, и медиана pp там физически не означает то же, что в сетке.
SHORT_PROMPT = 1024


def sweep_families() -> list[str]:
    return sorted(FAMILIES)


def fam_files(family: str) -> list[pathlib.Path]:
    """Файлы семейства: объединение glob'ов, без дублей."""
    return sorted({f for g in FAMILIES[family][0] for f in BENCH.glob(g)})


def rec_metric(rec: dict) -> tuple:
    """(pp, tg, окно, prompt_n) из записи любой эпохи."""
    pp = rec.get("pp")
    if pp is None:
        pp = rec.get("pp_tok_s")
    tg = rec.get("tg")
    if tg is None:
        tg = rec.get("tg_tok_s")
    win = rec.get("window")
    if not win and rec.get("ctx") is not None:
        win = f"{int(rec['ctx']) // 1024}k"
    prompt_n = (rec.get("timings") or {}).get("prompt_n")
    if prompt_n is None:
        prompt_n = rec.get("prompt_n")
    return pp, tg, win or "?", prompt_n


def rec_model(rec: dict) -> str:
    """Модель записи: имя gguf, иначе тег, иначе прочерк. Без этой колонки две разные модели с
    одинаковым набором рычагов (heretic Q4_K_M и HauhauCS IQ4_XS на `ncmoe=33 ub=2048`) сводились
    в одну строку таблицы, а «повторов: 2» означало бы два прогона, хотя это два разных замера."""
    model = rec.get("model")
    if model:
        return pathlib.Path(str(model)).stem.replace("-Uncensored", "-uncensored")[:34]
    tag = rec.get("tag") or rec.get("cfg")
    return str(tag)[:34] if tag else EMPTY


def rec_params(rec: dict, fields: tuple, fname: str) -> str:
    """Строка «параметры»: сначала модель, затем varying-рычаги и признаки из имени файла.
    Признак вида `reserve768`, если тот же рычаг уже прочитан из поля (`reserve=768`), отсекается:
    без этого строки лесенки Страты печатали значение дважды."""
    levers = [f"{k}={rec[k]}" for k in fields if rec.get(k) not in (None, "")]
    covered = {k for k in fields if rec.get(k) not in (None, "")}
    from_name = {t for t in NAME_LEVERS.findall(fname)
                 if not re.fullmatch(r"(" + "|".join(covered) + r")\d+", t)} if covered \
        else set(NAME_LEVERS.findall(fname))
    model = rec_model(rec)
    # Тег записи (`grid`, `stock-gpu`) встречается и в имени первичника: без отсека колонка
    # печатала одно и то же дважды — «grid · grid».
    levers += sorted(t for t in from_name if t not in model)
    tail = " ".join(str(p) for p in levers)
    if model == EMPTY:
        return tail or "—"
    return f"{model} · {tail}" if tail else model


def sweep_records(family: str) -> tuple:
    """(группы, файлов, записей, записей с числами, есть ли в JSONL поле модели) — последнее нужно
    шапке: 4 файла сеток 10.11 дают 0 строк не потому, что замеров не было, а потому, что pp/tg
    живут не в JSONL, а отсутствие поля модели — потому, что лесенка Страты различает модели
    только именем первичника."""
    _, fields = FAMILIES[family]
    groups = collections.defaultdict(list)
    files = recs = numbered = 0
    model_field = False
    for f in fam_files(family):
        files += 1
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            recs += 1
            pp, tg, win, prompt_n = rec_metric(rec)
            if pp is None and tg is None:
                continue
            numbered += 1
            if rec.get("model"):
                model_field = True
            groups[(win, rec_params(rec, fields, f.name), f.name)].append(
                (float(pp) if pp is not None else None, float(tg) if tg is not None else None,
                 prompt_n, f.name))
    return groups, files, recs, numbered, model_field


def sweep_groups(family: str, lang: str = "ru") -> list[list[str]]:
    """Сводка по семейству: строка на комбинацию «окно + параметры + первичник». Первичник в
    ключе держится специально: две модели с одинаковым набором рычагов — это два разных замера,
    а не два повтора одного."""
    groups, _, _, _, _ = sweep_records(family)
    rows = []
    for (win, params, fname), vals in groups.items():
        pps = [v[0] for v in vals if v[0] is not None]
        tgs = [v[1] for v in vals if v[1] is not None]
        pns = sorted({v[2] for v in vals if v[2] is not None})
        short = any(pn < SHORT_PROMPT for pn in pns)
        note = f"prompt_n={', '.join(str(p) for p in pns) or EMPTY}"
        if short:
            note += f" · {HEAD[lang]['notcanon']}"
        rows.append([str(win), params,
                     num(statistics.median(pps)) if pps else EMPTY,
                     f"{min(pps):.1f}-{max(pps):.1f}" if len(pps) > 1 else EMPTY,
                     num(statistics.median(tgs)) if tgs else EMPTY,
                     str(len(vals)), note, f"{BENCH.relative_to(REPO).as_posix()}/{vals[0][3]}"])
    rows.sort(key=lambda r: (r[0], r[1], r[7]))
    return rows


def head_sweeps(family: str, lang: str = "ru") -> str:
    _, files, recs, numbered, model_field = sweep_records(family)
    globs = ", ".join(f"`{g}`" for g in FAMILIES[family][0])
    # Лесенка Страты и стоки пишут в JSONL только `tag`, а модель живёт в имени первичника:
    # без оговорки читатель принял бы `reserve=768 q8_0` за один замер, хотя это три разные модели.
    extra = ("" if model_field else
             (" Модель в этом семействе в JSONL не записана — она различима по имени первичника "
              "(последняя колонка).") if lang == "ru" else
             (" The model is not recorded in JSONL for this family — it is distinguishable only "
              "by the source file name (last column)."))
    if lang == "en":
        return (f"Sources: {globs} under `{BENCH.relative_to(REPO)}` — files: {files}, "
                f"records: {recs}, of them carrying pp/tg in JSONL: {numbered}.{extra}")
    return (f"Первичники: {globs} в `{BENCH.relative_to(REPO)}` — файлов: {files}, "
            f"записей: {recs}, из них с pp/tg в JSONL: {numbered}.{extra}")


def block_sweeps(family: str, lang: str = "ru") -> list[str]:
    if family not in FAMILIES:
        known = ", ".join(f"`{k}`" for k in sweep_families())
        if lang == "en":
            return [f"- family `{family}` is not described; available: {known}"]
        return [f"- семейство `{family}` не описано; доступны: {known}"]
    rows = sweep_groups(family, lang)
    h = HEAD[lang]
    table = _table([h["win"], h["model"], h["median"], h["spread"], h["medtg"],
                    h["runs"], h["prompt"], h["path"]], rows, 5)
    return [head_sweeps(family, lang), ""] + table


def block_not_appendix(lang: str = "ru") -> list[str]:
    """Какие первичники каталога не попали в приложение — и почему."""
    out = ["Первичники каталога, которые в приложение не входят:" if lang == "ru"
           else "Source files of the directory that stay out of the appendix:"]
    for prefix, reason_ru, reason_en in NOT_APPENDIX:
        names = sorted(f.name for f in BENCH.glob("*.jsonl") if f.name.startswith(prefix))
        if names:
            reason = reason_ru if lang == "ru" else reason_en
            count = f"{len(names)} файл(ов)" if lang == "ru" else f"{len(names)} file(s)"
            out.append(f"- `{prefix}` ({count}): {reason}")
    return out


def uncovered_files() -> list[str]:
    """Файлы каталога, не попавшие ни в семейство, ни в список исключений."""
    covered = {f.name for fam in FAMILIES for f in fam_files(fam)}
    out = []
    for f in sorted(BENCH.glob("*.jsonl")):
        if f.name in covered:
            continue
        if any(f.name.startswith(prefix) for prefix, _, _ in NOT_APPENDIX):
            continue
        out.append(f.name)
    return out


def check_sweeps() -> int:
    """Две меры. Пустое приложение — провал, а не «данных нет»: семейство объявлено планом, и если
    ни одна строка не сошлась, читатель увидит заголовок без чисел. Второе — покрытие: каждый
    `.jsonl` каталога обязан быть либо в семействе, либо в списке исключений с причиной, иначе
    приложение выдаёт часть съёмки за всю."""
    print("приложение по семействам свипов:")
    rc = 0
    for family in sweep_families():
        files = len(fam_files(family))
        rows = sweep_groups(family)
        flag = "[ПЛОХО]" if not rows else "      "
        if not rows:
            rc = 1
        print(f"  {flag} {family:<15} файлов {files:>3}, строк {len(rows):>4}"
              f"  ({', '.join(FAMILIES[family][0])})")
    left = uncovered_files()
    if left:
        rc = 1
        print(f"  [ПЛОХО] не покрыто ни семействами, ни исключениями: {len(left)} файл(ов)")
        for name in left[:10]:
            print(f"          {name}")
        if len(left) > 10:
            print(f"          …и ещё {len(left) - 10}")
    else:
        print("  покрытие: каждый первичник каталога либо в семействе, либо в списке исключений")
    return rc



# ------------------------------------------------------------------ verify

def verify(doc: pathlib.Path, data: dict, rejects: list[dict], lang: str | None = None,
           only: list[str] | None = None) -> int:
    """Гейт: каждая строка блока обязана стоять в документе ровно как напечатано.

    `only` — поднабор блоков для документов, которые самодостаточны, но не перепечатывают всю
    сводку (отчёты по форкам). Фильтр снимает блоки, а не строки: пропущенная строка блока
    по-прежнему краснеет. Язык задаёт только вызывающий: в `docs\\reports\\` и `docs\\research\\`
    базовый файл — английский, а в `docs\\measurements\\` — русский, поэтому любое определение
    языка по имени врёт наполовину и даёт ложнокрасные строки аудита. Без `--lang` мера отказывается
    (`rc=2` — «проверка не состоялась»), а не угадывает.

    Состав блоков сверяется в обе стороны: документ обязан объявать ровно те якоря, которые
    запрошены. Иначе сброс якоря — бесплатный способ спрятать устаревшую строку таблицы.
    """
    if lang is None:
        print(f"[FAIL] {doc.name}: язык не задан флагом --lang (в docs/ две конвенции имён) —"
              f" проверка не состоялась")
        return 2
    text = doc.read_text(encoding="utf-8")
    gen = verifiable_blocks()
    want = sorted(gen) if only is None else list(only)
    unknown = [n for n in want if n not in gen]
    if unknown:
        print(f"[FAIL] у генератора нет блоков {', '.join(unknown)} — проверка не состоялась")
        return 2
    all_blocks = blocks(data, rejects, lang)
    bad = 0
    total = 0
    for name in want:
        block = all_blocks[name]
        total += len(block)
        if "\n".join(block) not in text:
            miss = [l for l in block if l not in text]
            bad += len(miss)
            print(f"[РАСХОЖДЕНИЕ] {doc.name} [{lang}] блок {name}: строк не найдено {len(miss)}")
            for l in miss[:3]:
                print("   ожидалось:", l[:120])
    declared = declared_anchors(text)
    lost = sorted(set(want) - declared)
    extra = sorted(declared - set(want))
    if lost or extra:
        bad += 1
        print(f"[РАСХОЖДЕНИЕ] {doc.name} [{lang}] якорей в документе: {len(declared)}, "
              f"запрошено: {len(want)}; не объявлен {', '.join(lost) or '-'}, "
              f"сверх запрошенного {', '.join(extra) or '-'}")
    print(f"язык={lang}, блоков проверено: {len(want)},"
          f" строк проверено: {total}, расхождений: {bad}")
    return 1 if bad else 0


# ------------------------------------------------------------------ selftest

def selftest(data: dict, rejects: list[dict]) -> int:
    """Саботажи: по одному на класс подлога. Мера, которая не краснеет на посаженном
    дефекте, меркой не является."""
    rc = 0
    base = blocks(data, rejects, "ru")
    for lang in ("ru", "en"):
        if not markdown(data, rejects, lang).strip():
            print("[ПЛОХО] пустой вывод")
            return 1

    forged = json.loads(json.dumps(data))
    victim = next(c["point"] for r in forged["grid"] for c in r["cells"] if c["point"])
    victim["pp"] += 0.37
    if blocks(forged, rejects, "ru")["MASTER_PP"] == base["MASTER_PP"]:
        print("[ПЛОХО] сдвиг pp не отразился в таблице")
        rc = 1
    else:
        print("саботаж1 пойман: pp +0.37 меняет MASTER_PP")

    emptied = json.loads(json.dumps(data))
    emptied["grid"][0]["cells"][0]["point"] = None
    if blocks(emptied, rejects, "ru")["MASTER_PP"] == base["MASTER_PP"]:
        print("[ПЛОХО] пропажа точки не отразилась")
        rc = 1
    else:
        print("саботаж2 пойман: снятая точка даёт прочерк")

    cut = json.loads(json.dumps(data))
    cut["needles"] = []
    if len(blocks(cut, rejects, "ru")["NEEDLES"]) >= len(base["NEEDLES"]):
        print("[ПЛОХО] иглы пропали из данных, а таблица не уменьшилась")
        rc = 1
    else:
        print("саботаж3 пойман: число строк игл следует за данными")

    bad_anchor = json.loads(json.dumps(rejects))
    bad_anchor[0]["anchor"] = "docs/research/файла-не-существует:1"
    if check_rejects(bad_anchor) == 0:
        print("[ПЛОХО] битый якорь ряда отвергнут не был")
        rc = 1
    else:
        print("саботаж4 пойман: отсутствующий файл якоря краснит меру")

    bad_digit = json.loads(json.dumps(rejects))
    bad_digit[0]["digits"] = ["987654.3"]
    if check_rejects(bad_digit) == 0:
        print("[ПЛОХО] числа нет в строке якоря, а мера зелёная")
        rc = 1
    else:
        print("саботаж5 пойман: несоответствие числа и строки якоря ловится")

    if not data["q3_profile"]:
        print("[ПЛОХО] в данных нет шагов профиля — шестому саботажу нечего минить")
        return 1
    no_step = json.loads(json.dumps(data))
    no_step["q3_profile"] = []
    if blocks(no_step, rejects, "ru")["DELTA_PROFILE"] == base["DELTA_PROFILE"]:
        print("[ПЛОХО] DELTA_PROFILE не изменился после удаления шагов")
        rc = 1
    else:
        print("саботаж6 пойман: DELTA_PROFILE строится из данных")

    planted = table_shape_problems("| a | b |\n| --- ---: |\n| 1 | 2 |\n")
    if not planted:
        print("[ПЛОХО] слитый разделитель посажен, а мера формата его не видит")
        rc = 1
    else:
        print(f"саботаж7 пойман: формат таблиц ловит слитый разделитель, находок: {len(planted)}")
    for lang in ("ru", "en"):
        bad_shape = table_shape_problems(markdown(data, rejects, lang))
        if bad_shape:
            print(f"[ПЛОХО] битый формат в {lang}-выводе: " + "; ".join(bad_shape[:3]))
            rc = 1
        else:
            print(f"формат таблиц чист: {lang}")

    if check_bilingual(data, rejects):
        print("[ПЛОХО] EN-блоки меры печатаются кириллицей")
        rc = 1
    saved_map = globals()["RU2EN"]
    globals()["RU2EN"] = ()
    caught = check_bilingual(data, rejects)
    globals()["RU2EN"] = saved_map
    if not caught:
        print("[ПЛОХО] снятый перевод меток bilingual-мера не поймала")
        rc = 1
    else:
        print("саботаж11 пойман: без перевода меток EN-вывод краснеет")

    real_families = dict(FAMILIES)
    FAMILIES.clear()
    FAMILIES["ghost"] = (("нет-таких-файлов-*.jsonl",), ())
    ghost_rc = check_sweeps()
    FAMILIES.clear()
    FAMILIES.update(real_families)
    if ghost_rc == 0:
        print("[ПЛОХО] семейство без единой строки не считается провалом")
        rc = 1
    else:
        print("саботаж8 пойман: пустое приложение краснеет")
    unknown = block_sweeps("нет-такого-семейства")
    if not any("не описано" in line for line in unknown):
        print("[ПЛОХО] неизвестное семейство молчит вместо внятной строки")
        rc = 1
    else:
        print("саботаж9 пойман: неизвестное семейство печатает список доступных")
    real_exclusions = list(NOT_APPENDIX)
    NOT_APPENDIX.clear()
    cover_rc = check_sweeps()
    left_probe = uncovered_files()
    NOT_APPENDIX.extend(real_exclusions)
    if not cover_rc or not any(n.startswith("ds_main") for n in left_probe):
        print("[ПЛОХО] лог сессии Qoder не считается непокрытым первичником: мера полноты слепая")
        rc = 1
    else:
        print(f"саботаж10 пойман: без списка исключений мера видит непокрытыми {len(left_probe)} файл(ов)")
    if check_sweeps():
        print("[ПЛОХО] приложение неполное или часть семейств пуста")
        rc = 1
    else:
        print("приложение непустое и полное: семейства дали строки, каталог покрыт")

    probe = ART / "selftest-verify-probe.md"
    probe.write_text("пусто\n", encoding="utf-8")
    if verify(probe, data, rejects, "ru") == 0:
        print("[ПЛОХО] verify пропускает документ без блоков")
        rc = 1
    else:
        print("контроль verify пойман: пустой документ отвергнут")
    if verify(probe, data, rejects) != 2:
        print("[ПЛОХО] verify без --lang что-то проверила: угадывание языка даёт ложный цвет")
        rc = 1
    else:
        print("саботаж15 пойман: verify без --lang отказывает rc=2, а не угадывает язык")
    probe.unlink(missing_ok=True)

    # Состав блоков: зелёный контроль — собранный документ проходит и полный список,
    # и свой поднабор; красные — сброшенный якорь и поднабор, не совпадающий с документом.
    full = ART / "selftest-verify-full.md"
    full_text = markdown(data, rejects, "ru")
    full.write_text(full_text, encoding="utf-8")
    all_names = sorted(verifiable_blocks())
    if verify(full, data, rejects, "ru", all_names):
        print("[ПЛОХО] собранный генератором документ не проходит verify — мера состава врёт")
        rc = 1
    else:
        print("контроль состава: полный документ зелёнен по всем блокам")
    dropped = full_text.replace("<!-- DELTA_STOCK -->", "<!-- GLOSSARY -->", 1)
    full.write_text(dropped, encoding="utf-8")
    if verify(full, data, rejects, "ru", all_names) == 0:
        print("[ПЛОХО] сброшенный якорь DELTA_STOCK прошёл: документ прячет устаревший блок")
        rc = 1
    else:
        print("саботаж12 пойман: сброшенный якорь блока краснеет")
    partial = [n for n in all_names if n != "DELTA_STOCK"]
    full.write_text(full_text, encoding="utf-8")
    if verify(full, data, rejects, "ru", partial) == 0:
        print("[ПЛОХО] --only уже, чем якорей в документе, молчит: список блоков ни на что не опирается")
        rc = 1
    else:
        print("саботаж13 пойман: поднабор блоков не совпадает с якорями документа")
    if verify(full, data, rejects, "ru", ["MASTER_PP", "ДЕТА-КАКОГО-НЕ-БЫВАЕТ"]) != 2:
        print("[ПЛОХО] выдуманный блок в --only не отвергнут: проверка состоялась бы по пустому списку")
        rc = 1
    else:
        print("саботаж14 пойман: выдуманный блок в --only -> rc=2, проверка не считается проведённой")
    full.unlink(missing_ok=True)
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--rejects", default=str(REJECTS))
    ap.add_argument("--lang", choices=("ru", "en"), default=None)
    ap.add_argument("--verify", default="")
    ap.add_argument("--only", default="", help="проверить только эти блоки через запятую "
                                               "(отчёты по форкам не перепечатывают всю сводку)")
    ap.add_argument("--check", action="store_true", help="сверить реестр с первичником")
    ap.add_argument("--sweeps", default="", help="семейство свипов для приложения")
    ap.add_argument("--families", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    # Язык нормализуется сразу: ветка `--sweeps` падала с KeyError: None, когда флаг `--lang`
    # не передан, потому что ниже по файлу fallback стоял только в путях таблиц.
    lang = a.lang or "ru"

    data = load(pathlib.Path(a.data))
    rejects = load(pathlib.Path(a.rejects))["rows"] if pathlib.Path(a.rejects).is_file() else []
    if a.families:
        print("\n".join(sweep_families()))
        return 0
    if a.selftest:
        return selftest(data, rejects)
    if a.sweeps:
        fams = sweep_families() if a.sweeps == "all" else [a.sweeps]
        for i, fam in enumerate(fams):
            if i or a.sweeps == "all":
                print(f"\n### семейство `{fam}`\n")
            print("\n".join(block_sweeps(fam, lang)))
        if a.sweeps == "all":
            print("\n### что не вошло в приложение\n")
            print("\n".join(block_not_appendix(lang)))
        return 0
    if a.check:
        rc = check_primaries(data)
        rc |= check_needle_files(data)
        rc |= check_sweeps()
        rc |= check_bilingual(data, rejects)
        return rc
    if not rejects:
        print(f"[FAIL] нет таблицы отвергнутых рычагов: {a.rejects}")
        return 2
    rc = check_rejects(rejects)
    if rc:
        return rc
    if a.verify:
        only = [x.strip() for x in a.only.split(",") if x.strip()] or None
        return verify(pathlib.Path(a.verify), data, rejects, a.lang, only)
    out = ART / f"tables-{lang}-{DATE}.md"
    ART.mkdir(parents=True, exist_ok=True)
    out.write_text(markdown(data, rejects, lang), encoding="utf-8")
    print(f"таблицы: {out}")
    print(markdown(data, rejects, lang))
    return 0


if __name__ == "__main__":
    sys.exit(main())
