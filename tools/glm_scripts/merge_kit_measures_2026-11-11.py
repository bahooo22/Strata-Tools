#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Согласованный каталог мер комплекта: Страта из cold-прогона носителя 0f37b86e, llama из
cold-прогона дерева c8b1899f9 (мерж апстрима 12.11, 14 коммитов впереди апстрима).

Зачем отдельный носитель. pack_kit.ps1 пишет в дерево комплекта очищенные копии сайдкаров
(Remove-StandPaths: пути стенда свёрнуты в имена файлов), а прежний прогон упаковывал в тот же
каталог, куда build_kit.ps1 клал сырые меры. В dist/gpu-infer-kit-kitall лежат именно очищенные
копии: у llama-записей не осталось пути сборки, у cuobjdump - диска. Сырые же меры сборки
сохранились только в *.partial.json (частичный прогон одного движка упаковщиком не трогался).

Откуда входы. Прежняя версия читала оба движка из dist/gpu-infer-kit-kitall и зависела от чужого
дерева: упаковщик мог стереть сырые меры раньше, чем каталог собран. Поэтому strata-часть берётся
из собственного cold-прогона (dist/gpu-infer-kit-strata-cold3/*.partial.json), а llama-часть - из
зафиксированного снимка glm/2026-11-12_session/kit-measures-input-4. Снимок обязан совпадать с
полными sha256 из SHA256.txt: расхождение читается как провал меры, а не как новые числа.

Что здесь честно:
  - elf-proof: strata-записи из cold-прогона одного движка, llama-записи из cold-прогона снимка -4.
    Долгие секунды и время старта в тексте не переписываются руками - их
    печатает сам скрипт из мер, которые лежат на диске. Байты в обеих записях сняты с тех файлов,
    что реально едут в комплект;
  - build-measure: время, компиляции и линковки каждого движка - из его собственного холодного
    прогона, поэтому ни одна цифра не обнулена повторной сборкой up-to-date;
  - runtime-deps.json здесь НЕ составляется слиянием: его снимает kit_dll_deps по фактическим
    файлам, скрипт только проверяет, что байты записей совпадают с elf-proof (несогласованный
    сайдкар - это ровно то, что мы чиним).

Запуск: python -X utf8 merge_kit_measures_2026-11-11.py [--check]
Коды: 0 каталог мер собран (или сверен), 1 несогласованность записей или битый снимок,
      2 нет входных файлов.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
# Страта - из собственного холодного прогона одного движка, llama - из зафиксированного снимка.
# Номера носителей: strata-cold3 - пересъёмка kit-all на 0f37b86e после правки меры окна
# (build_kit.ps1 отсчитывал кусок лога от конца файла, и дописанный после сборки шаг уносил окно
# в чужую строку: 22 компиляции там, где лог показывает 160), снимок -4 - cold-прогон llama на
# мерж-коммите c8b1899f9 (14 коммитов впереди апстрима). Прежние носители (gpu-infer-kit-strata-cold,
# -cold2, kit-measures-input, -2, -3) не перезаписываются и остаются свидетельством мер 17:48, 15:52,
# 20:27 и 00:14: первые три сняты с более ранней вершины, cold2 - той самой дефектной мерой.
# Слить две вершины в одну меру нельзя, а переписать их - значит лишить отчёт возможности
# показать, что именно изменилось.
STRATA_OUT = ROOT / "dist/gpu-infer-kit-strata-cold3"
PIN = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
                   r"/2026-11-12_session/kit-measures-input-4")
OUT = ROOT / "dist/gpu-infer-kit-measures"
DEPS = OUT / "runtime-deps.json"
STRATA_NAMES = {"strata", "strata-q36"}
LLAMA_NAMES = {"llama-server", "ggml-cuda"}
# Ровно эта формулировка — сигнал гейта 4 в pack_kit.ps1; любая иная означает недоказанную сборку.
PROVED = "собрано и доказано"


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def names_of(entries: list, wanted: set) -> list:
    got = [b for b in entries if b.get("label") in wanted or b.get("name") in wanted]
    return got


def key(b: dict) -> str:
    return b.get("label") or b.get("name") or "?"


def dump(obj: dict, name: str) -> None:
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8", newline="\n")


def check_pin() -> int:
    """Сверка снимка llama-мер с SHA256.txt.

    Без этой меры слово «зафиксированный» ничего не значит: pack_kit.ps1 чистит дерево комплекта
    рекурсивно, и следующая упаковка могла бы подменить llama-байты молча. Код 2 - нет индекса,
    1 - содержимое не совпало, 0 - снимок цел.
    """
    idx = PIN / "SHA256.txt"
    if not idx.is_file():
        print("ПРОВАЛ МЕРЫ: нет %s - контроль llama-снимка невозможен" % idx)
        return 2
    rows = [ln.split() for ln in idx.read_text(encoding="utf-8").splitlines() if ln.strip()]
    bad = []
    for parts in rows:
        if len(parts) != 3:
            bad.append(("?", "строка индекса не из трёх полей"))
            continue
        want, name, size = parts
        p = PIN / name
        if not p.is_file():
            bad.append((name, "нет файла"))
            continue
        blob = p.read_bytes()
        got = hashlib.sha256(blob).hexdigest()
        if got != want:
            bad.append((name, "sha256=%s (ждём %s)" % (got[:16], want[:16])))
        elif len(blob) != int(size):
            bad.append((name, "размер %d (ждём %s)" % (len(blob), size)))
    if bad:
        print("ПРОВАЛ МЕРЫ: снимок llama-мер не совпадает с SHA256.txt:")
        for name, why in bad:
            print("   %-36s %s" % (name, why))
        return 1
    print("снимок llama-мер сверен: файлов %d, sha256 совпали" % len(rows))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="только сверить готовый каталог мер, ничего не записывая")
    args = ap.parse_args()

    rc = check_pin()
    if rc:
        return rc

    ins = [STRATA_OUT / "elf-proof.partial.json", STRATA_OUT / "build-measure.partial.json",
           PIN / "llama-elf-proof.partial.json", PIN / "llama-build-measure.partial.json"]
    for p in ins:
        if not p.is_file():
            print("ПРОВАЛ МЕРЫ: нет файла %s" % p)
            return 2

    elf_s = load(STRATA_OUT / "elf-proof.partial.json")
    bm_s = load(STRATA_OUT / "build-measure.partial.json")
    elf_l = load(PIN / "llama-elf-proof.partial.json")
    bm_l = load(PIN / "llama-build-measure.partial.json")

    s_elf = names_of(elf_s["binaries"], STRATA_NAMES)
    l_elf = names_of(elf_l["binaries"], LLAMA_NAMES)
    if len(s_elf) != 2 or len(l_elf) != 2:
        print("ПРОВАЛ МЕРЫ: strata-записей %d (ждём 2), llama-записей %d (ждём 2) - "
              "слиять нечего" % (len(s_elf), len(l_elf)))
        return 1
    # Сырые пути обязательны: очищенная копия меры не доказывает, какой именно файл мерился.
    for b in s_elf + l_elf:
        if len(str(b.get("path", ""))) < 8 or "\\" not in str(b.get("path", "")):
            print("ПРОВАЛ МЕРЫ: у %s путь не выглядит сырым: %r" % (key(b), b.get("path")))
            return 1
    # Универсальность доказывается одним списком архитектур на весь комплект: разный заказ сборки
    # означает, что в один каталог легли замеры из разных прогонов, и сливать их нельзя.
    if list(elf_s["want_archs"]) != list(elf_l["want_archs"]):
        print("ПРОВАЛ МЕРЫ: архитектуры разошлись: strata=%s llama=%s"
              % (elf_s["want_archs"], elf_l["want_archs"]))
        return 1

    elf = {"cuobjdump": elf_s["cuobjdump"],
           "want_archs": elf_s["want_archs"],
           "binaries": s_elf + l_elf}
    if str(elf_l["cuobjdump"]) != str(elf_s["cuobjdump"]):
        elf["cuobjdump_llama"] = elf_l["cuobjdump"]
        print("ПРОВЕРКА: cuobjdump у движков разный: strata=%s llama=%s"
              % (elf_s["cuobjdump"], elf_l["cuobjdump"]))

    bm = dict(bm_s)
    bm["engines"] = {"strata": bm_s["engines"]["strata"], "llama": bm_l["engines"]["llama"]}
    s_bm = [b for b in bm_s["binaries"] if key(b) in STRATA_NAMES]
    l_bm = [b for b in bm_l["binaries"] if key(b) in LLAMA_NAMES]
    bm["binaries"] = s_bm + l_bm
    bm["started"] = bm_s["started"]
    bm["started_llama"] = bm_l["started"]
    bm["ggml_dir_llama"] = bm_l.get("ggml_dir", "")
    bm["merged_note"] = ("strata: %s, холодный прогон %s (%.1f с); llama: %s после синка "
                         "на апстрим, холодный прогон %s (%.1f с). Каталог собран слиянием, "
                         "потому что дерево комплекта хранит очищенные от путей стенда копии мер; "
                         "llama-вход - снимок %s, сверенный по sha256."
                         % (bm_s["engines"]["strata"].get("build_dir", STRATA_OUT),
                            bm_s["started"], bm_s["engines"]["strata"]["build_s"],
                            bm_l["engines"]["llama"].get("build_dir", ""),
                            bm_l["started"], bm_l["engines"]["llama"]["build_s"], PIN.name))
    # Гейт 4 упаковщика читает поле result и молча пропускает в комплект всё, что названо
    # доказанным. Поэтому «собрано и доказано» здесь ставится только когда обе исходные меры
    # говорят именно это, а не когда просто нашлись четыре бинарника.
    results = {"strata": bm_s.get("result", ""), "llama": bm_l.get("result", "")}
    bm["results"] = results
    unproved = ["%s: %r" % (e, v) for e, v in results.items() if v != PROVED]
    if unproved:
        print("ПРОВАЛ МЕРЫ: движок не назван собранным и доказанным - %s" % "; ".join(unproved))
        return 1
    bm["result"] = PROVED

    # elf-proof и build-measure обязаны называть одни и те же байты: это единственный способ
    # заметить, что одна из мер снята с другой сборки, не переписывая обе.
    e_bytes = {key(b): int(b["bytes"]) for b in elf["binaries"]}
    m_bytes = {key(b): int(b["bytes"]) for b in bm["binaries"]}
    bad = [(k, e_bytes.get(k), m_bytes.get(k)) for k in sorted(set(e_bytes) | set(m_bytes))
           if e_bytes.get(k) != m_bytes.get(k)]
    if bad:
        print("ПРОВАЛ МЕРЫ: байты в elf-proof и build-measure разошлись:")
        for k, e, m in bad:
            print("   %-14s elf=%s measure=%s" % (k, e, m))
        return 1

    if args.check:
        if not DEPS.is_file():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет %s - переснять kit_dll_deps" % DEPS)
            return 2
        deps = load(DEPS)
        d_bytes = {b["binary"]: int(b["bytes"]) for b in deps.get("binaries", [])}
        # Имена в реестре зависимостей - файлы, а не метки движков.
        alias = {"strata": "strata.exe", "strata-q36": "strata-q36.exe",
                "ggml-cuda": "ggml-cuda.dll", "llama-server": "llama-server.exe"}
        # Сверяются все метки, у которых есть отражение в реестре: перебор фиксированной тройкой
        # молча пропустил бы случай, когда реестр снимали по половине бинарников.
        compared, off = 0, []
        for k in sorted(e_bytes):
            name = alias.get(k)
            if name is None or name not in d_bytes:
                continue
            compared += 1
            if d_bytes[name] != e_bytes[k]:
                off.append((k, e_bytes[k], d_bytes[name]))
        if compared < 3:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: сопоставлено бинарников %d (ждём не меньше 3) - "
                  "реестр зависимостей снят не по всем носителям" % compared)
            return 2
        for k, e, d in off:
            print("ПРОВАЛ МЕРЫ: %s elf=%s deps=%s - зависимости сняты с другой сборки" % (k, e, d))
        if off:
            return 1
        print("меры согласованы: бинарников %d, сверено %d, расхождений по байтам 0"
              % (len(elf["binaries"]), compared))
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    dump(elf, "elf-proof.json")
    dump(bm, "build-measure.json")
    print("каталог мер: %s" % OUT)
    for b in elf["binaries"]:
        print("   %-14s %12d  %s" % (key(b), b["bytes"], b["path"]))
    print("остаток: runtime-deps.json переснять kit_dll_deps по этим же файлам, "
          "затем --check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
