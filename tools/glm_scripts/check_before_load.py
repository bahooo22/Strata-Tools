"""Мера `before_load` ровно так, как его вызывает serve/server.py: subprocess.run(cmd, shell=True).

Git Bash по-своему разбирает кавычки и печатает ложный rc, поэтому проверяем из Python тем же путём,
что идёт в проде (serve/server.py:4402). Запуск:
    .venv\\Scripts\\python.exe E:\\...\\glm\\scripts\\check_before_load.py [путь\\до\\конфига]
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

CFG = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                   r"E:\eXample\Documents\Source\Github\Strata-3060Ti-Win\config\strata-heretic.json")

cfg = json.loads(CFG.read_text(encoding="utf-8-sig"))
cmd = cfg.get("before_load")
print(f"config: {CFG.name}")
print(f"before_load: {cmd}")
if not cmd:
    print("  в конфиге нет before_load")
    raise SystemExit(2)

r = subprocess.run(cmd, shell=True, timeout=60)   # как в server.py: shell для строки, rc решает
print(f"returncode = {r.returncode}   ({'загрузку разрешить' if r.returncode == 0 else '503, модель не грузить'})")
raise SystemExit(0)
