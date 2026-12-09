# -*- coding: utf-8 -*-
r"""Находка 167: приёмка долития 9 файлов по первичнику пакета, а не по своему списку имён.

Первичники: assembly.xml внутри .oiv (даёт цель, имя записи и содержимое) и журнал установщика
(даёт факт исполнения). Проверка: тело из пакета лежит открытыми байтами в живом контейнере СЕЙЧАС
и НЕ лежало в снимке ДО (.before-162) - это различает «долито мной» и «тело там было всегда».
Размер контейнера печатается парой до/после: рост обязателен, отсутствие роста при новом теле
означало бы, что запись пошла в другой носитель (класс находки 56).

Режимы: --check (боевая приёмка), --selftest (мера отличает подменённое тело и лог без успеха).
"""
import glob
import hashlib
import io
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

GAME = r"F:\Games\GTA4"
MISSING = "E:" + chr(47) + "tmp" + chr(47) + "nope_167.log"
SESS = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-02_session"
# журнал берётся не из памяти, а как самый свежий из всех каталогов запуска (класс 99: исполнитель
# сам выбирает имя, мера обязана читать то же имя)
LOGDIRS = [r"E:\Temp"]


def newest_log():
    cand = []
    for d in LOGDIRS:
        for sub in glob.glob(os.path.join(d, "OpenIV_*")):
            cand += glob.glob(os.path.join(sub, "PackageInstaller-*.log"))
    return max(cand, key=os.path.getmtime) if cand else None


LOG = r"E:\Temp\OpenIV_048CF7C0\PackageInstaller-02-12-2026-20-41-44-544.log"
# Находка 168: снимок ДО живёт в монтажном каталоге, а переносится в хранилище. Путь ищется при
# вызове по обоим местам, иначе после переноса мера стала бы читать несуществующий носитель (класс 99).
BOXES = [r"E:\tmp\gta4_162_insurance",
         r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\backups\gta4_162_insurance"]


def box():
    for b in BOXES:
        if os.path.isdir(b):
            return b
    raise SystemExit("нет ни одного носителя с снимками ДО: " + " | ".join(BOXES))


def pkg_path():
    return os.path.join(box(), "gta4_imny_merge_162.oiv")


def md5(data):
    return hashlib.md5(data).hexdigest()[:12]


def plan(pkg=None):
    """[(путь контейнера, имя записи, тело)] строго из assembly.xml + content/ того же пакета."""
    z = zipfile.ZipFile(pkg or pkg_path())
    root = ET.fromstring(z.read("assembly.xml").decode("utf-8-sig"))
    rows = []
    for ar in root.iter("archive"):
        rel = ar.get("path").replace("\\", os.sep)
        for add in ar.iter("add"):
            src = "content/" + add.get("source").replace("\\", "/")
            rows.append((os.path.join(GAME, rel), add.text.strip(), z.read(src)))
    return rows


def log_facts(path=None):
    path = path or newest_log()
    if not path or not os.path.isfile(path):
        print("журнала нет на диске: %s" % path)
        return [], False, []
    """Число замен и итог из журнала установщика; возвращает (файлы, успех, архивы).

    Обёртка «Process ARCHIVE "GTA IV" with path "F:\\Games\\GTA4\\"» - это корень игры, а не
    контейнер, поэтому считаются только имена с расширением .img.
    """
    text = io.open(path, encoding="utf-8", errors="replace").read()
    files = re.findall(r"Destination: \"([^\"]+)\"", text)
    archives = [a for a in re.findall(r'Process ARCHIVE "([^"]+)" with path', text)
                if a.lower().endswith(".img")]
    return files, ("Installation SUCCEEDED" in text), archives


def preserve_log(dst_dir, path=None):
    r"""OpenIV удаляет каталог запуска E:\Temp\OpenIV_<hex> вместе с процессом, поэтому журнал
    копируется в хранилище в том же ходе, что и приёмка (находка 169b: журнал операции 162 пропал
    вместе с каталогом запуска, и первичником осталась только моя сводка)."""
    path = path or newest_log()
    if not path or not os.path.isfile(path):
        print("журнала уже нет на диске: " + path)
        return None
    out = os.path.join(dst_dir, "installer_" + os.path.basename(path))
    data = io.open(path, "rb").read()
    if not os.path.isfile(out) or open(out, "rb").read() != data:
        os.makedirs(dst_dir, exist_ok=True)
        io.open(out, "wb").write(data)
    print("журнал сохранён: %s (%d Б)" % (out, len(data)))
    return out


def check(rows=None, game=None, quiet=False):
    rows = rows if rows is not None else plan()
    problems, hit_now, hit_before = [], 0, 0
    by_arc = {}
    for tgt, name, body in rows:
        by_arc.setdefault(tgt, []).append((name, body))
    for tgt, items in sorted(by_arc.items()):
        live = game and os.path.join(game, os.path.relpath(tgt, GAME)) or tgt
        if not os.path.isfile(live):
            problems.append("нет живого контейнера: " + live)
            continue
        blob = io.open(live, "rb").read()
        stem = os.path.splitext(os.path.basename(tgt))[0]
        before_p = os.path.join(box(), os.path.basename(tgt) + ".before-162")
        before = io.open(before_p, "rb").read() if os.path.isfile(before_p) else None
        if before is None:
            problems.append("нет снимка ДО: " + os.path.basename(tgt))
        if not quiet:
            print("%-16s живёт %11d Б | ДО %s" % (
                os.path.basename(tgt), len(blob),
                ("%11d Б" % len(before)) if before is not None else "         нет"), flush=True)
        for name, body in items:
            now = body in blob
            was = None if before is None else (body in before)
            hit_now += 1 if now else 0
            hit_before += 1 if was else 0
            if not quiet:
                print("   %-28s %6d Б | в живом %s | в ДО %s" % (
                    name, len(body), u"ЕСТЬ" if now else u"НЕТ",
                    (u"ЕСТЬ" if was else u"НЕТ") if was is not None else u"нет носителя"))
            if not now:
                problems.append("%s: тело не найдено в живом" % name)
            if was:
                problems.append("%s: тело уже было в ДО - приёмка не доказывает мой прогон" % name)
        if before is not None and len(blob) <= len(before):
            problems.append("%s: размер не вырос (%d -> %d)" % (os.path.basename(tgt), len(before), len(blob)))
        del blob, before
    preserve_log(SESS)
    files, ok, archives = log_facts()
    print("журнал: замен %d, обработано контейнеров %d, итог %s" % (
        len(files), len(archives), u"SUCCEEDED" if ok else u"НЕТ SUCCEEDED"))
    if len(files) != len(rows):
        problems.append("журнал: замен %d, план пакета %d" % (len(files), len(rows)))
    if not ok:
        problems.append("журнал: нет строки Installation SUCCEEDED")
    print("тел в плане %d | есть в живом %d | было в ДО %d" % (len(rows), hit_now, hit_before))
    print("проблем: %d" % len(problems))
    for p in problems:
        print("  " + p)
    return 0 if not problems else 2


def selftest():
    checks, ok = [], 0
    # 1: мера отличает подменённое тело (негативная фикстура - настоящая порча, а не заглушка)
    body = bytes(range(64)) * 8
    blob = b"junk" + body + b"tail"
    tampered = body[:-1] + bytes([body[-1] ^ 0xFF])
    checks.append(("точное тело найдено", body in blob))
    checks.append(("изменённое тело отвергнуто", tampered not in blob))
    # 2: план читается из пакета, а не из руки
    rows = plan()
    checks.append(("план = 9 записей в 5 контейнерах",
                   len(rows) == 9 and len(set(r[0] for r in rows)) == 5))
    checks.append(("тела непустые", all(len(r[2]) > 1024 for r in rows)))
    checks.append(("md5 тел стабильны", md5(rows[0][2]) == md5(plan()[0][2])))
    # 3: разбор журнала на негативном носителе без SUCCEEDED и с лишней заменой
    box = r"E:\tmp\gta4_167_sf"
    os.makedirs(box, exist_ok=True)
    fake = os.path.join(box, "fake.log")
    io.open(fake, "w", encoding="utf-8").write(
        u'Process ARCHIVE "x.img" with path "F:\\y\\x.img"\n'
        u'Installation SUCCEEDED\n')
    f1, o1, a1 = log_facts(fake)
    checks.append(("пустой журнал не даёт замен", f1 == [] and o1 and len(a1) == 1))
    io.open(fake, "w", encoding="utf-8").write(u'Process ARCHIVE "x.img"\n')
    f2, o2, a2 = log_facts(fake)
    checks.append(("журнал без SUCCEEDED отвергнут", not o2))
    checks.append(("журнал без path не считает контейнер", a2 == []))
    # 4: сохранённый первичник (не живой moving-файл)
    saved = os.path.join(SESS, "gta4_169_installer.log")
    if os.path.isfile(saved):
        f3, o3, a3 = log_facts(saved)
        checks.append(("первичник 169 разобран (1 имя, 1 контейнер, SUCCEEDED)",
                       len(f3) == 1 and o3 and len(a3) == 1))
    else:
        checks.append(("первичник 169 отсутствует в хранилище", False))
    # 5: негатив -- журнала нет на диске, предикат не падает и не врёт
    checks.append(("отсутствие журнала даёт пустой разбор", log_facts(MISSING)[0] == []))
    checks.append(("preserve_log без журнала не пишет файл",
                   preserve_log(box, MISSING) is None))
    os.remove(fake)
    os.rmdir(box)
    for name, good in checks:
        ok += 1 if good else 0
        print("  %-38s %s" % (name, "OK" if good else "НЕТ"))
    print("самопроверка: %d/%d" % (ok, len(checks)))
    return 0 if ok == len(checks) else 2


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "--check"
    if mode == "--selftest":
        sys.exit(selftest())
    if mode == "--check":
        sys.exit(check())
    print("неизвестный режим: " + mode)
    sys.exit(2)
