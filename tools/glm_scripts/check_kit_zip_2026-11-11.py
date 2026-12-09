#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Проверка собранного zip-комплекта: раскладка START/start.ps1, бинарники и отсутствие моделей.

Упаковщик уже сверяет число записей и запрещает *.gguf; здесь проверяется то, что он не знает:
START.bat в корне умеет искать `kit\start.ps1`, оба файла на месте, а тяжёлые бинарники в архиве
совпадают по размеру со сборками.

Почему размеры берутся из elf-proof.json, а не из путей в тексте мерки. Прежняя версия звала
`engine-kit-kitall/build-kit/strata-q36.exe` и `llama-kit/build-kit-portable/bin/llama-server.exe`
- два каталога, которые перестали быть поставкой ещё до этого прогона (холодный прогон пишет в
build-kit-cold, llama живёт в build-kit). Мерка на устаревшем пути не «падает», а сверяется с
чужим файлом: расхождение выглядело бы как дефект комплекта, хотя сломана сама мерка. Источник
истины один - каталог мер, из которого комплект упакован.

Коды выхода различают причины: 0 - всё на месте, 1 - расхождение в комплекте,
2 - проверка не состоялась (нет архива, нет мер, архив не читается, пустой вход).

Запуск: python -X utf8 check_kit_zip_2026-11-11.py [--zip ФАЙЛ] [--measures КАТАЛОГ]
        python -X utf8 check_kit_zip_2026-11-11.py --selftest   # контроли самой мерки
"""
from __future__ import annotations

import argparse
import json
import pathlib
import tempfile
import zipfile

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
# Метка в elf-proof -> имя файла в дереве комплекта.
WANTED = {"strata": "bin/strata.exe", "strata-q36": "bin/strata-q36.exe",
          "llama-server": "bin/llama-server.exe", "ggml-cuda": "bin/ggml-cuda.dll"}


def load_measures(measures: pathlib.Path) -> dict:
    """Бинарники комплекта по фактической мере: label -> байты, и путь, с которого мерили."""
    path = measures / "elf-proof.json"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    return {b.get("label"): (int(b["bytes"]), str(b.get("path", "")))
            for b in doc.get("binaries", []) if b.get("label") in WANTED}


def check_zip(zip_path: pathlib.Path, wanted: dict) -> int:
    """0 - комплект цел, 1 - расхождение в дереве, 2 - проверка не состоялась.

    Второй код - за отсутствие архива, нечитаемый архив и пустой вход: «не проверено» не должно
    выглядеть как «проверено и чисто», равно как и как «найдено расхождение».
    """
    if not zip_path.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет архива %s" % zip_path)
        return 2
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            lower = {n.replace("\\", "/").lower(): n for n in names}
            start_name = lower.get("start.bat")
            ps1_name = lower.get("kit/start.ps1")
            start = z.read(start_name).decode("utf-8", "replace") if start_name else ""
            gguf = [n for n in names if n.lower().endswith(".gguf")]
            sizes = {n.replace("\\", "/").lower(): z.getinfo(n).file_size for n in names}
    except (zipfile.BadZipFile, OSError) as exc:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: архив не читается (%s)" % type(exc).__name__)
        return 2
    if not names:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: архив пуст - сверять нечего")
        return 2
    print("вход: записей %d, бинарников в мере %d" % (len(names), len(wanted)))

    fails = 0
    checks = [
        ("START.bat в корне", bool(start_name)),
        ("kit/start.ps1 на месте", bool(ps1_name)),
        ("START.bat ищет kit\\start.ps1", "kit\\start.ps1" in start.replace("/", "\\")),
        ("моделей внутри нет", not gguf),
    ]
    for label, (size, src) in sorted(wanted.items()):
        got = sizes.get(WANTED[label])
        checks.append(("%s в архиве (%s байт)" % (WANTED[label], size), got == size))
        if got != size:
            print("     %s: в архиве %s, в мере %s (сборка %s)"
                  % (label, got, size, src))
    for label, ok in checks:
        print("%s  %s" % ("PASS" if ok else "FAIL", label))
        fails += 0 if ok else 1
    print("проверок %d, падений %d" % (len(checks), fails))
    return 1 if fails else 0


def selftest() -> int:
    """Контроли самой мерки: зелёный на битом входе - худший из возможных исходов."""
    bad = 0

    def run(files: dict, wanted: dict) -> tuple:
        tmp = tempfile.mkdtemp(prefix="kit-zip-check-")
        zp = pathlib.Path(tmp) / "kit.zip"
        with zipfile.ZipFile(zp, "w") as z:
            for name, blob in files.items():
                z.writestr(name, blob)
        rc = check_zip(zp, wanted)
        zp.unlink()
        return rc

    good_files = {"START.bat": b'start.ps1 kit\\start.ps1', "kit/start.ps1": b"X",
                  "bin/strata-q36.exe": b"a" * 10, "bin/ggml-cuda.dll": b"b" * 20}
    good_want = {"strata-q36": (10, "C:\\build\\strata-q36.exe"),
                 "ggml-cuda": (20, "C:\\build\\ggml-cuda.dll")}
    cases = [
        ("эталонный комплект зелёный", run(good_files, good_want), 0),
        ("нет START.bat - красным", run({k: v for k, v in good_files.items()
                                         if k != "START.bat"}, good_want), 1),
        ("размер не совпал с мерой - красным",
         run(good_files, {"strata-q36": (11, "C:\\build\\x"), "ggml-cuda": (20, "C:\\b")}), 1),
        ("gguf внутри - красным", run(dict(good_files, **{"model.gguf": b"x"}), good_want), 1),
        ("пустой архив - не состоялась", run({}, good_want), 2),
    ]
    for label, got, want in cases:
        print("%s  %s: rc=%s (ждём %s)" % ("ok  " if got == want else "FAIL", label, got, want))
        bad += 0 if got == want else 1
    # Отсутствие архива обязано быть кодом 2, а не 1: «не проверено» и «найдено расхождение» -
    # разные вердикты, и путать их нельзя.
    rc = check_zip(pathlib.Path(tempfile.mkdtemp()) / "нет-такого.zip", good_want)
    print("%s  нет архива - не состоялась: rc=%s (ждём 2)" % ("ok  " if rc == 2 else "FAIL", rc))
    bad += 0 if rc == 2 else 1
    print("selftest: контролей %d, падений %d" % (len(cases) + 1, bad))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=None,
                    help="имя архива; по умолчанию - канон §4.4, дата берётся из started в мерах")
    ap.add_argument("--measures", default=str(ROOT / "dist/gpu-infer-kit-measures"))
    ap.add_argument("--selftest", action="store_true", help="контроли самой мерки")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    try:
        wanted = load_measures(pathlib.Path(args.measures))
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: каталог мер не читается (%s)" % exc)
        return 2
    if not wanted:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в elf-proof.json нет ни одного известного бинарника")
        return 2
    zip_arg = args.zip
    if zip_arg is None:
        # Прежний default указывал на dist/gpu-infer-kit-kitall.zip - архив того прогона, который
        # упаковщик сносит при перепарковке. Молча читать отсутствующий или чужой архив мерка не
        # имеет права, поэтому имя собирается из той же даты, из которой его собрал pack_kit.
        try:
            started = json.loads((pathlib.Path(args.measures) / "build-measure.json")
                                 .read_text(encoding="utf-8-sig")).get("started") or ""
        except (FileNotFoundError, ValueError):
            started = ""
        if len(started) < 10:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в build-measure.json нет started - имя архива"
                  " не восстановить, передайте --zip явно")
            return 2
        zip_arg = str(ROOT / ("dist/gpu-infer-kit-%s.zip" % started[:10]))
    print("архив на проверке: %s" % zip_arg)
    return check_zip(pathlib.Path(zip_arg), wanted)


if __name__ == "__main__":
    raise SystemExit(main())
