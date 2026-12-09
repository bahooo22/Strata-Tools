"""Пересборка копий тела коммита из отредактированного оригинала.

Оригинал живёт в engine/.git; копии нужны в gitdir worktree kit-all и в .git llama.cpp.
В копии для llama пути research-семьи меняются на каталог бенч-копий, поэтому сверка
печатает число substitutions: ноль означает, что оригинал разошёлся с ожидаемой разметкой.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path("C:/Projects/Strata-3060Ti/engine/.git/MSG_super8verdict1111")
KIT = Path("C:/Projects/Strata-3060Ti/engine/.git/worktrees/engine-kit-kitall/MSG_super8verdict1111")
LLAMA = Path("C:/Projects/Strata-3060Ti/llama.cpp/.git/MSG_super8verdict1111")

PREFIXES = ("docs/research/", "glm/scripts/", "glm/2026-11-11_session/", "docs/measurements/")


def main() -> int:
    text = SRC.read_text(encoding="utf-8")
    bad = []

    KIT.write_text(text, encoding="utf-8", newline="")
    if KIT.read_bytes() != SRC.read_bytes():
        bad.append(f"{KIT}: копия не совпадает с оригиналом байт-в-байт")

    replaced = 0
    for pref in PREFIXES:
        replaced += text.count(pref)
    out = text
    for dst, pref in (("bench-3060ti/", "docs/research/"),):
        out = out.replace(pref, dst)
    LLAMA.write_text(out, encoding="utf-8", newline="")
    left = sum(out.count(p) for p in PREFIXES[1:])
    if "docs/research/" in out:
        bad.append(f"{LLAMA}: путь docs/research/ не заменён")
    if out.count("bench-3060ti/") == 0:
        bad.append(f"{LLAMA}: замена не сработала (0 вхождений нового пути)")

    print(f"оригинал: {SRC.stat().st_size} Б, путей docs/research/ заменено: {out.count('bench-3060ti/')}")
    print(f"копия kit-all: {KIT.stat().st_size} Б")
    print(f"копия llama: {LLAMA.stat().st_size} Б, незаменённых префиксов осталось: {left}")
    for b in bad:
        print("РАСХОЖДЕНИЕ: " + b)
    if bad:
        return 1
    print("ИТОГ: копии пересобраны")
    return 0


if __name__ == "__main__":
    sys.exit(main())
