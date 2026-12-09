"""Данные итоговой сетки эволюции (10.11): один JSON, в котором каждая цифра держит первичник.

Зачем отдельный сборщик: `grid_coverage_2026-11-10.py` отвечает на вопрос «что уже снято», а
итоговый документ отвечает на «на сколько быстрее стал форк и где именно q3 догоняет q4». Точки
те же, но им нужно wall-время, число токенов промпта, ncmoe/-ub и привязка `файл:строка`, поэтому
сборщик читает сводку как библиотеку (import по пути), а не пересобирает её парсер второй раз.

Что внутри:
  grid      — оси документа: (движок, модель) x окно; победитель = свежайший (дата, pass),
              при равных — последняя строка файла (grid_run пишет append, перезамер вытесняет);
  q3        — ОСЬ КОДА: UD-IQ3_S 09.11 (движок до фикса Q2_K-MMQ) против 10.11 на build-q3 при
              ОДНОЙ И ТОЙ ЖЕ подписи профиля. Отношение печатается только для чистой пары:
              датный селектор («свежая точка против вчерашней») считал бы множителем и тюнинг
              профиля, поэтому 128k дало бы x18,5 там, где код даёт x10,3;
  q3_profile— ОСЬ ПРОФИЛЯ: внутри build-q3 соседние по времени наборы рычагов (для 128k это
              голый профиль 523,8 -> выровненный 945,1, x1,80). Это отдельная строка таблицы,
              а не свёрнутый множитель;
  ab        — варианты A/B из ab-udalign-128k / ab-udslots-96k (там же строки лога: слоты, стейджинг);
  needles   — сводка игл по сериям (hit/partial, токены, позиция, запуск);
  proven    — для любой цифры путь и строка; `--check` перечитывает строку и сверяет, что
              значение tok/s действительно в ней стоит. Расхождение = rc=1, а не тихая печать.
              Там же гейт осей: пара оси кода с разошедшейся подписью профиля или с одной
              сборкой с обеих сторон — красная, а не «ещё одна цифра».

    python -X utf8 evolution_data_2026-11-10.py            # собрать и напечатать
    python -X utf8 evolution_data_2026-11-10.py --check     # сверить каждую цифру с первичником
    python -X utf8 evolution_data_2026-11-10.py --selftest  # саботаж: битая строка обязана пасть
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
GLM = HERE.parent
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]

# оси итогового документа: строка = (движок, модель), как их классифицирует сводка
AXES = [
    ("strata-fork", "ud-iq3s", "Страта форка, UD-IQ3_S (q3)"),
    ("strata-fork", "heretic-q4km", "Страта форка, heretic Q4_K_M (q4)"),
    ("strata-fork", "hauhaucs-iq4xs", "Страта форка, HauhauCS IQ4_XS (эталон)"),
    ("llama-fork", "ud-iq3s", "llama форка, UD-IQ3_S (q3)"),
    ("llama-fork", "heretic-q4km", "llama форка, heretic Q4_K_M (q4)"),
    ("llama-fork", "hauhaucs-iq4xs", "llama форка, HauhauCS IQ4_XS"),
    ("llama-stock", "k/iq4xs", "llama сток (3cf03257), KAT IQ4_XS"),
    ("strata-stock", "k/q5ks", "Страта сток (146df3c4), KAT Q5_K_S, fp32 KV"),
]
Q3_DATE_BEFORE = "2026-11-09"
Q3_DATE_AFTER = "2026-11-10"
# ряд, на котором меряется фикс: у heretic Q2_K вообще нет слоёв, а HauhauCS — эталон, не ось q3
Q3_FAMILY = "ud-iq3s"
SRC_RE = re.compile(r"\(([\d.]+) tok/s\).*?\(([\d.]+) tok/s\)")


def coverage():
    spec = importlib.util.spec_from_file_location("grid_coverage", HERE / "grid_coverage_2026-11-10.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def seconds_of(row: dict) -> float | None:
    """Страта пишет пару строк: usage (со `seconds`) и engine (`pp/tg`). Берём usage-соседа."""
    if row.get("seconds") is not None:
        return row["seconds"]
    path = pathlib.Path(row["path"])
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    idx = row["line"] - 1
    for delta in (-1, 1):
        j = idx + delta
        if 0 <= j < len(lines) and lines[j].lstrip().startswith("{"):
            try:
                rec = json.loads(lines[j])
            except json.JSONDecodeError:
                continue
            src = rec.get("src")
            if isinstance(src, str) and '"seconds"' in src:
                try:
                    return json.loads(src).get("seconds")
                except json.JSONDecodeError:
                    return None
    return None


def lever_stamp():
    """Парсер стартов движка берётся из мерки рычагов: подпись профиля обязана читаться из тех
    же строк лога, что печатаются глазами, а не из второй копии регулярки."""
    spec = importlib.util.spec_from_file_location(
        "q3_lever_stamp", HERE / "q3_lever_stamp_2026-11-10.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tagged(family: str, date: str, rows: list, cov, ls) -> dict[str, list[dict]]:
    """Точки узла ряда за дату, каждая с подписью профиля из лога стартов.

    Привязка — по pp: строка движка в сводке и `prompt ... (N tok/s)` в логе — одна и та же
    цифра, а времени старта в сводке нет. Точка, которой не нашлось старта (ряд снят другим
    стендом либо pp выведен не из prompt-строки), остаётся с `sig=None` — гейт в `--check`
    считает это красным, а не «нечего сверять».
    """
    out: dict[str, list[dict]] = {}
    for r in rows:
        if (r["engine"], r["model"], r["date"]) != ("strata-fork", family, date):
            continue
        w = r["window"]
        if not w or r.get("pp") is None or cov.prompt_reject(r):
            continue
        e = next((x for x in ls.events(family, w)
                  if x["pp"] is not None and abs(x["pp"] - r["pp"]) < 0.05), None)
        r = dict(r)
        r["build"] = e["build"] if e else None
        r["sig"] = sorted(e["flags"].items()) if e else None
        r["super"] = e["super"] if e else None
        r["when"] = e["when"] if e else None
        out.setdefault(w, []).append(r)
    for w in out:
        out[w].sort(key=lambda r: (r["when"] or "", r["pass"] or 0, r["line"]))
    return out


def changed_of(a: dict, b: dict) -> list[str]:
    """Что именно различает два профиля узла — пофлагово, вместе с super-chunk. Пустое
    значение печатается словом: `- >256` глазами читается как стрелка, и в таблице шага
    теряется различие «флага не было» и «флаг был другим»."""
    fa, fb = dict(a["sig"] or []), dict(b["sig"] or [])
    out = [f"{k}: {fa.get(k, 'нет')}>{fb.get(k, 'нет')}"
           for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k)]
    sa = (a.get("super") or "").removeprefix("super=")
    sb = (b.get("super") or "").removeprefix("super=")
    if sa != sb:
        out.append(f"super-chunk: {sa or 'нет'}>{sb or 'нет'}")
    return out


def q3_axes(cov, rows: list, before: dict, after: dict) -> tuple[list, list]:
    """Расщепление прежней одной оси на две независимые.

    Ось кода (`q3`): в пару к вчерашней точке становится сегодняшняя с ТОЙ ЖЕ подписью
    профиля — отношение мерит только фикс Q2_K-MMQ. Если такой точки нет, отношение не
    публикуется: вчерашний профиль никто не повторял, и цифра была бы суммой двух рычагов.
    Ось профиля (`q3_profile`): соседние по времени наборы рычагов внутри одной сегодняшней
    сборки, то есть ровно то, что при датном селекторе сворачивалось в множителе.
    """
    code, prof = [], []
    for w in WINDOWS:
        b, a = before.get(w) or [], after.get(w) or []
        bb = b[-1] if b else None
        same = [r for r in a if bb and r["sig"] is not None and bb["sig"] is not None
                and r["sig"] == bb["sig"] and r["super"] == bb["super"]]
        pair = same[-1] if same else None
        code.append({"window": w, "before": bb, "after": pair,
                     "ratio": round(pair["pp"] / bb["pp"], 1) if pair and bb and bb["pp"] else None,
                     "in_grid": a[-1] if a else None,
                     "after_profiles": [{"build": r["build"], "sig": r["sig"], "super": r["super"],
                                         "pp": r["pp"]} for r in a]})
        groups: list[dict] = []
        for r in a:
            key = (tuple(r["sig"] or []), r["super"])
            if groups and groups[-1]["key"] == key:
                groups[-1]["to"] = r
            else:
                groups.append({"key": key, "from": r, "to": r})
        for g1, g2 in zip(groups, groups[1:]):
            prof.append({"window": w, "from": g1["to"], "to": g2["to"],
                         "changed": changed_of(g1["to"], g2["to"]),
                         "ratio": round(g2["to"]["pp"] / g1["to"]["pp"], 2)
                                  if g1["to"]["pp"] else None})
    return code, prof


def collect() -> dict:
    cov = coverage()
    rows = cov.rows()
    # Гейт канона промпта: ряд, снятый не на канонической длине master.txt, несопоставим с
    # соседями по ячейке, какой бы приоритет ни выбрал rank(). Без него пересъём #267 (сток
    # llama на 256 токенов ответа шёл 362 411 и 524 288 символов вместо 380 000 и 440 000)
    # давал в ячейке стока 477.4/208.5 вместо 598.3/573.7, и это выглядело как свойство движка.
    off_prompt = [{"engine": r["engine"], "model": r["model"], "window": r["window"],
                   "pp": r["pp"], "answer": r.get("answer"), "file": r["file"],
                   "line": r["line"], "why": cov.prompt_reject(r)}
                  for r in rows if r["window"] and r.get("pp") is not None
                  and cov.prompt_reject(r)]
    # Приоритет точки в ячейке: канон (ответ 256) > длина ответа в первичнике не записана >
    # прочие съёмы. Работает только поверх гейта промпта: сам по себе он выбирал брак.
    def rank(r: dict) -> tuple:
        a = r.get("answer")
        canon = 2 if a == cov.CANON_ANSWER else (1 if a is None else 0)
        return (canon, r["date"], r["pass"] or 0)

    best: dict[tuple[str, str, str], dict] = {}
    for r in rows:
        if not r["window"] or r.get("pp") is None or cov.prompt_reject(r):
            continue
        key = (r["engine"], r["model"], r["window"])
        cur = best.get(key)
        if cur is None or rank(r) >= rank(cur):
            best[key] = r

    grid = []
    for engine, model, label in AXES:
        cells = []
        for w in WINDOWS:
            r = best.get((engine, model, w))
            if r is None:
                cells.append({"window": w, "point": None})
                continue
            r = dict(r)
            r["seconds"] = seconds_of(r)
            cells.append({"window": w, "point": r})
        grid.append({"engine": engine, "model": model, "label": label, "cells": cells})

    # Полка стока: окна ниже рабочих (2k–32k), где стоковая Страта ещё существует. В основную
    # сетку она не входит по определению (fp32 KV кончается на 32k), но строка «Страта сток»
    # без этих точек выглядит прочерком, а не измеренным потолком.
    stock_ladder = []
    for engine, model, label in AXES:
        if not engine.endswith("-stock"):
            continue
        pts = [dict(r, seconds=seconds_of(r)) for (e, m, w), r in best.items()
               if e == engine and m == model and w not in WINDOWS]
        pts.sort(key=lambda r: int(r["window"].rstrip("k")))
        if pts:
            stock_ladder.append({"engine": engine, "model": model, "label": label, "points": pts})

    ls = lever_stamp()
    before = tagged(Q3_FAMILY, Q3_DATE_BEFORE, rows, cov, ls)
    after = tagged(Q3_FAMILY, Q3_DATE_AFTER, rows, cov, ls)
    q3_code, q3_profile = q3_axes(cov, rows, before, after)

    ab = {}
    for path in sorted(SESSION.glob("ab-ud*.jsonl")):
        items = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        ab[path.stem] = {"path": str(path), "variants": items}

    needles = {}
    for n in cov.needles():
        key = f"{n['run']}"
        d = needles.setdefault(key, {"run": key, "total": 0, "hit": 0, "tokens": set(),
                                     "dates": set(), "files": set()})
        d["total"] += 1
        d["hit"] += 1 if n["hit"] else 0
        if n.get("tokens"):
            d["tokens"].add(n["tokens"])
        d["dates"].add(n["date"])
        d["files"].add(n["file"])
    for d in needles.values():
        d["tokens"] = sorted(d["tokens"])
        d["dates"] = sorted(d["dates"])
        d["files"] = sorted(d["files"])

    return {"generated": dt.datetime.now().isoformat(timespec="seconds"),
            "windows": WINDOWS, "canon_answer": cov.CANON_ANSWER,
            "canon_prompt": {w: list(v) for w, v in cov.CANON_PROMPT.items()},
            "grid": grid, "q3": q3_code, "q3_profile": q3_profile,
            "stock_ladder": stock_ladder,
            "ab": ab, "needles": sorted(needles.values(), key=lambda d: d["run"]),
            "off_prompt": off_prompt,
            "points_total": len(rows), "points_unique": len(best)}


def check(data: dict) -> int:
    """Сверка каждой цифры с её строкой первичника. Два формата строк — две меры:
    Страта пишет человекочитаемую строку движка, llama/стоки — JSON с полем `pp`."""
    bad = 0
    checked = 0
    canon = data.get("canon_answer", 256)
    reject = coverage().prompt_reject
    for row in data["grid"]:
        # Стоковую лесенку «канон 256» не касается: её снимали на ответе 64, и требовать 256
        # значило бы требовать ряда, которого нет и который нельзя снять молча. Её требование
        # другое — одна длина ответа на ось, иначе pp в строке сравниваются несопоставимо.
        stock = row["engine"].endswith("-stock")
        lengths = {c["point"].get("answer") for c in row["cells"] if c["point"]}
        lengths.discard(None)
        if stock and len(lengths) > 1:
            print(f"[ОСЬ] {row['label']}: окно снято разными длинами ответа {sorted(lengths)} — "
                  f"pp в этой строке несопоставимы")
            bad += 1
        for cell in row["cells"]:
            p = cell["point"]
            if not p:
                continue
            checked += 1
            why = reject(p)
            if why:
                print(f"[ПРОМПТ] {row['label']} {cell['window']}: в сетку попал ряд вне канона "
                      f"промпта — {why} — {p['file']}:{p['line']}")
                bad += 1
                continue
            if not stock and p.get("answer") is not None and p["answer"] != canon:
                print(f"[КАНОН] {row['label']} {cell['window']}: в сетку попал ряд с ответом "
                      f"{p['answer']} токена вместо {canon} — {p['file']}:{p['line']}")
                bad += 1
                continue
            text = pathlib.Path(p["path"]).read_text(
                encoding="utf-8", errors="replace").splitlines()[p["line"] - 1]
            # обе меры читаются из JSONL-записи: у llama цифра в поле `pp`, у Страты — в строке
            # движка внутри поля `src`; сравнивать «начинается ли с {» нельзя, начинается и то,
            # и другое
            try:
                rec = json.loads(text)
            except json.JSONDecodeError:
                rec = None
            if isinstance(rec, dict) and rec.get("pp") is not None:
                ok = abs(float(rec["pp"]) - float(p["pp"])) < 0.05
            elif isinstance(rec, dict) and isinstance(rec.get("src"), str):
                m = SRC_RE.search(rec["src"])
                ok = bool(m) and m.group(1) == f"{p['pp']}"
            else:
                ok = False
            if not ok:
                print(f"[РАСХОЖДЕНИЕ] {p['path']}:{p['line']} ждали pp={p['pp']}, "
                      f"в строке: {text[:120]}")
                bad += 1
    # Гейт осей q3: «свежее против вчерашнего» само по себе ничего не доказывает. Ось кода
    # держится ровно на двух признаках — совпавшая подпись профиля и РАЗНЫЕ сборки; шаг
    # профиля — наоборот, одинаковая сборка и заведомо разные рычаги. Если пара не прошла,
    # отношение не «странное», а unpublished: отношение считается только когда подпись совпала.
    def fmt_sig(p: dict) -> str:
        return " ".join(f"{k}={v}" for k, v in (p.get("sig") or [])) \
               + (f" {p['super']}" if p.get("super") else "")

    for r in data["q3"]:
        b, a = r["before"], r["after"]
        if r["ratio"] is not None and not (b and a):
            print(f"[ОСЬ] {r['window']}: отношение x{r['ratio']} без пары — считать не из чего")
            bad += 1
        if not (b and a):
            continue
        checked += 1
        for side, p in (("до", b), ("после", a)):
            if p.get("sig") is None:
                print(f"[ПОДПИСЬ] {r['window']} {side}: старт с pp={p['pp']} не найден в логе "
                      f"рычагов — профиль точки нечем сверить, пару публиковать нельзя")
                bad += 1
        if b.get("sig") != a.get("sig") or b.get("super") != a.get("super"):
            print(f"[РЫЧАГ] {r['window']}: пара оси кода снята разными профилями — "
                  f"до [{fmt_sig(b)}] после [{fmt_sig(a)}]; x{r['ratio']} смешал бы две оси")
            bad += 1
        if b.get("build") == a.get("build"):
            print(f"[СБОРКА] {r['window']}: обе точки пары лежат в {b.get('build')} — "
                  f"эффект фикса кода этой парой не измеряется")
            bad += 1
    for s in data["q3_profile"]:
        checked += 1
        # сверяются сборки, а не признак same_build из данных: поле можно переписать, а два
        # пути к exe — нет, и именно на расхождении полей саботаж и обязан ловиться
        if s["from"].get("build") != s["to"].get("build"):
            print(f"[СБОРКА] {s['window']}: шаг профиля идёт {s['from'].get('build')} -> "
                  f"{s['to'].get('build')} — менялся код, это не рычаг профиля")
            bad += 1
        if not s["changed"]:
            print(f"[ШАГ] {s['window']}: {s['from']['pp']} -> {s['to']['pp']} без изменённых "
                  f"рычагов — разброс повтора, а не шаг")
            bad += 1
        if s["ratio"] and s["from"]["pp"] \
                and abs(s["to"]["pp"] / s["from"]["pp"] - s["ratio"]) > 0.02:
            print(f"[ШАГ] {s['window']}: x{s['ratio']} не сходится с "
                  f"{s['from']['pp']} -> {s['to']['pp']}")
            bad += 1
    print(f"проверено цифр: {checked}, расхождений: {bad}")
    return 1 if bad else 0


def selftest() -> int:
    """Контроль меры: подделанная цифра обязана быть поймана, иначе `--check` — пустое утверждение."""
    data = collect()
    points = [c["point"] for row in data["grid"] for c in row["cells"] if c["point"]]
    if not points:
        print("[FAIL] нет ни одной точки — мере нечего сверять")
        return 1
    if check(data) != 0:
        print("[FAIL] на настоящих данных сверка не зелёная — сначала чинить привязки")
        return 1
    forged = json.loads(json.dumps(data))
    victim = [c["point"] for row in forged["grid"] for c in row["cells"] if c["point"]][0]
    victim["pp"] = victim["pp"] + 0.37
    print("саботаж: pp первой точки сдвинут на 0,37")
    rc = check(forged)
    print(f"контроль: {'поймано' if rc == 1 else 'ПРОПУЩЕНО'}")

    # Второй саботаж — ровно тот дефект, который гейт закрывает: в ячейку канона подложен ряд
    # с другой длиной ответа. Если мера на нём зелёная, значит «канон 256» ничего не держит.
    forged2 = json.loads(json.dumps(data))
    victims = [c["point"] for row in forged2["grid"] for c in row["cells"]
               if c["point"] and c["point"].get("answer") == data["canon_answer"]]
    if not victims:
        print("[FAIL] ни одной точки с каноническим ответом — гейту нечего проверять")
        return 1
    victims[0]["answer"] = 64
    print("саботаж: у точки канона ответ подменён на 64 токена")
    rc2 = check(forged2)
    print(f"контроль канона: {'поймано' if rc2 == 1 else 'ПРОПУЩЕНО'}")

    # Третий саботаж — тот ряд, который priority-ранжирование пропускало сам: точка канона по
    # ответу, но снятая на другой длине промпта (как пересъём #267: 524 288 символов вместо
    # 440 000). Если мера на нём зелёная, значит гейт промпта ничего не держит.
    forged3 = json.loads(json.dumps(data))
    v3 = [c["point"] for row in forged3["grid"] for c in row["cells"]
          if c["point"] and row["engine"].endswith("-fork") and c["window"] in data["canon_prompt"]]
    if not v3:
        print("[FAIL] нет форк-точек в окнах с заданным каноном промпта — гейту нечего проверять")
        return 1
    p = v3[0]
    if p.get("chars") is not None:
        p["chars"] = int(p["chars"] * 1.4)
        print(f"саботаж: длине промпта точки задано {p['chars']} символов")
    else:
        p["prompt_tokens"] = int((p.get("prompt_tokens") or 100000) * 0.9)
        print(f"саботаж: длине промпта точки задано {p['prompt_tokens']} токенов")
    rc3 = check(forged3)
    print(f"контроль промпта: {'поймано' if rc3 == 1 else 'ПРОПУЩЕНО'}")

    # Четвёртый саботаж — ровно тот дефект, из-за которого ось разрезана на две: в пару
    # «до/после» попала точка другого профиля. На настоящих данных так выглядело 128k, где
    # датный селектор давал x18,5 вместо x10,3 (остальное дописали att-mb и super-chunk).
    # Пятый — шаг «ось профиля», собранный из разных сборок: он выглядит рычагом, а меряет код.
    victim = next((r for r in data["q3"] if r["before"] and r["after"]
                   and r["before"].get("sig") is not None
                   and r["after"].get("sig") is not None), None)
    if victim is None:
        print("[FAIL] ни одной пары с двумя подписями профиля — гейту рычагов нечего сверять")
        return 1
    forged4 = json.loads(json.dumps(data))
    for r in forged4["q3"]:
        if r["window"] == victim["window"]:
            r["after"]["sig"] = sorted(r["after"]["sig"] + [["att-mb", "999"]])
            break
    print(f"саботаж: узлу {victim['window']} в профиль точки 'после' добавлен рычаг att-mb=999")
    rc4 = check(forged4)
    print(f"контроль подписи профиля: {'поймано' if rc4 == 1 else 'ПРОПУЩЕНО'}")

    rc5 = None
    if data["q3_profile"]:
        forged5 = json.loads(json.dumps(data))
        step = forged5["q3_profile"][0]
        step["to"]["build"] = "build-другая"
        print(f"саботаж: шагу профиля {step['window']} задана другая сборка конца шага")
        rc5 = check(forged5)
        print(f"контроль сборки шага: {'поймано' if rc5 == 1 else 'ПРОПУЩЕНО'}")
    else:
        print("[ПРОПУСК] шагов оси профиля нет — пятому саботажу нечего подкладывать")
    caught = [rc, rc2, rc3, rc4] + ([] if rc5 is None else [rc5])
    return 0 if all(x == 1 for x in caught) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", default=str(SESSION / "evolution-data.json"))
    a = ap.parse_args()

    data = collect()
    if a.selftest:
        return selftest()
    if a.check:
        return check(data)

    pathlib.Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"записей: {data['points_total']}, уникальных точек: {data['points_unique']} -> {a.out}\n")
    for row in data["grid"]:
        cells = [f"{c['point']['pp']:.0f}/{c['point']['tg']:.1f}" if c["point"] else "—"
                 for c in row["cells"]]
        print(f"{row['label']:<40} " + "  ".join(f"{w}:{v}" for w, v in zip(WINDOWS, cells)))
    print("\nось КОДА q3 (UD-IQ3_S, фикс Q2_K-MMQ): отношение есть только там, где рычаги совпали")

    def pp_of(point) -> str:
        return "     —" if not point else f"{point['pp']:8.1f}"

    def sig_of(point) -> str:
        if not point:
            return "нет точки"
        if point.get("sig") is None:
            return "подпись профиля в логе не найдена"
        return f"{point['build']}:: " + " ".join(f"{k}={v}" for k, v in point["sig"]) \
               + (f" {point['super']}" if point.get("super") else "")

    for r in data["q3"]:
        print(f"  {r['window']:<5} {pp_of(r['before'])} pp -> {pp_of(r['after'])} pp "
              f"x{r['ratio'] or '—'}")
        print(f"        до:    {sig_of(r['before'])}")
        print(f"        после: {sig_of(r['after'])}")
        g = r.get("in_grid")
        if g and (not r["after"] or abs(g["pp"] - r["after"]["pp"]) > 0.05):
            print(f"        в сетку ряда попала другая точка: {g['pp']:.1f} pp — см. ось профиля")
    print("\nось ПРОФИЛЯ q3 (одна и та же сборка, различающиеся рычаги):")
    for s in data["q3_profile"]:
        print(f"  {s['window']:<5} {s['from']['pp']:8.1f} -> {s['to']['pp']:8.1f} pp x{s['ratio']}  "
              f"[{', '.join(s['changed'])}]  {s['from']['build']}")
    if not data["q3_profile"]:
        print("  (нет: во всех окнах ряд снят одним профилем)")
    print("\nA/B:")
    for name, blk in data["ab"].items():
        print(f"  {name}: {len(blk['variants'])} вариантов")
        for v in blk["variants"]:
            print(f"    {v.get('variant'):<14} pp={v.get('pp')} tg={v.get('tg')} "
                  f"гибрид={v.get('hybrid')}")
    print("\nиглы:")
    for n in data["needles"]:
        print(f"  {n['run']:<24} {n['hit']}/{n['total']} токены={n['tokens']} даты={n['dates']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
