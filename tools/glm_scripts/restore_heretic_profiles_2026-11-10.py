r"""Возврат профилей heretic-q4km к закоммиченному тюнингу + перенаправ только путей сборки.

    python -X utf8 restore_heretic_profiles_2026-11-10.py            # сделать
    python -X utf8 restore_heretic_profiles_2026-11-10.py --verify   # только сверить с HEAD

Причина: перегенерация профилей брала базу из шаблона эталонной модели и сносила подобранные
tokenizer, port, гейты RAM и log у heretic. База генерации теперь — свой профиль (см.
write_profiles в ud_iq3s_strata_2026-11-09.py), а здесь чинится уже написанное.

ud-профили скрипт НЕ трогает: в момент запуска на них идёт живой прогон очереди, и даже запись
идентичного содержимого может попасться читающему процессу на полуслове.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
CONFIG = HARNESS / "config"
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / "2026-11-10_session"
BACKUP = SESSION / "heretic-profiles-clobbered"
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
STRATA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
BUILDQ3 = STRATA / "engine" / "build-q3"
CUDA_DIR = r"F:\CUDA\cuda-13.3"
# единственный набор полей, который правке и положено менять: куда указывать на exe и библиотеки
REPOINT = {"exe": str(BUILDQ3 / "strata-q36.exe"),
           "cwd": str(STRATA / "engine"),
           "lib_dirs": [str(BUILDQ3), CUDA_DIR + r"\bin"]}


def names() -> list[str]:
    return [f"strata-heretic-q4km-{w}.json" for w in WINDOWS]


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(HARNESS), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def head_cfg(name: str) -> dict:
    raw = git("show", f"HEAD:config/{name}")
    if not raw.strip():
        raise SystemExit(f"[FAIL] git show HEAD:config/{name} вернул пусто — сверка не состоялась")
    return json.loads(raw)


def verify() -> int:
    """Мерка: в каждом профиле отличия от HEAD — только ключи из REPOINT (+ model_name/log, если
    HEAD их уже содержит верно). Всё остальное обязано совпасть байт-в-байт по значениям."""
    rc = 0
    for name in names():
        path = CONFIG / name
        if not path.exists():
            print(f"[FAIL] нет файла {name}")
            rc = 1
            continue
        old, new = head_cfg(name), json.loads(path.read_text(encoding="utf-8"))
        if old == new:
            print(f"[OK]   {name}: идентичен HEAD (перенаправ не требовался)")
            continue
        diff = sorted({*old, *new} - {k for k in set(old) & set(new) if old[k] == new[k]})
        extra = [k for k in diff if k not in REPOINT]
        print(f"{'[OK]  ' if not extra else '[FAIL]'} {name}: differs={diff} вне_перенаправа={extra}")
        rc = 1 if extra else rc
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="только сверка с HEAD, ничего не писать")
    a = ap.parse_args()
    if a.verify:
        return verify()

    exe = BUILDQ3 / "strata-q36.exe"
    if not exe.exists():
        print(f"[FAIL] нет собранного exe {exe} — перенаправ на него бессмысленен")
        return 1

    BACKUP.mkdir(parents=True, exist_ok=True)
    rc = 0
    for name in names():
        src = CONFIG / name
        shutil.copy2(src, BACKUP / name)
        print(f"[BACKUP] {name} -> {BACKUP / name}")

    r = subprocess.run(["git", "-C", str(HARNESS), "checkout", "HEAD", "--"]
                       + [f"config/{n}" for n in names()], capture_output=True, text=True)
    print(f"[git checkout HEAD] rc={r.returncode} {r.stderr.strip()}")
    if r.returncode:
        return r.returncode

    for name in names():
        path = CONFIG / name
        cfg = json.loads(path.read_text(encoding="utf-8"))
        before = {k: cfg.get(k) for k in REPOINT}
        cfg.update(REPOINT)
        args = cfg["args"]
        gguf = pathlib.Path(args[args.index("--native") + 1])
        if not gguf.exists():
            print(f"[FAIL] {name}: модели нет на месте — {gguf}")
            rc = 1
            continue
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] {name}: port={cfg['port']} tok={cfg['tokenizer']} "
              f"gate_ram={cfg['before_load'].rsplit(' ', 1)[-1]} "
              f"reserve={args[args.index('--vram-reserve-mib') + 1]} MiB модель={gguf.name} "
              f"exe {before['exe']} -> {cfg['exe']}")
    return rc or verify()


if __name__ == "__main__":
    sys.exit(main())
