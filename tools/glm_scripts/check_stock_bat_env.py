"""Мерка окружения для `run-stock-llama-gpu.bat`: MAXT/TAG задаются до подстановки.

    python -X utf8 check_stock_bat_env.py [--bat ПУТЬ]

Зачем: лесенка стока раньше жёстко писала `--max-tokens 64 --tag stock-gpu`, из-за чего
пересъём на 256 токенах ответа перезаписал бы первичник. Теперь значения берутся из
окружения; мерка проверяет инварианты текста скрипта, а не запускает GPU.

Контроли (саботаж): защищённый дефолт, отсутствие перетирающего `set`, обе подстановки
в строке запуска, отсутствие старых жёстких значений (64 / stock-gpu), вырезанная строка
дефолта.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

BAT = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\run-stock-llama-gpu.bat")
KEYS = ("MAXT", "TAG")


def check(text: str) -> list[str]:
    lines = [l.strip() for l in text.splitlines()]
    code = [l for l in lines if not l.lower().startswith("rem")]
    fails: list[str] = []

    for k in KEYS:
        guarded = [l for l in code if l.startswith(f'if "%{k}%"==""') and f'set "{k}=' in l]
        bare = [l for l in code if l.startswith(f'set "{k}=') and f'if "%{k}%"==""' not in l]
        if not guarded:
            fails.append(f'{k}: нет защищённого дефолта вида if "%{k}%"=="" set "{k}=<значение>"')
        if bare:
            fails.append(f"{k}: дефолт без защиты перетирает значение из окружения: {bare[0][:60]}")

    subs = {"--max-tokens": "MAXT", "--tag": "TAG"}
    for flag, key in subs.items():
        if not any(f"{flag} %{key}%" in l for l in code):
            fails.append(f"нет подстановки `{flag} %{key}%` в строке запуска")
        hard = [l for l in code if re.search(rf"{flag} (64|stock-gpu)(\s|$)", l)]
        if hard:
            fails.append(f"{flag} остался жёстко зашит ({hard[0][:60]})")
    return fails


def selftest(text: str) -> int:
    real = check(text)
    if real:
        print("[FAIL] на живом скрипте:", "; ".join(real))
        return 1
    sabotage = {
        "дефолт без защиты перетирает окружение":
            text.replace('if "%MAXT%"=="" set "MAXT=64"', 'set "MAXT=64"'),
        "нет подстановки TAG": text.replace("--tag %TAG%", "--tag stock-gpu"),
        "нет подстановки MAXT": text.replace("--max-tokens %MAXT%", "--max-tokens 64"),
        "нет строки дефолта вовсе": text.replace('if "%TAG%"=="" set "TAG=stock-gpu"', 'rem'),
    }
    bad = 0
    for name, broken in sabotage.items():
        got = check(broken)
        print(("  пойман" if got else "  ПРОВАЛ"), name, "->", len(got), "замечаний")
        bad += 0 if got else 1
    print(f"саботаж-контролей: {len(sabotage)} | проваленных: {bad}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bat", default=str(BAT))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    p = pathlib.Path(a.bat)
    if not p.exists():
        print(f"[FAIL] нет скрипта {p}")
        return 2
    text = p.read_text(encoding="utf-8", errors="replace")
    if a.selftest:
        return selftest(text)
    fails = check(text)
    for f in fails:
        print("[FAIL]", f)
    print(f"проверено: {p.name} | замечаний: {len(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
