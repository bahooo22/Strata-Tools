"""Печать нормализованных полей профилей Страты (exe, args, env, порт, лог).

    python dump_profiles_2026_11_08.py <имя-профиля> [<имя-профиля> ...]

Имя профиля — файл harness/config/<имя>.json без расширения.
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")

for name in sys.argv[1:]:
    cfg = json.loads((ROOT / "harness" / "config" / f"{name}.json").read_text(encoding="utf-8"))
    parts = pathlib.Path(cfg["exe"]).parts
    print(f"=== {name}")
    print(f"    exe      {'\\'.join(parts[-3:])}")
    print(f"    args     {' '.join(cfg['args'])}")
    print(f"    model    {cfg['args'][cfg['args'].index('--native') + 1]}")
    print(f"    env      {cfg.get('env')}")
    print(f"    port     {cfg.get('port')}   reserve-gate {cfg.get('min_free_vram_mib')}")
    print(f"    log      {cfg.get('log')}")
