#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка скелета свода с фактическими артефактами сеанса.

Проверяет три вещи:
  1) инвентарь - каждое имя *.jsonl, названное в скелете, действительно существует
     (а каждое помеченное "файла нет" действительно отсутствует);
  2) счётчики - число строк и распределение окон в форк-журналах, число записей
     в сводке stock_grid_table.py, флаги и модель в campo стоковых точек;
  3) числа - каждое измерение в тексте скелета (МиБ/ГиБ/токенов/строк/%/pp) должно
     читаться в первичнике сеанса; невыдуманные цифры - требование заказчицы.

--selftest портит копию скелета (цифра без первичника и счётчик файлов) и обязана
это поймать: иначе проверка пустая.
"""

import collections
import json
import os
import re
import shutil
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HARNESS = r"C:\Projects\Strata-3060Ti\harness"
GLM = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
UNIT_RE = re.compile(r"(\d[\d.]*)\s*(МиБ|ГиБ|токенов|токена|строк|строки|строка|процентов|%|мс|подряд)")
DEC_RE = re.compile(r"\b\d{2,}\.\d+\b")
DIGITS_RE = re.compile(r"\d[\d ]*\d|\d")
JSONL_RE = re.compile(r"[A-Za-z0-9_<>.%-]+\.jsonl")

# Что скелет обязан утверждать про форк-журналы: файл -> {окно: число строк}.
ROW_CLAIMS = {
    "grid-hereticq4km-2026-11-08.jsonl": {"64k": 5, "80k": 3, "96k": 3, "128k": 3, "160k": 3},
    "grid-hauhaucsiq4xs-2026-11-08.jsonl": {"64k": 6, "96k": 6, "160k": 6},
    "grid-heretic-q4km-2026-11-08.jsonl": {"64k": 1, "80k": 1, "96k": 1, "128k": 1},
    "stock-llama-65536-stock-gpu.jsonl": None,   # проверка: ровно 2 строки, 45954 и 64651
}
# Файлы, которые скелет помечает как неснятые.
SHOULD_BE_ABSENT = ["stock-strata-40960-grid.jsonl", "grid-katiq4xs-2026-11-08.jsonl"]
SHOULD_BE_EMPTY = ["grid-llmfanq5-2026-11-08.jsonl"]          # Страта-форк: прогон не дошёл
LIVE_LLAMA_FORK = ["grid-llmfan-q5-2026-11-08.jsonl"]         # llama-форк: пишется прямо сейчас
# Якоря, под которые в сеансе нет первичника: если вернутся - проверка обязана упасть.
FORBIDDEN = ["llama-bench-ik-iq4xs-base.log", "7800.8", "489.00"]

STOCK_GPU_FLAGS = ["-ngl", "99", "--n-cpu-moe", "30", "-ctk", "q4_0", "-ctv", "q4_0",
                   "-fa", "on", "-b", "2048", "-ub", "2048", "-t", "6", "-tb", "8"]

# Проверяемый скелет не имеет права попадать в корпус первичников: иначе любая
# выдуманная в нём цифка подтверждает сама себя и контроль становится пустым.
SKELETON = "grid-2026-11-08-skeleton.md"


def rows_of(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def corpus_numbers(session):
    """Множество чисел и слитый текст первичников сеанса (без самого скелета)."""
    nums, chunks = set(), []
    files = [f for f in os.listdir(session)
             if f.endswith((".md", ".log", ".jsonl", ".txt")) and f != SKELETON]
    for f in files:
        try:
            text = open(os.path.join(session, f), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        chunks.append(text)
        for run in DIGITS_RE.findall(text):
            norm = run.replace(" ", "")
            for cand in {norm, norm.split(".")[0], norm.split(".")[-1] if "." in norm else norm}:
                if cand.isdigit():
                    nums.add(int(cand))
    return nums, "\n".join(chunks)


def check_inventory(session, skel, out):
    bad = 0
    names = set(JSONL_RE.findall(skel))
    for name in sorted(names):
        if "<" in name:
            continue
        line = next((l for l in skel.splitlines() if name in l), "")
        exists = os.path.exists(os.path.join(session, name))
        claims_absent = "файла нет" in line or "не снято" in line or "0 байт" in line
        if claims_absent and exists and os.path.getsize(os.path.join(session, name)):
            out.append("  FAIL назван неснятым, но существует: %s" % name)
            bad += 1
        elif not claims_absent and not exists:
            out.append("  FAIL назван как артефакт, файла нет: %s" % name)
            bad += 1
    for name in SHOULD_BE_ABSENT:
        if os.path.exists(os.path.join(session, name)):
            out.append("  FAIL должен отсутствовать, но появился: %s" % name)
            bad += 1
    for name in SHOULD_BE_EMPTY:
        p = os.path.join(session, name)
        if os.path.exists(p) and os.path.getsize(p):
            out.append("  FAIL должен быть 0 байт, а в нём %d: %s" % (os.path.getsize(p), name))
            bad += 1
    return bad


def check_counters(session, skel, out):
    bad = 0
    n_jsonl = len([f for f in os.listdir(session) if f.endswith(".jsonl")])
    claimed = re.search(r"в (\d+) изученных JSONL", skel)
    if not claimed:
        out.append("  FAIL в скелете нет счётчика JSONL-артефактов для сверки")
        bad += 1
    elif int(claimed.group(1)) != n_jsonl:
        out.append("  FAIL скелет говорит «%s изученных JSONL», а в каталоге %d"
                   % (claimed.group(1), n_jsonl))
        bad += 1
    else:
        out.append("  OK  инвентарь: %d JSONL, столько же названо в скелете" % n_jsonl)

    withmem = [f for f in os.listdir(session) if f.endswith(".jsonl")
               and re.search(r"\"(ram|vram|[a-z_]*memory[a-z_]*)\"",
                             open(os.path.join(session, f), encoding="utf-8",
                                  errors="replace").read(), re.I)]
    if withmem:
        out.append("  FAIL поле памяти нашлось в %r - колонка RAM/VRAM больше не «нет поля»" % withmem)
        bad += 1
    else:
        out.append("  OK  поля памяти нет ни в одном JSONL - «нет поля» честно")

    for name, want in ROW_CLAIMS.items():
        path = os.path.join(session, name)
        rows = rows_of(path)
        if want is None:
            got = sorted(r["prompt_tokens"] for r in rows)
            if [int(x) for x in got] != [45954, 64651]:
                out.append("  FAIL %s: prompt_tokens %s, ждалось [45954, 64651]" % (name, got))
                bad += 1
            else:
                out.append("  OK  %s: 2 строки, 45954 и 64651 токенов" % name)
            continue
        hist = collections.Counter(str(r.get("window")) for r in rows)
        if dict(hist) != want:
            out.append("  FAIL %s: окна %s, скелет обещает %s" % (name, dict(sorted(hist.items())), want))
            bad += 1
        else:
            out.append("  OK  %s: %s" % (name, ", ".join("%s=%d" % kv for kv in sorted(want.items()))))

    ll = rows_of(os.path.join(session, "grid-heretic-q4km-2026-11-08.jsonl"))
    seq = [(r["window"], r["ub"], int(round(r["pp"]))) for r in ll]
    want_seq = [("64k", 2048, 92), ("80k", 2048, 58), ("96k", 8192, 895), ("128k", 8192, 141)]
    if seq != want_seq:
        out.append("  FAIL последовательность ub/pp в grid-heretic-q4km: %s, ждалось %s" % (seq, want_seq))
        bad += 1
    else:
        out.append("  OK  ub/pp лестницы llama-форка: 92 -> 58 -> 895 -> 141 при ub 2048/2048/8192/8192")

    table = os.path.join(session, "stock-grid-table-2026-11-08.md")
    tline = open(table, encoding="utf-8", errors="replace").read()
    m = re.search(r"Разобрано записей: (\d+) \(успешных (\d+), с ошибкой (\d+)\), "
                  r"пропущено нераспарсенных строк: (\d+)", tline)
    if not m:
        out.append("  FAIL в своде не читается счётчик записей")
        bad += 1
    else:
        parsed, ok, err, raw = (int(x) for x in m.groups())
        out.append("  OK  свод: %d записей = %d успешных + %d с ошибкой, нераспарсенных %d"
                   % (parsed, ok, err, raw))
        for n in (ok, err, raw):
            if str(n) not in skel:
                out.append("  FAIL скелет не называет число %d из свода" % n)
                bad += 1

    d160 = rows_of(os.path.join(session, "stock-llama-163840-stock-gpu.jsonl"))[0]
    frac = d160["prompt_tokens"] / float(d160["ctx"])
    exact, bucket = round(100 * frac, 1), int(round(frac / 0.02) * 2)   # как fill_bucket
    exact_s, bucket_s = "%g %% окна" % exact, "%d %% окна" % bucket
    out.append("  INFO 160k: %d токенов из %d = %s, корзина меры - %s"
               % (d160["prompt_tokens"], d160["ctx"], exact_s, bucket_s))
    for label, needle in (("точное заполнение", exact_s), ("корзина меры", bucket_s)):
        if needle not in skel:
            out.append("  FAIL скелет не называет %s 160k (%s)" % (label, needle))
            bad += 1
    if not any(bucket_s in l for l in tline.splitlines() if "163840" in l):
        out.append("  FAIL свод не печатает %s для 163840 - корзину пересчитать по мере" % bucket_s)
        bad += 1
    return bad


def check_sources(session, skel, out):
    bad = 0
    grid_run = open(os.path.join(HARNESS, "scripts", "grid_run.py"), encoding="utf-8",
                    errors="replace").read()
    llama_grid = open(os.path.join(GLM, "scripts", "llama_grid.py"), encoding="utf-8",
                      errors="replace").read()
    if 'a.family.replace("-", "")' not in grid_run:
        out.append("  FAIL grid_run.py больше не срезает дефисы - правило имени файла поменялось")
        bad += 1
    if 'f"grid-{a.family}-' not in llama_grid:
        out.append("  FAIL llama_grid.py больше не пишет имя с дефисами")
        bad += 1
    for who, text in (("grid_run.py", grid_run), ("llama_grid.py", llama_grid)):
        if who not in skel:
            out.append("  FAIL скелет не называет мерку %s, которая пишет этот журнал" % who)
            bad += 1

    bat = open(os.path.join(HARNESS, "scripts", "run-stock-strata-iq4xs.bat"),
               encoding="utf-8", errors="replace", newline="")
    body = bat.read()
    wins = re.findall(r"call :point (\d+)", body)
    if wins != ["2048", "4096", "8192", "16384", "24576", "32768", "40960"]:
        out.append("  FAIL лесенка окон в run-stock-strata-iq4xs.bat: %s" % wins)
        bad += 1
    else:
        out.append("  OK  лесенка iq4xs: 2048..40960, семь точек")
    for n in wins:
        if n not in skel:
            out.append("  FAIL окно %s из лесенки не названо в скелете" % n)
            bad += 1

    gpu = rows_of(os.path.join(session, "stock-llama-98304-stock-gpu.jsonl"))[0]["cmd"]
    cpu = rows_of(os.path.join(session, "stock-llama-98304-stock-cpu.jsonl"))[0]["cmd"]
    missing = [f for f in STOCK_GPU_FLAGS if f not in gpu]
    if missing:
        out.append("  FAIL в cmd стока llama нет флагов %r - строка лончера поменялась" % missing)
        bad += 1
    if "-ngl" in cpu or "-t" not in cpu:
        out.append("  FAIL cpu-точка перестала быть чистой CPU: %s" % cpu[-8:])
        bad += 1
    models = set()
    for f in sorted(os.listdir(session)):
        if f.startswith("stock-llama-") and f.endswith(".jsonl"):
            for r in rows_of(os.path.join(session, f)):
                c = r["cmd"]
                models.add(c[c.index("-m") + 1].split("\\")[-1])
    if len(models) != 1:
        out.append("  FAIL в stock-llama точках разное семейство моделей: %s" % sorted(models))
        bad += 1
    else:
        out.append("  OK  все stock-llama точки на одной модели: %s" % sorted(models)[0])
    return bad


def check_no_invented_numbers(session, skel, out):
    bad = 0
    nums, corpus_text = corpus_numbers(session)
    for forbidden in FORBIDDEN:
        if forbidden in skel:
            out.append("  FAIL якорь без первичника вернулся в текст: %s" % forbidden)
            bad += 1
    misses = []
    scan_text = re.sub(r"(?<=\d) (?=\d{3}(?:\D|$))", "", skel)   # «139 272» -> «139272»
    for m in UNIT_RE.finditer(scan_text):
        value = int(m.group(1).replace(".", ""))
        if m.group(2) in ("строк", "строки", "строка") and value <= 24:
            continue                      # счётчики строк проверяются явно выше
        if value in nums or value <= 100:
            continue
        misses.append((value, m.group(2), scan_text[max(0, m.start() - 46):m.end()]))
    for m in DEC_RE.finditer(scan_text):
        if round(float(m.group(0))) in nums or m.group(0) in corpus_text:
            continue
        misses.append((m.group(0), "pp/tg", scan_text[max(0, m.start() - 46):m.end()]))
    if misses:
        for value, unit, ctx in misses:
            out.append("  FAIL число %s %s без первичника :: ...%s"
                       % (value, unit, ctx.replace("\n", " ")))
        bad += len(misses)
    else:
        out.append("  OK  все измерения скелета читаются в первичниках сеанса")
    return bad


def sabotage(session, out):
    """Портим копию скелета: цифра без первичника и битый счётчик обязаны быть пойманы.

    Каждый контроль проверяется отдельно: если один из них сдохнет, а другой сработает,
    «bad > 0» всё равно даст зелёный - это и есть пустой тест.
    """
    src = os.path.join(session, SKELETON)
    tmp = tempfile.mkdtemp(prefix="cgs_")
    shutil.copy(src, tmp)
    for f in os.listdir(session):
        if f.endswith((".jsonl", ".log", ".txt")) or (f.endswith(".md") and f != SKELETON):
            shutil.copy(os.path.join(session, f), tmp)
    path = os.path.join(tmp, SKELETON)
    text = open(path, encoding="utf-8").read()
    text += "\nОпора свода: 9 999 999 МиБ и 999 999 строк.\n"
    text = re.sub(r"в \d+ изученных JSONL", "в 7 изученных JSONL", text)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    cnt, num = [], []
    bad_cnt = check_counters(tmp, text, cnt)
    bad_num = check_no_invented_numbers(tmp, text, num)
    shutil.rmtree(tmp, ignore_errors=True)
    out.extend("      (саботаж) " + l for l in cnt + num if l.strip().startswith("FAIL"))
    shot = {"счётчик файлов": any("изученных JSONL" in l for l in cnt),
            "число без первичника": any("9999999" in l for l in num)}
    for what, fired in shot.items():
        out.append("  саботаж %-20s : %s" % (what + ":", "поймано" if fired else "НЕ поймано"))
    return 0 if all(shot.values()) else 1


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    session = args[0] if args else os.path.join(GLM, "2026-11-08_session")
    selftest = "--selftest" in sys.argv
    src = os.path.join(session, SKELETON)
    if not os.path.exists(src):
        print("ПРОВАЛ: нет скелета", src)
        return 2
    skel = open(src, encoding="utf-8", errors="replace").read()
    out = []
    bad = 0
    for title, fn in (("инвентарь файлов", check_inventory),
                      ("счётчики и строки", check_counters),
                      ("первичники флагов и имён", check_sources)):
        out.append("== %s ==" % title)
        bad += fn(session, skel, out)
    out.append("== числа без первичника ==")
    bad += check_no_invented_numbers(session, skel, out)
    if selftest:
        out.append("== саботаж ==")
        bad += sabotage(session, out)
    print("\n".join(out))
    print("\nсверка скелета: %s (проблем %d)" % ("OK" if bad == 0 else "ЕСТЬ ЗАМЕЧАНИЯ", bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
