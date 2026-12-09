"""Прогресс двух стоковых сборок: сколько объектов готово, что самое свежее, есть ли exe."""
from __future__ import annotations

import pathlib
import sys
import time

DIRS = {
    "strata": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine-stock\build-stock"),
    "llama": pathlib.Path(r"C:\Projects\Strata-3060Ti\llama-3cf\build-stock"),
}
EXES = {
    "strata": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine-stock\build-stock\strata-q36.exe"),
    "llama": pathlib.Path(r"C:\Projects\Strata-3060Ti\llama-3cf\build-stock\bin\llama-server.exe"),
}

for label, d in DIRS.items():
    if not d.exists():
        print(f"{label}: нет каталога {d}")
        continue
    objs = list(d.rglob("*.obj"))
    cus = list(d.rglob("*.cu"))
    newest = max(objs, key=lambda p: p.stat().st_mtime, default=None)
    print(f"{label}: obj={len(objs)} obj-старше-60с={sum(1 for o in objs if time.time() - o.stat().st_mtime > 60)}")
    if newest is not None:
        print(f"  свежайший: {newest.name} {time.time() - newest.stat().st_mtime:.0f} с назад")
    exe = EXES[label]
    print(f"  exe: {'ЕСТЬ ' + str(exe.stat().st_size) if exe.exists() else 'нет'}")
print("now:", time.strftime("%H:%M:%S"), flush=True)
