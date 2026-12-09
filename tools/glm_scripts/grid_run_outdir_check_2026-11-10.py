r"""Мерка: куда grid_run.py пишет серию после правки OUT_DIR и читаются ли окна.

    python -X utf8 grid_run_outdir_check_2026-11-10.py

Модуль исполняется целиком — синтаксис f-строки и наличие имён в области видимости
проверяются ровно так же, как при боевом прогоне.
"""
import importlib.util
import pathlib

SRC = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\grid_run.py")
spec = importlib.util.spec_from_file_location("grid_run", SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

print(f"OUT_DIR = {mod.OUT_DIR}")
print(f"каталог существует: {mod.OUT_DIR.exists()}")
print(f"CHARS 80k/128k: {mod.CHARS['80k']}/{mod.CHARS['128k']}")
files = sorted(p.name for p in mod.OUT_DIR.glob("grid-*.jsonl"))
print(f"серий в этом каталоге: {len(files)}")
for f in files:
    print(f"   {f}")
