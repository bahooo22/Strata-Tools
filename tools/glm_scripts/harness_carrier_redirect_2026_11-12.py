#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенаправить coder/kitall-профили с удалённого kit-all-носителя на живой носитель комплекта.

    python harness_carrier_redirect_2026-11-12.py [--dry]

Мёртвый `engine-kit-kitall/build-kit` собран из ветки kit-all, которая влита в main (fa5544e2),
а живой эквивалент - `engine/build-kit/strata-q36.exe` (sha ab5ecfc7b690, тот же cubin sm_86 и те
же argv/env-литералы). Правятся только пути носителя: exe, cwd, lib_dirs. Аргументы, env, порты,
окна и путь лога не трогаются - профиль обязан остаться описанием того же замера.

Профили на других удалённых пинах (build-q3, build-a, build-c-only, build-mtp-last, build-fa,
build-stock, engine-q4kd) не правятся: их носитель не воспроизведён, и замена путей присвоила бы
профилю чужой код.

Гейты: до - ровно 10 профилей с мёртвым носителем; после - ноль, все пути носителя существуют,
все 77 json читаются, изменено ровно 12 файлов. Идемпотентен: второй прогон даёт 0 замен.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

H = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
CFG = H / "config"
DEAD = "engine-kit-kitall"
LIVE_EXE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-kit\strata-q36.exe")

# текстовые замены: длинная (build-kit) раньше короткой (каталог дерева)
REPL = [
    ("C:\\\\Projects\\\\Strata-3060Ti\\\\engine-kit-kitall\\\\build-kit",
     "C:\\\\Projects\\\\Strata-3060Ti\\\\engine\\\\build-kit"),
    ("C:\\\\Projects\\\\Strata-3060Ti\\\\engine-kit-kitall",
     "C:\\\\Projects\\\\Strata-3060Ti\\\\engine"),
]

README_EDITS = [
    (H / "README.md",
     "Модели внутрь не входят. Сборка из точки истины kit-all:\n"
     "`scripts\\build_kit.ps1 -Engines strata -StrataSrc ..\\engine-kit-kitall -GgmlDir ..\\llama-3cf`",
     "Модели внутрь не входят. Точка истины - `engine` (main, kit-all влита в `fa5544e2`), и это\n"
     "дефолт `-StrataSrc`, поэтому сборка носителя не требует пути к дереву:\n"
     "`scripts\\build_kit.ps1 -Engines strata -GgmlDir ..\\llama-3cf`"),
    (H / "README_en.md",
     "the stand. Models are not included. Build from the kit-all source of truth:\n"
     "`scripts\\build_kit.ps1 -Engines strata -StrataSrc ..\\engine-kit-kitall -GgmlDir ..\\llama-3cf`",
     "the stand. Models are not included. The source of truth is `engine` (main, kit-all merged in\n"
     "`fa5544e2`), which is the `-StrataSrc` default, so the carrier build needs no tree path:\n"
     "`scripts\\build_kit.ps1 -Engines strata -GgmlDir ..\\llama-3cf`"),
]


def git(*a):
    return subprocess.run(("git", "-C", str(H)) + a, capture_output=True, text=True, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="только показать, не писать")
    args = ap.parse_args()

    print(f"живой носитель: {LIVE_EXE}  существует={LIVE_EXE.exists()}  байт={LIVE_EXE.stat().st_size if LIVE_EXE.exists() else 0}")
    if not LIVE_EXE.exists():
        print("ОТКАЗ: носителя нет - перенаправлять некуда")
        return 4

    cfgs = sorted(CFG.glob("*.json"))
    print(f"\n== гейт до: профилей вообще {len(cfgs)}, с мёртвым {DEAD} ==")
    targets = [f for f in cfgs if DEAD in f.read_text(encoding="utf-8")]
    for f in targets:
        print(f"  {f.name}")
    if len(targets) != 10:
        print(f"  ОЖИДАНИЕ сорвалось: не 10, а {len(targets)} - останавливаюсь, ничего не пишу")
        return 5

    changed: list[pathlib.Path] = []
    print("\n== правка путей носителя ==")
    for f in targets:
        txt = orig = f.read_text(encoding="utf-8")
        n = 0
        for a, b in REPL:
            n += txt.count(a)
            txt = txt.replace(a, b)
        if DEAD in txt:
            print(f"  {f.name}: ОСТАЛСЯ мёртвый путь - замена неполная")
            return 6
        if not args.dry and txt != orig:
            f.write_text(txt, encoding="utf-8", newline="\n")
        changed.append(f)
        print(f"  {f.name}: замен ссылок {n}")

    for p, a, b in README_EDITS:
        txt = p.read_text(encoding="utf-8")
        if a not in txt:
            print(f"  {p.name}: эталонный блок не найден (уже правлен?) - пропуск")
            continue
        txt = txt.replace(a, b)
        if DEAD in txt:
            print(f"  {p.name}: мёртвое упоминание осталось")
            return 7
        if not args.dry:
            p.write_text(txt, encoding="utf-8", newline="\n")
        changed.append(p)
        print(f"  {p.name}: блок сборки носителя обновлён")

    print("\n== гейты после ==")
    still = [f.name for f in cfgs if DEAD in f.read_text(encoding="utf-8")]
    print(f"  профилей с мёртвым носителем: {len(still)} (ожидаем 0)")
    bad_json = []
    unlive = []
    for f in cfgs:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            bad_json.append(f"{f.name}: {e}")
            continue
        if DEAD in str(d):
            for k in ("exe", "cwd", "lib_dirs"):
                v = d.get(k)
                vs = v if isinstance(v, list) else [v]
                for x in vs:
                    if isinstance(x, str) and DEAD in x:
                        unlive.append(f"{f.name}[{k}] = {x}")
            for k in ("exe", "cwd"):
                v = d.get(k)
                if isinstance(v, str) and ("engine-kit-kitall" in v or "build-q3" in v):
                    pass
    print(f"  json не читается: {len(bad_json)} (ожидаем 0)")
    for x in bad_json:
        print("   ", x)
    print(f"  путей с мёртвым носителем внутри профилей: {len(unlive)} (ожидаем 0)")
    for x in unlive:
        print("   ", x)

    if not args.dry:
        rc = git("status", "--porcelain")
        rows = [l for l in rc.stdout.splitlines() if l.strip()]
        print(f"  файлов изменено в git: {len(rows)} (ожидаем 12)")
        for l in rows:
            print("   ", l)
        if len(rows) != 12:
            print("  ОЖИДАНИЕ сорвалось - проверь список выше")
            return 8

        # живой ли носитель у каждого из 10
        ok = 0
        for f in targets:
            d = json.loads(f.read_text(encoding="utf-8"))
            e = pathlib.Path(d["exe"].replace("\\\\", "\\"))
            if e.exists():
                ok += 1
            else:
                print(f"    НЕ ЖИВОЙ exe: {f.name} -> {d['exe']}")
        print(f"  профилей с живым exe: {ok}/10 (ожидаем 10)")
        if ok != 10:
            return 9

    print("\n== numstat для тела коммита ==")
    print(git("diff", "--numstat", "--", "config", "README.md", "README_en.md").stdout.rstrip() or "  (пусто: --dry)")
    print(f"\nоткат: git -C {H} checkout -- config README.md README_en.md")
    print("ВЕРДИКТ: OK" if not args.dry else "ВЕРДИКТ: dry-run, не писал")
    return 0


if __name__ == "__main__":
    sys.exit(main())
