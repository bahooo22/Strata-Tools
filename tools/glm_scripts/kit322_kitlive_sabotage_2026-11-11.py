#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Саботаж-контроль к kit322_kitlive_smoke_2026-11-11.py --selftest.

Зелёный самотест сам по себе ничего не утверждает: он обязан краснеть, когда связь
«правило лесенки -> профиль-источник» рвётся. Здесь строится зеркало harness в E:/tmp: у копии
recommend.py окно 98304 получает super_chunk 4, тогда как копия профиля strata-coder-96k.json
остаётся на 8. Это ровно тот вид разъезда, который прошлый эталон меры
(strata-kitall-*-fa-super, super 4) прятал от живого smoke.

Запуск: python -X utf8 kit322_kitlive_sabotage_2026-11-11.py
Коды: 0 контроль пройден (посаженный разъезд пойман), 1 самотест зелёный на битом дереве,
2 зеркало или копия меры не собрались (проверка не состоялась).
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
GLM_SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
MEASURE = GLM_SCRIPTS / "kit322_kitlive_smoke_2026-11-11.py"
MIRROR = pathlib.Path(r"E:/tmp/kitlive-sabotage")
SAB_WINDOW = 98304


def build_mirror() -> pathlib.Path:
    if MIRROR.exists():
        shutil.rmtree(MIRROR)
    kit_dir = MIRROR / "harness" / "kit"
    cfg_dir = MIRROR / "harness" / "config"
    kit_dir.mkdir(parents=True)
    cfg_dir.mkdir(parents=True)
    for src in (ROOT / "harness" / "kit").glob("*.py"):
        shutil.copy(src, kit_dir / src.name)
    for src in (ROOT / "harness" / "config").glob("strata-coder-*.json"):
        shutil.copy(src, cfg_dir / src.name)

    rec = kit_dir / "recommend.py"
    text = rec.read_text(encoding="utf-8")
    old = '{"window": %d, "att_mb": 256, "reserve_mib": 512, "super_chunk": 8' % SAB_WINDOW
    new = '{"window": %d, "att_mb": 256, "reserve_mib": 512, "super_chunk": 4' % SAB_WINDOW
    if text.count(old) != 1:
        raise SystemExit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в копии recommend.py правило окна %d не опознано"
                         % SAB_WINDOW)
    rec.write_text(text.replace(old, new), encoding="utf-8")

    measure = MIRROR / "measure.py"
    mtext = MEASURE.read_text(encoding="utf-8")
    anchor = 'ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")'
    if mtext.count(anchor) != 1:
        raise SystemExit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в копии меры не найден корень стенда")
    measure.write_text(mtext.replace(anchor, 'ROOT = pathlib.Path(r"%s")' % MIRROR.as_posix()),
                       encoding="utf-8")
    return measure


def main() -> int:
    try:
        measure = build_mirror()
    except SystemExit as exc:
        print(exc)
        return 2
    proc = subprocess.run([sys.executable, "-X", "utf8", str(measure), "--selftest"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout.decode("utf-8", "replace")
    print(out.rstrip())
    rc = proc.returncode
    if rc == 2:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: самотест на зеркале не запустился (rc=2)")
        return 2
    if rc == 0:
        print("КОНТРОЛЬ НЕ ПРОЙДЕН: самотест зелёный при посаженном разъезде - связь не проверяется")
        return 1
    if "РАЗОРВАНА" not in out:
        print("КОНТРОЛЬ НЕ ПРОЙДЕН: rc=1, но разъезда по связи «правило -> профиль» не заявлено")
        return 1
    print("САБОТАЖ-КОНТРОЛЬ: разъезд посажен и пойман (rc=1)")
    return 0


sys.exit(main())
