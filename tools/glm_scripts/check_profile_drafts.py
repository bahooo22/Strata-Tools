"""Проверка drafts-профилей помощницы: полнота ключей, окна, reserve, пути к exe/модели/токенизатору.

    python check_profile_drafts.py [--drafts <dir>] [--ethalon <cfg.json>]

Сопоставимый эталон структуры — рабочий профиль harness/config. Мера печатает по строке
на профиль и отдельный блок «гейты»: несуществующие пути, отсутствие --max-context,
отсутствие ключей профиля. Заведомо ложный вход (--ethalon несуществующий) обязан дать rc=1.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

MUST = ["exe", "cwd", "args", "tokenizer", "model_name", "arch", "lib_dirs", "log", "port",
        "lazy_load", "min_free_vram_mib"]


def arg_after(args, name):
    seq = list(args or [])
    for i, a in enumerate(seq):
        if str(a) == name and i + 1 < len(seq):
            return seq[i + 1]
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
    ap.add_argument("--ethalon", default=r"C:\Projects\Strata-3060Ti\harness\config\strata-llmfan-q5-64k.json")
    a = ap.parse_args()

    ref_path = pathlib.Path(a.ethalon)
    if not ref_path.exists():
        print(f"[FAIL] эталон не найден: {ref_path}")
        return 1
    ref = json.loads(ref_path.read_text(encoding="utf-8"))

    bad = 0
    for p in sorted(pathlib.Path(a.drafts).glob("*.json")):
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"{p.name}: [BAD] не читается: {type(e).__name__}: {e}")
            bad += 1
            continue
        miss = [k for k in MUST if k not in c]
        ctx = arg_after(c.get("args"), "--max-context")
        res = arg_after(c.get("args"), "--vram-reserve-mib")
        kv = arg_after(c.get("args"), "--kv-type")
        mtp = arg_after(c.get("args"), "--mtp")
        model = arg_after(c.get("args"), "--native")
        gates = []
        if miss:
            gates.append("нет ключей " + ",".join(miss))
        if ctx is None:
            gates.append("нет --max-context")
        for key in ("exe", "cwd", "tokenizer"):
            v = c.get(key)
            if v and not pathlib.Path(str(v)).exists():
                gates.append(f"{key} не существует")
        if model and not pathlib.Path(str(model)).exists():
            gates.append("модель не существует")
        if str(p.name).startswith("strata-heretic"):
            gates.append("heretic до smoke")
        print(f"{p.name}: ctx={ctx} kv={kv} mtp={mtp} res={res} exe={pathlib.PurePath(str(c.get('exe',''))).name} "
              f"| model={pathlib.PurePath(str(model or '')).name}"
              + ("  !! " + "; ".join(gates) if gates else ""))
        if gates:
            bad += 1
    print(f"итоге с гейтами: {bad}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
