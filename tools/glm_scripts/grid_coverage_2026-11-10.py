r"""Сканер покрытия замеров: что уже есть в glm/*_session и чего не хватает до полной сетки.

    python -X utf8 grid_coverage_2026-11-10.py            # матрица + список пробелов
    python -X utf8 grid_coverage_2026-11-10.py --json      # то же машиночитаемо

Зачем: точки лежат в файлах четырёх форматов (llama-harness, Strata-harness, стоковые прогоны,
иглы), и на глаз легко объявить «нет точки» там, где она есть, или наоборот взять число из
неподходящего прогона (ncmoe/ub/окно). Поэтому один проход по всем jsonl с классификацией по
полям записи, а не по имени файла: имя только подсказывает, сток это или форк.

Опорные окна — 64k..160k (оси пользователя от 09.11), модели: heretic Q4_K_M (q4), UD-IQ3_S (q3),
HauhauCS IQ4_XS (общая эталонная). Ось собирается из базы модели и кванта, а не из одного слова:
ряды другой квантовки попадают в свою ось (`heretic-q5ks`) и в итоговую сетку не идут.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
# Полка стока: у стоковой Страты KV по умолчанию fp32, поэтому её лесенка кончается на 32k и в
# рабочие окна не попадает. Без этих ключей строка стока не собиралась вообще — CTX2WIN молча
# давал пустое окно, и сводка показывала прочерки там, где первичник есть.
CTX2WIN = {2048: "2k", 4096: "4k", 8192: "8k", 16384: "16k", 24576: "24k", 32768: "32k",
           65536: "64k", 81920: "80k", 98304: "96k", 131072: "128k", 163840: "160k",
           196608: "192k", 262144: "256k"}
# Канон сетки 09.11 — ответ 256 токена. Ряды с другой длиной ответа (сток llama 08.11 снят на 64)
# сопоставимы только внутри своей длины, поэтому длина ответа становится частью ключа точки.
CANON_ANSWER = 256
# Канон промпта по окну: (символов, токенов). Символы — то, до чего режут master.txt, токены —
# во что эта длина превращается после токенизации Страты (у llama счёт расходится на десятки,
# поэтому для токенов допуск шире). Пара нужна потому, что #267 («пересъём стока llama на 256
# токенов ответа») снимал НЕ канонический промпт: на 128k 362 411 символов вместо 380 000, на
# 160k 524 288 вместо 440 000, и его pp (477.4 и 208.5 против 598.3 и 573.7) отличался в разы.
# Приоритет «ответ 256» без этой пары затаскивал именно их в сетку — ряд с не тем промптом
# выглядел как свойство движка.
CANON_PROMPT = {"64k": (190000, 64660), "80k": (230000, 77378), "96k": (260000, 86589),
                "128k": (380000, 121808), "160k": (440000, 139293)}
CHARS_TOL = 0.005    # усечение master.txt — точная операция; допуск только на переносы строк
PTOK_TOL = 0.02      # два токенизатора на ~120k токенов расходятся на единицы-десятки
# сток/форк по пути бинаря в cmd. Имя файла подсказкой быть может, но доказательством уже не
# является: `stock-llama-98304-fork-ub2048.jsonl` (задача #266) — прогон ФОРКА `build-master` на
# стоковом наборе флагов, и по префиксу его 4 точки оседали в строке «llama сток», завышая
# контроль стока (96k: 688.6 там, где сток даёт 619.9).
STOCK_BIN = re.compile(r"build-stock|llama-3cf", re.I)
FORK_BIN = re.compile(r"build-master|llama-master", re.I)
# оси итоговой сетки: (движок, модель) -> как ищем в записях
AXES = [
    ("strata-fork", "heretic-q4km"), ("strata-fork", "ud-iq3s"), ("strata-fork", "hauhaucs-iq4xs"),
    ("llama-fork", "heretic-q4km"), ("llama-fork", "ud-iq3s"), ("llama-fork", "hauhaucs-iq4xs"),
    ("strata-stock", "k/q5ks"), ("llama-stock", "k/iq4xs"),
]
# узнаваемый маркер базы модели -> база; `llmfan46` в путь к файлу входит у всех heretic-рядов,
# поэтому базой он быть не может и в таблицу не внесён
MODEL_HINTS = {"heretic": "heretic", "ud-iq3s": "ud", "udiq3s": "ud",
               "hauhaucs": "hauhaucs", "kat": "kat", "synthetic": "synthetic"}
# Квант -> слаг в имени оси. Имена стоковых линий (`k/...`) сохранены как исторические: их
# читают `evolution_data_2026-11-10.py` и опубликованные таблицы 08–09.11, переименование
# развело бы сводку с первичником ради косметики.
QUANTS = {"Q4_K_M": "q4km", "Q4_K_S": "q4ks", "Q5_K_M": "q5km", "Q5_K_S": "q5ks",
          "Q6_K": "q6k", "Q2_K": "q2k", "Q3_K_M": "q3km", "Q3_K_L": "q3kl", "Q3_K_S": "q3ks",
          "Q4_0": "q4_0", "Q4_1": "q4_1", "Q5_0": "q5_0", "Q5_1": "q5_1", "Q8_0": "q8_0",
          "IQ2_XS": "iq2xs", "IQ3_S": "iq3s", "IQ4_XS": "iq4xs", "IQ4_NL": "iq4nl",
          "BF16": "bf16"}
AXIS_SLUG = {("kat", "Q5_K_S"): "k/q5ks", ("kat", "IQ4_XS"): "k/iq4xs"}
# ищется по имени `.gguf`, а не по всей команде: `-ctk q4_0 -ctv q4_0` — тип KV, а не квант
# весов, и по всей строке он давал ложную «смесь квантов» там, где ряды сняты одним файлом
GGUF_RE = re.compile(r"([\w.+-]+?)\.gguf", re.I)

# Полка окон по осям. У стоковой Страты KV по умолчанию fp32 (~45 КБ/токен), её лесенка физически
# кончается на 32k; требовать от неё 64k+ — значит печатать [НЕТ] там, где дыры нет, а есть потолок
# движка. Ось с своей полкой: пробел считается только внутри неё.
STOCK_LADDER = ["2k", "4k", "8k", "16k", "24k", "32k"]
AXIS_WINDOWS = {("strata-stock", "k/q5ks"): STOCK_LADDER}


def axis_windows(engine: str, model: str) -> list[str]:
    return AXIS_WINDOWS.get((engine, model), WINDOWS)


def native_of(rec: dict, path: pathlib.Path) -> str:
    """Имя модели сток-прогона: `--native` из команды, а если команда его не несёт (Страта
    запускалась через `--config <профиль>`) — из самого профиля. Иначе строка стока остаётся
    без модели и выпадает из оси, а опубликованный квант приходится верить на слово."""
    cmd = " ".join(rec.get("cmd") or [])
    m = re.search(r"--native[= ](\S+)", cmd)
    if m:
        return m.group(1)
    cfg = rec.get("config")
    for cand in (pathlib.Path(cfg) if cfg else None,):
        if cand and cand.exists():
            try:
                args = json.loads(cand.read_text(encoding="utf-8")).get("args") or []
            except (json.JSONDecodeError, OSError):
                continue
            for i, a in enumerate(args):
                if a == "--native" and i + 1 < len(args):
                    return args[i + 1]
    return ""
ENGINE_RE = re.compile(r"prompt (?P<ptok>\d+) tokens = \d+ reused \+ \d+ read in \d+ ms"
                       r" \((?P<pp>[\d.]+) tok/s\), (?P<gen>\d+) generated in \d+ ms"
                       r" \((?P<tg>[\d.]+) tok/s\)")


def quant_of(text: str) -> str:
    """Канонический квант по имени `.gguf` (или по имени профиля, если файла в строке нет).
    Ищутся обе формы: `Q4_K_M` в имени файла и `q4km` в имени профиля — иначе строка Страты
    (`strata-heretic-q4km-96k`) осталась бы без кванта и вся ось пропала бы из матрицы.
    Берётся самое левое вхождение, при равенстве позиций — самое длинное. Пустая строка —
    кванта в первичнике нет."""
    names = GGUF_RE.findall(text) or [text]
    best, pos = "", 10 ** 9
    for n in names:
        low = n.lower()
        for canon, alias in QUANTS.items():
            for form in (canon.lower(), alias):
                i = low.find(form)
                if i >= 0 and (i, -len(canon)) < (pos, -len(best)):
                    best, pos = canon, i
    return best


def model_of(text: str) -> str | None:
    """Ось = база модели + квант. Прежняя таблица `MODEL_WORDS` возвращала готовое имя оси по
    первому найденному слову, поэтому любое упоминание `heretic` становилось осью
    `heretic-q4km` независимо от кванта. Живая проверка llama-рядов 08.11: в одной оси стояли
    `...heretic-Q4_K_M.gguf` (894.8 pp при `-ub 8192`) и `...heretic-Native-MTP-Preserved-
    Q5_K_S.gguf` (58.2 и 46.96 — обвал серии K), и строка «llama-fork heretic-q4km 96k: 47»
    выглядела провалом движка там, где просто лежала другая квантовка."""
    low = text.lower()
    base = next((b for w, b in MODEL_HINTS.items() if w in low), None)
    if not base:
        return None
    q = quant_of(text)
    if not q:
        # если `.gguf` в строке нет, имя модели — это имя профиля или tag, и выдумывать там `-q?`
        # значит своими руками выбросить строку из матрицы; пусть caller решит по fallback
        return f"{base}-q?" if GGUF_RE.search(text) else None
    return AXIS_SLUG.get((base, q)) or f"{base}-{QUANTS[q]}"


def prompt_reject(r: dict) -> str:
    """Пусто — ряд на каноническом промпте; иначе причина, почему его pp несопоставим с соседями.
    Окна вне CANON_PROMPT (полка стока 2k–32k, гейтовый 4k) не проверяются: своего канона там
    не задавали, а выдумывать его задним числом — значит решить вопрос до анализа."""
    w = r.get("window")
    if w not in CANON_PROMPT:
        return ""
    wc, wp = CANON_PROMPT[w]
    chars, ptok = r.get("chars"), r.get("prompt_tokens")
    if isinstance(chars, int) and abs(chars - wc) > wc * CHARS_TOL:
        return f"промпт {chars} символов вместо канона {wc}"
    if isinstance(ptok, int) and abs(ptok - wp) > wp * PTOK_TOL:
        return f"промпт {ptok} токенов вместо канона {wp}"
    return ""


def class_of(rec: dict, path: pathlib.Path) -> tuple[str, str]:
    """(класс, чем определено). Поле `engine` первичника решает движок, путь бинаря — сток/форк;
    префикс имени файла остаётся последней подсказкой, когда ни того ни другого в записи нет."""
    cmd = " ".join(str(x) for x in (rec.get("cmd") or []))
    if FORK_BIN.search(cmd):
        stock, why = False, "бинарь форка в cmd"
    elif STOCK_BIN.search(cmd):
        stock, why = True, "стоковый бинарь в cmd"
    else:
        stock = path.name.startswith("stock-")
        why = "префикс имени файла"
    eng = str(rec.get("engine") or "").lower()
    if eng == "strata" or (not eng and "cfg" in rec):
        return ("strata-stock" if stock else "strata-fork"), why
    return ("llama-stock" if stock else "llama-fork"), why


def rows() -> list[dict]:
    out = []
    for path in sorted(GLM.glob("2026-*_session/*.jsonl")):
        # дата снятия = каталог сессии: без неё «победитель» выбирается по алфавиту файла и
        # вчерашняя (докфиксная) точка тихонько выдаётся за сегодняшнюю
        date = path.parent.name[:10]
        # номер строки нужен итоговой сетке: каждая цифра в docs/ обязана нести файл:строку:поле
        for lineno, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            line = raw.strip()
            if not line.startswith("{"):
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            win = rec.get("window") or CTX2WIN.get(rec.get("ctx"), "")
            if "src" in rec and "cfg" in rec:                       # harness Страты
                eng = ENGINE_RE.search(rec["src"])
                if not eng:
                    continue
                slug = rec["cfg"][len("strata-"):]
                for w in WINDOWS:
                    if slug.endswith("-" + w):
                        slug, win = slug[: -len(w) - 1], w
                out.append({"engine": "strata-fork", "model": model_of(slug) or slug, "window": win,
                            "pp": float(eng.group("pp")), "tg": float(eng.group("tg")),
                            "answer": int(eng.group("gen")),
                            "prompt_tokens": int(eng.group("ptok")), "chars": rec.get("chars"),
                            "pass": rec.get("pass"), "file": path.name, "date": date,
                            "path": str(path), "line": lineno})
            elif "pp" in rec and "tag" in rec:                       # harness llama / стоки
                kind, by = class_of(rec, path)
                src = (rec.get("model_path") or " ".join(rec.get("cmd", [])) or rec.get("tag", ""))
                model = model_of(src) or model_of(native_of(rec, path)) or (rec.get("family") or "?")
                out.append({"engine": kind, "model": model,
                            "window": win, "pp": rec.get("pp"), "tg": rec.get("tg"),
                            "answer": rec.get("completion_tokens") or rec.get("n_predict"),
                            "pass": rec.get("pass"), "file": path.name, "date": date,
                            "path": str(path), "line": lineno, "seconds": rec.get("seconds"),
                            "prompt_tokens": rec.get("prompt_n") or rec.get("prompt_tokens"),
                            "chars": rec.get("chars"), "classified_by": by,
                            "ncmoe": rec.get("ncmoe"), "ub": rec.get("ub"), "tag": rec.get("tag")})
    return out


def needles() -> list[dict]:
    out = []
    for path in sorted(GLM.glob("2026-*_session/*.jsonl")):
        if "needle" not in path.name:
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "hit" not in rec:
                continue
            # Метка серии: у Страты окно уже вшито в `engine` ("ud-iq3s-96k"), у llama оно в
            # поле `window`, а в сериях 05.11 нет ни того ни другого и опознаватель один —
            # имя файла (needle-128k-base, needle-end-96k). Без этого 16 записей 05.11
            # склеивались в группу "?" с пятью разными длинами промпта в одной строке таблицы.
            run = (rec.get("engine") or rec.get("series") or rec.get("cfg")
                   or rec.get("model") or path.stem)
            if rec.get("window") and rec["window"] not in run:
                run = f"{run} {rec['window']}"
            out.append({"run": run, "tokens": rec.get("tokens"),
                        "position": rec.get("position"), "hit": rec.get("hit"),
                        "file": path.name, "date": path.parent.name[:10]})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    data = rows()
    if not data:
        print("[FAIL] ни одной записи — мера не состоялась")
        return 1

    best: dict[tuple[str, str, str], dict] = {}
    off_prompt: list[tuple[dict, str]] = []
    for r in data:
        if not r["window"] or r["pp"] is None:
            continue
        why = prompt_reject(r)
        if why:
            off_prompt.append((r, why))
            continue
        key = (r["engine"], r["model"], r["window"])
        cur = best.get(key)
        # `>=`, а не `>`: grid_run.py ОТКРЫВАЕТ файл в режиме append, поэтому перезамер того же
        # дня и того же прохода лежит строкой позже и обязан вытеснить прежнюю точку. При `>`
        # отозванная (недотюненная) точка 128k осталась бы «победителем» тихой ничьей.
        if cur is None or (r["date"], r["pass"] or 0) >= (cur["date"], cur["pass"] or 0):
            best[key] = r

    if a.json:
        print(json.dumps({"points": [dict(v) for v in best.values()],
                          "needles": needles()}, ensure_ascii=False))
        return 0

    print(f"записей всего: {len(data)}, уникальных точек: {len(best)}\n")
    for engine, model in AXES:
        cells = []
        for w in axis_windows(engine, model):
            r = best.get((engine, model, w))
            cells.append(f"{w}: " + ("—" if not r else f"{r['pp']:.0f}/{r['tg']:.1f}"))
        tag = " [своя полка окон]" if (engine, model) in AXIS_WINDOWS else ""
        print(f"{engine:<13} {model:<16}{tag} " + "  ".join(cells))

    print("\nвсе найденные точки (движок/модель/окно -> pp/tg, дата, файл):")
    for (engine, model, w), r in sorted(best.items()):
        print(f"  {engine:<13} {model:<18} {w:<5} pp={r['pp']:<8.1f} tg={r['tg']:<6.1f} "
              f"pass={r['pass']} {r['date']} {r['file']}")

    unk = sorted({(e, m) for (e, m, _w) in best if m.endswith("-q?")})
    if unk:
        print("\nряды без распознанного кванта (в осях они помечены `q?`, в сетку не пущены):")
        for e, m in unk:
            src = sorted({f"{r['file']}:{r['line']}" for (en, mo, _), r in best.items()
                          if en == e and mo == m})
            print(f"  [КВАНТ] {e} {m}: {', '.join(src[:6])}")

    print("\nпробелы и устаревшее по осям итоговой сетки:")
    today = dt.date.today().isoformat()
    for engine, model in AXES:
        for w in axis_windows(engine, model):
            r = best.get((engine, model, w))
            if r is None:
                print(f"  [НЕТ]    {engine} {model} {w}")
            elif engine == "strata-fork" and model in ("ud-iq3s", "heretic-q4km") \
                    and r["date"] < today:
                print(f"  [УСТАРЕЛО] {engine} {model} {w}: снято {r['date']}, а фикс MMQ собран 10.11")
    for (engine, model), shelf in AXIS_WINDOWS.items():
        if any(best.get((engine, model, w)) for w in shelf):
            print(f"  [ПОТОЛОК] {engine} {model}: снято до {shelf[-1]} включительно; окна "
                  f"{', '.join(WINDOWS)} вне полки — у стока KV fp32, дальше не влезает. "
                  f"Это потолок движка, а не дыра съёмки")

    print(f"\nряды вне канона промпта (в сетку не пущены, {len(off_prompt)}):")
    for r, why in sorted(off_prompt, key=lambda x: (x[0]["engine"], x[0]["model"], x[0]["window"])):
        print(f"  [ПРОМПТ] {r['engine']} {r['model']} {r['window']}: {why}; "
              f"pp={r['pp']:.1f} ответ={r.get('answer')} — {r['file']}:{r['line']}")

    print("\nиглы:")
    nd = needles()
    by_run: dict[str, list] = {}
    for n in nd:
        by_run.setdefault(str(n["run"]), []).append(n)
    for run, items in sorted(by_run.items()):
        hits = sum(1 for i in items if i["hit"])
        toks = sorted({i["tokens"] for i in items})
        print(f"  {run:<28} {hits}/{len(items)} hits tokens={toks} файлов={len({i['file'] for i in items})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
