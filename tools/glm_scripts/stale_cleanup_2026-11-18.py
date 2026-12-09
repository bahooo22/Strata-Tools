#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""stale_cleanup: удаление двух *.stale-1748 в build-kit-portable (кусок 3 плана).

Режимы:
  -Scan  - только префлайт: байты файлов, ссылки на имя в носителях, свободно на C: (rc 0/1)
  -Apply - префлайт, затем удаление ДВУМЯ точными путями без масок, затем тот же замер после.

Коды: 0 - всё по плану, 1 - находка (файл не там, есть живая ссылка, удалять нельзя),
2 - проверка не состоялась (путь нечитаем, место не измерить).
"""
import os
import shutil
import subprocess
import sys

STAND = r"C:\Projects\Strata-3060Ti"
TARGETS = [
    os.path.join(STAND, "engine", "build-kit-portable", "strata-q36.exe.stale-1748"),
    os.path.join(STAND, "engine", "build-kit-portable", "strata.exe.stale-1748"),
]
MARK = "stale-1748"
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
EXTS = (".ps1", ".py", ".json", ".md", ".yml", ".yaml", ".psm1", ".cfg", ".txt", ".sh")
# Код и конфигурация могут ОТКРЫВАТЬ путь; отчёт (.txt) только называет его строкой таблицы.
CONSUMER_EXTS = (".ps1", ".py", ".json", ".md", ".yml", ".yaml", ".psm1", ".cfg", ".sh")


def findings_reset():
    return [0]


def bad(f, msg):
    print("  НАХОДКА: %s" % msg)
    f[0] += 1


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def free_c_gib():
    try:
        u = shutil.disk_usage("C:\\")
    except Exception as e:
        die("не измерить свободно на C:: %s" % e)
    return u.free / 1024.0 ** 3


def state(f):
    total = 0
    for p in TARGETS:
        if os.path.exists(p):
            try:
                n = os.path.getsize(p)
            except OSError as e:
                bad(f, "getsize(%s) отказал: %s" % (os.path.basename(p), e))
                continue
            total += n
            print("  есть %-34s %d Б" % (os.path.basename(p), n))
        else:
            print("  нет  %-34s" % os.path.basename(p))
    print("  итого байтов: %d | свободно на C: %.3f ГиБ" % (total, free_c_gib()))
    return total


def ref_scan(f):
    """Живые ссылки на имя носителя. Блокер - только код/конфиг, который путь открывает;
    упоминание в отчётном .txt (строка таблицы размеров) печатается отдельно."""
    blockers = []
    mentions = []
    nfiles = 0
    for root, dirs, files in os.walk(STAND):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if not name.endswith(EXTS):
                continue
            path = os.path.join(root, name)
            nfiles += 1
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if MARK.encode("utf-8") not in data:
                continue
            rel = os.path.relpath(path, STAND)
            line_no, line_text = 0, ""
            for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                if MARK in line:
                    line_no, line_text = i, line.strip()[:110]
                    break
            item = (rel, line_no, line_text)
            (blockers if name.endswith(CONSUMER_EXTS) else mentions).append(item)
    print("  просмотрено текстовых файлов: %d" % nfiles)
    print("  потребителя (код/конфиг/доки): %d" % len(blockers))
    for rel, i, t in blockers:
        print("     %s:%d  %s" % (rel, i, t))
    print("  упоминания в отчётных .txt (путь не открывается): %d" % len(mentions))
    for rel, i, t in mentions:
        print("     %s:%d  %s" % (rel, i, t))
    if nfiles == 0:
        bad(f, "не просмотрено ни одного текстового файла - «ссылок нет» на этом не доказано")
    return blockers, nfiles


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "-Scan").lower()
    if mode not in ("-scan", "-apply"):
        die("неизвестный режим %s - ждут -Scan или -Apply" % mode)
    f = findings_reset()
    print("=== префлайт (режим %s)" % mode)
    before = state(f)
    blockers, nfiles = ref_scan(f)
    if blockers:
        bad(f, "%d потребитель(ей) ссылаются на имя носителя - удаление меняет их поведение"
            % len(blockers))
    expected = {os.path.basename(p): int(s) for p, s in
                zip(TARGETS, (229071360, 312476672))}
    for p in TARGETS:
        if os.path.exists(p) and os.path.getsize(p) != expected[os.path.basename(p)]:
            bad(f, "%s весит %d Б, а по замеру плана %d Б - это не тот файл"
                % (os.path.basename(p), os.path.getsize(p), expected[os.path.basename(p)]))
    if before == 0:
        print("  оба файла уже удалены - повторение запуска безопасно (идемпотентно)")
    if mode == "-scan":
        print("ИТОГ: префлайт, находок=%d (файлы НЕ тронуты)" % f[0])
        raise SystemExit(1 if f[0] else 0)
    if f[0]:
        print("ИТОГ: находок=%d - удаление НЕ выполнено" % f[0])
        raise SystemExit(1)
    print("=== удаление точными путями")
    errors = 0
    for p in TARGETS:
        if not os.path.exists(p):
            continue
        try:
            os.remove(p)
            print("  удалён %s" % os.path.basename(p))
        except OSError as e:
            errors += 1
            print("  НАХОДКА: os.remove(%s) отказал: %s" % (os.path.basename(p), e))
    print("=== состояние после")
    after = state(f)
    for p in TARGETS:
        if os.path.exists(p):
            bad(f, "%s всё ещё на месте после удаления" % os.path.basename(p))
    if not errors:
        print("  снято байтов: %d (%.3f ГиБ), ошибок удаления: %d"
              % (before - after, (before - after) / 1024.0 ** 3, errors))
    print("ИТОГ: находок=%d, ошибок удаления=%d" % (f[0], errors))
    raise SystemExit(1 if (f[0] or errors) else 0)


if __name__ == "__main__":
    main()
