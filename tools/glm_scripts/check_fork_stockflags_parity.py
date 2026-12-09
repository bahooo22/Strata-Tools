"""Паритет флагов: контрольные точки форка против стоковой лесенки llama.

    python -X utf8 check_fork_stockflags_parity.py

Смысл: контроль #266 обязан отличаться от стоковой лесенки ТОЛЬКО сборки-исключением
разрешённых полей (exe, порт, тег, модель, длина ответа). Если в набор флагов
закралось третье отличие (-ub, -b, -fa, ncmoe, типы KV, потоки) — дельта "патчи против
флага" теряет смысл, и мерка это ловит.

Саботаж-контроли: подмена -ub, удалённый флаг, лишняя подстановка в наборе, не стоковое
значение -t.
"""

from __future__ import annotations

import pathlib
import re
import sys

STOCK = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\run-stock-llama-gpu.bat")
FORK = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\run-fork-llama-stockflags.bat")

# Что сравниваем: всё, что идёт после "--" в строке запуска сервера, кроме контекста.
ALLOWED_DIFF_KEY = {"-c", "-m", "--host", "--port"}
# Явно ожидаемый набор ИМЕН флагов; значения сверяет EXPECTED_VALUES.
EXPECTED = {"-ngl", "--n-cpu-moe", "-ctk", "-ctv", "-fa", "-b", "-ub", "-t", "-tb"}
EXPECTED_VALUES = {"-ngl 99", "--n-cpu-moe 30", "-ctk q4_0", "-ctv q4_0", "-fa on",
                   "-b 2048", "-ub 2048", "-t 6", "-tb 8"}


def flags_of(text: str) -> dict[str, str]:
    """{флаг: значение} из строки запуска сервера после `--` (значения без флага = "on")."""
    lines = " ".join(l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("rem"))
    lines = lines.replace("^ ", " ").replace("^", " ")
    tail = lines.split(" -- ", 1)[1] if " -- " in lines else ""
    toks = re.findall(r'"[^"]*"|-{1,2}[A-Za-z0-9][\w-]*(?:=[\w.-]+)?|[^\s"]+', tail)
    out: dict[str, str] = {}
    i = 0
    while i < len(toks):
        t = toks[i]
        if t.startswith("-"):
            val = ""
            if i + 1 < len(toks) and not toks[i + 1].startswith("-"):
                val = toks[i + 1]
                i += 1
            out[t] = val
        i += 1
    return out


def diff(a: dict[str, str], b: dict[str, str]):
    only_a = {k: a[k] for k in a if k not in b}
    only_b = {k: b[k] for k in b if k not in a}
    both = {k: (a[k], b[k]) for k in a if k in b}
    changed = {k: v for k, v in both.items() if v[0] != v[1]}
    return only_a, only_b, changed


def main() -> int:
    for p in (STOCK, FORK):
        if not p.exists():
            print(f"[FAIL] нет скрипта {p}")
            return 2
    st, fk = flags_of(STOCK.read_text(encoding="utf-8", errors="replace")), \
              flags_of(FORK.read_text(encoding="utf-8", errors="replace"))
    if not st or not fk:
        print(f"[FAIL] набор флагов не найден: сток={len(st)} форк={len(fk)}")
        return 1

    core_st = {k: v for k, v in st.items() if k not in ALLOWED_DIFF_KEY}
    core_fk = {k: v for k, v in fk.items() if k not in ALLOWED_DIFF_KEY}
    only_s, only_f, changed = diff(core_st, core_fk)

    fails = []
    if set(core_fk) != EXPECTED:
        fails.append(f"набор контрольных точек ≠ ожидаемый: +{sorted(set(core_fk) - EXPECTED)} "
                     f"-{sorted(EXPECTED - set(core_fk))}")
    vals = {f"{k} {v}".strip() for k, v in core_fk.items()}
    if vals != EXPECTED_VALUES:
        fails.append(f"значения флагов ≠ стоковые: +{sorted(vals - EXPECTED_VALUES)} "
                     f"-{sorted(EXPECTED_VALUES - vals)}")
    if only_s or only_f or changed:
        fails.append(f"наборы флагов разошлись: только в стоке {only_s}, "
                     f"только в форке {only_f}, разные значения {changed}")
    if st.get("-ub") != "2048" or fk.get("-ub") != "2048":
        fails.append(f"-ub должен быть 2048 в обоих: сток={st.get('-ub')} форк={fk.get('-ub')}")

    for f in fails:
        print("[FAIL]", f)
    print(f"флагов стока: {len(core_st)} | флагов форка: {len(core_fk)} | "
          f"отличий в наборе: {len(only_s) + len(only_f) + len(changed)} | замечаний: {len(fails)}")
    if not fails:
        print("совпадает: ", " ".join(f"{k} {v}".strip() for k, v in sorted(core_fk.items())))
    return 1 if fails else 0


def selftest() -> int:
    text = FORK.read_text(encoding="utf-8", errors="replace")
    base = flags_of(text)
    if not base:
        print("[FAIL] selftest: не разобрал форковый скрипт")
        return 1
    sabotage = {
        "подмена -ub": text.replace("-ub 2048", "-ub 8192"),
        "удалён -fa on": text.replace("-fa on ", ""),
        "лишний --flash-attn": text.replace("-b 2048", "--mlock 1 -b 2048"),
        "не стоковое значение -t": text.replace("-t 6 -tb 8", "-t 4 -tb 8"),
    }
    bad = 0
    for name, broken in sabotage.items():
        d = diff(flags_of(STOCK.read_text(encoding="utf-8", errors="replace")), flags_of(broken))
        caught = any(d)
        print(("  пойман" if caught else "  ПРОВАЛ"), name, "->", d)
        bad += 0 if caught else 1
    print(f"саботаж-контролей: {len(sabotage)} | проваленных: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
