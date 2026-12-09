#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Находка 104: два живых носителя обещали число FPS на снимке, первичник этого не допускает.

Замер по кэшированному первичнику v6.8.0 (gta4_reshade_v680_runtime.cpp):
  строки 751-752 - запись снимка происходит в on_present до отрисовки интерфейса;
  строка 763     - draw_gui идёт ПОСЛЕ save_screenshot в той же функции;
  строки 765-766 - снимок с интерфейсом пишется отдельным файлом с суффиксом Overlay и требует
                   флага SaveOverlayShot (строка 1066) плюс открытого оверлея;
  ReShade.ini в игре - SaveOverlayShot=0 (замер строки 1066 в кэше, значение - из боевого ini).
Рисование самого счётчика в этом файле не встречается (ноль строк с подстрокой fps), поэтому
«счётчик попадает в кадр» остаётся непроверенным, а обещать его в инструкции нельзя.

Режимы: --check (по умолчанию) | --apply | --selftest
"""
import hashlib
import io
import os
import re
import sys

BS = chr(92)
HERE = os.path.dirname(os.path.abspath(__file__))
SES = os.path.abspath(os.path.join(HERE, "..", "2026-12-01_session"))
GAME = "F:" + BS + "Games" + BS + "GTA4"

ACC = os.path.join(HERE, "gta4_acceptance.py")
INSTR = os.path.join(GAME, "GTA4_ZAPUSK_I_PROVERKA.txt")

# --- носитель A: печать блока 6) в --stage (файл с LF) ---
A_OLD = r'''    "6) три точки FPS (шаг 7.2): плотная улица Манхэттена / парк / метро. Счётчик ReShade виден без\n"
    "   оверлея, потому что генератор кладёт `[OVERLAY] ShowFPS=1` (по умолчанию 2 = только с открытым\n"
    "   оверлеем, а клавиши переключения FPS в 6.8.0 нет); своим счётчиком тоже можно. Каждая точка - число\n"
    "   ИЛИ снимок по Ctrl+F12 в этой точке: счётчик нарисован в кадре, поэтому три числа снимаются с трёх\n"
    "   снимков глазами (моим - по файлу PNG), а не только со слов",'''

A_NEW = r'''    "6) три точки FPS (шаг 7.2): плотная улица Манхэттена / парк / метро. Счётчик ReShade виден без\n"
    "   оверлея, потому что генератор кладёт `[OVERLAY] ShowFPS=1` (по умолчанию 2 = только с открытым\n"
    "   оверлеем, а клавиши переключения FPS в 6.8.0 нет); своим счётчиком тоже можно. Число снимается\n"
    "   глазами с монитора: файл снимка пишется до отрисовки интерфейса (первичник 6.8.0, on_present),\n"
    "   а снимок с интерфейсом требует SaveOverlayShot=1 - в боевом ini там 0, так что три снимка\n"
    "   закрывают картинку шага 7.1, а не числа",'''

# --- носитель B: инструкция в корне игры (файл с CRLF) ---
B1_OLD = '''   видны туннели). Число кадров в углу включено и видно само. Два способа на выбор:
   - нажимай Ctrl+F12 в каждой точке - получится три снимка, я открою их сама и сниму числа;
   - или просто напиши три числа.
   Снимки надёжнее: по ним видно и картинку, и счётчик. Если счётчика нет - напиши "нет числа",
   это тоже результат.'''

B1_NEW = '''   видны туннели). Число кадров в углу включено и видно само на мониторе. В каждой точке - два шага:
   - Ctrl+F12 - снимок: по нему я скажу, видна ли картинка (числа кадров на снимке нет, почему -
     в разделе про RDP ниже);
   - число со счётчика вписать в файл-шаблон (путь в конце этого файла) или написать мне.
   Если счётчика на мониторе нет - напиши "нет числа", это тоже результат.'''

B2_OLD = '''файлы, пересобрать переключатель. То есть всё, кроме нажатия клавиш в живом окне. Число кадров по
снимку не считается - снимок это один кадр, а не скорость. FPS берутся с экранного счётчика.'''

B2_NEW = '''файлы, пересобрать переключатель. То есть всё, кроме нажатия клавиш в живом окне. Почему числа
кадров нет на снимке (первичник ReShade 6.8.0): файл снимка пишется в on_present до отрисовки
интерфейса, а отдельный снимок с интерфейсом требует флага SaveOverlayShot=1 и открытого окна
оверлея - в боевом ReShade.ini там стоит 0. Поэтому FPS - только глазами с экранного счётчика,
а снимки отвечают за картинку.'''

EDITS = (
    (ACC, A_OLD, A_NEW, "LF"),
    (INSTR, B1_OLD.replace(chr(10), chr(13) + chr(10)), B1_NEW.replace(chr(10), chr(13) + chr(10)), "CRLF"),
    (INSTR, B2_OLD.replace(chr(10), chr(13) + chr(10)), B2_NEW.replace(chr(10), chr(13) + chr(10)), "CRLF"),
)

# склейка кириллица-точка-латиница и обратно: тот же класс, что в каноне
RU = chr(0x0410) + "-" + chr(0x042F) + chr(0x0430) + "-" + chr(0x044F) + chr(0x0401) + chr(0x0451)
DOT = chr(92) + "."
GLUE = re.compile("[" + RU + "]" + DOT + "[A-Za-z]|[A-Za-z]" + DOT + "[" + RU + "]")
CJK = re.compile("[" + chr(0x3040) + "-" + chr(0x30FF) + chr(0x4E00) + "-" + chr(0x9FFF) +
                 chr(0xAC00) + "-" + chr(0xD7AF) + "]")


def md5(b):
    return hashlib.md5(b).hexdigest()


def load(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def sanity(new):
    """Правка обязана быть чистой: без иероглифов и без склейки кириллицы с латиницей через точку."""
    bad = []
    if CJK.search(new):
        bad.append("CJK-символ в новом тексте")
    if GLUE.search(new):
        bad.append("склейка через точку: " + ", ".join(GLUE.findall(new)[:3]))
    return bad


def eol_ok(text, eol):
    """Инвариант носителя: в CRLF-файле каждый CR парный, в LF-файле CR нет вовсе (находка 82)."""
    crlf = chr(13) + chr(10)
    if eol == "CRLF":
        return text.count(chr(13)) == text.count(crlf)
    return text.count(chr(13)) == 0


def check(apply=False):
    problems = 0
    for path, old, new, eol in EDITS:
        if not os.path.exists(path):
            print("НЕТ НОСИТЕЛЯ: %s" % path)
            problems += 1
            continue
        raw = load(path)
        cr_before = raw.count(chr(13))
        n_old, n_new = raw.count(old), raw.count(new)
        print("%s [%s] md5=%s" % (os.path.basename(path), eol, md5(raw.encode("utf-8"))))
        print("   якорь: вхождений %d | уже внесено: %d" % (n_old, n_new))
        if not eol_ok(raw, eol):
            print("   ОТКАЗ: носитель не соответствует своему EOL (CR=%d)" % cr_before)
            problems += 1
            continue
        for msg in sanity(new):
            print("   ЧИСТОТА: %s" % msg)
            problems += 1
        if n_new and not n_old:
            print("   уже внесено - пропуск (идемпотентность)")
            continue
        if n_old != 1:
            print("   ОТКАЗ: якорь должен встречаться ровно один раз")
            problems += 1
            continue
        if not apply:
            print("   готово к внесению (режим --check ничего не пишет)")
            continue
        out = raw.replace(old, new)
        if out.count(new) != 1 or out.count(old) != 0:
            print("   ОТКАЗ: после замены предикат не выполнен")
            problems += 1
            continue
        if not eol_ok(out, eol):
            print("   ОТКАЗ: правка портит переводы строк (CR=%d, было %d)" % (out.count(chr(13)), cr_before))
            problems += 1
            continue
        data = out.encode("utf-8")
        with open(path, "wb") as f:
            f.write(data)
        print("   внесено: %d Б -> %d Б, md5 %s -> %s" % (
            len(raw.encode("utf-8")), len(data), md5(raw.encode("utf-8")), md5(data)))
    print("\nИТОГ: проблем %d" % problems)
    return 1 if problems else 0


def probe(path, old, new, eol, apply=False):
    """Один проход переносчика на указанном носителе: тот же код, что у боевой правки."""
    global EDITS
    saved = EDITS
    EDITS = ((path, old, new, eol),)
    try:
        return check(apply=apply)
    finally:
        EDITS = saved


def selftest():
    crlf = chr(13) + chr(10)
    tmp = os.path.join(SES, "gta4_patch104_fixture.txt")
    want = (("якорь один раз", 0), ("уже внесено", 0), ("якоря нет", 1), ("якорь дважды", 1))
    got = []
    try:
        for name, expected in want:
            body = {"якорь один раз": B1_OLD, "уже внесено": B1_NEW,
                    "якоря нет": "совсем другой текст",
                    "якорь дважды": B1_OLD + chr(10) + B1_OLD}[name]
            io.open(tmp, "w", encoding="utf-8", newline="").write(body.replace(chr(10), crlf))
            rc = probe(tmp, B1_OLD.replace(chr(10), crlf), B1_NEW.replace(chr(10), crlf), "CRLF")
            got.append((name, rc, expected, rc == expected))
        io.open(tmp, "w", encoding="utf-8", newline="").write(B1_OLD.replace(chr(10), crlf))
        rc = probe(tmp, B1_OLD.replace(chr(10), crlf), B1_NEW.replace(chr(10), crlf), "CRLF", apply=True)
        md_first = md5(open(tmp, "rb").read())
        text = io.open(tmp, encoding="utf-8", newline="").read()
        got.append(("внесено и IDEMPOTENT", 0, 0, text.count(B1_NEW.replace(chr(10), crlf)) == 1
                    and text.count(B1_OLD.replace(chr(10), crlf)) == 0
                    and eol_ok(text, "CRLF") and rc == 0))
        rc2 = probe(tmp, B1_OLD.replace(chr(10), crlf), B1_NEW.replace(chr(10), crlf), "CRLF", apply=True)
        md_after = md5(open(tmp, "rb").read())
        got.append(("второй прогон: md5 не меняется", 0, 0, rc2 == 0 and md_after == md_first))
        io.open(tmp, "w", encoding="utf-8", newline="").write(
            B1_OLD.replace(chr(10), crlf) + chr(13) + "хвост с непарным CR")
        got.append(("непарный CR в носителе", 1, 1,
                    probe(tmp, B1_OLD.replace(chr(10), crlf), B1_NEW.replace(chr(10), crlf), "CRLF") == 1))
        io.open(tmp, "w", encoding="utf-8", newline="").write(B1_OLD)
        got.append(("LF-носитель с CRLF-якорем", 1, 1,
                    probe(tmp, B1_OLD.replace(chr(10), crlf), B1_NEW.replace(chr(10), crlf), "LF") == 1))
        for shape, new_txt in (("склейка", "текст" + chr(46) + "bucket"),
                               ("иероглиф", "текст" + chr(0x4E2D) + "текст")):
            got.append(("чистота: " + shape, 1, 1, bool(sanity(new_txt))))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print("=== самопроверка переносчика (боевые носители не тронуты) ===")
    bad = 0
    for name, rc, expected, ok in got:
        print("  %-32s rc=%d ожидание=%d -> %s" % (name, rc, expected, "ok" if ok else "РАСХОЖДЕНИЕ"))
        bad += 0 if ok else 1
    print("форм: %d, расхождений %d" % (len(got), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(check(apply="--apply" in sys.argv))
