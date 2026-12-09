#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Профили smoke для сборки kit-all: те же args, но exe и каталоги — из worktree kit-all.

Копирует harness/config/strata-kat-iq4xs-{96k,128k}-super.json и меняет только пути запуска:
exe, cwd, lib_dirs, log, model_name, port. Модель, окно, KV и параметры сверх-чанка остаются
теми же, что в принятых профилях, иначе smoke мерил бы другой конфиг.

Запуск: python -X utf8 make_kitall_profiles_2026-11-11.py
Коды: 0 профили записаны, 2 нет исходного профиля.
"""
from __future__ import annotations

import json
import pathlib

CFG = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/config")
OUT = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/config")
KIT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine-kit-kitall")
LOGS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitall-smoke")
PAIRS = [("strata-kat-iq4xs-96k-super.json", "strata-kitall-96k-super.json", 8096),
         ("strata-kat-iq4xs-128k-super.json", "strata-kitall-128k-super.json", 8097)]


def main() -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name, port in PAIRS:
        src = CFG / src_name
        if not src.is_file():
            print("ПРОВАЛ МЕРЫ: нет профиля %s" % src)
            return 2
        d = json.loads(src.read_text(encoding="utf-8"))
        d["exe"] = str(KIT / "build-kit" / "strata-q36.exe")
        d["cwd"] = str(KIT)
        d["lib_dirs"] = [str(KIT / "build-kit"), r"F:\CUDA\cuda-13.3\bin"]
        d["log"] = str(LOGS / ("kitall-" + dst_name.replace(".json", ".log")))
        d["model_name"] = dst_name.replace(".json", "")
        d["port"] = port
        (OUT / dst_name).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n",
                                    encoding="utf-8", newline="\n")
        print("записан %s (exe %s, порт %d)" % (dst_name, d["exe"], port))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
