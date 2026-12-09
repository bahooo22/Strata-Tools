#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Профили замеров KAT Coder на сборке kit-all с FA и super-chunk N=4.

База — принятые рабочие профили strata-kitall-*-super (exe kit-all), к ним добавляются
STRATA_Q36_FA_LAYER=all и STRATA_Q36_SUPER_CHUNK=4: smoke приёмки мерил путь N=1 без FA,
а этот прогон — рабочая конфигурация комплекта.

Запуск: python -X utf8 make_kitall_fa_profiles_2026-11-11.py
"""
from __future__ import annotations

import json
import pathlib

CFG = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/config")
LOGS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitall-smoke")
PAIRS = [("strata-kitall-96k-super.json", "strata-kitall-96k-fa-super.json", 8096),
         ("strata-kitall-128k-super.json", "strata-kitall-128k-fa-super.json", 8097)]


def main() -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name, port in PAIRS:
        src = CFG / src_name
        if not src.is_file():
            print("ПРОВАЛ МЕРЫ: нет профиля %s" % src)
            return 2
        d = json.loads(src.read_text(encoding="utf-8"))
        d["env"] = {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": "4"}
        args = d["args"]
        if "--vram-reserve-mib" in args:
            args[args.index("--vram-reserve-mib") + 1] = "512"
        d["model_name"] = dst_name.replace(".json", "")
        d["port"] = port
        d["log"] = str(LOGS / ("coder-" + dst_name.replace(".json", ".log")))
        (CFG / dst_name).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n",
                                    encoding="utf-8", newline="\n")
        print("записан %s (порт %d, env %s)" % (dst_name, port, d["env"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
