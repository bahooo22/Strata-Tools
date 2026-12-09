r"""Разбор оси Q3: что именно изменилось между «до» и «после» ряда Страта / UD-IQ3_S.

    python -X utf8 q3_axis_check_2026-11-10.py
    python -X utf8 q3_axis_check_2026-11-10.py --windows 128k,160k

Зачем: `evolution_data_2026-11-10.py` строит Q3-ось как пару ДАТ (09.11 против 10.11). Дата —
не рычаг: за одни сутки ряд мог сдвинуться и от фикса кода (Q2_K-MMQ), и от правки профиля
(env `FA_LAYER`/`SUPER_CHUNK`, `--att-mb`, `--draft-vocab`), и от сборки (`engine\build`
против `engine\build-q3`). Если правок больше одной, published «x18.5» — произведение рычагов,
а не эффект фикса; в публичной таблице это надо раскладывать по шагам.

Мерка печатает на каждое окно три независимых evidence-канала:
  1. точки ряда из первичников (дата, pass, pp/tg, файл:строка) — что стоило в паре;
  2. история правок `config/strata-ud-iq3s-<окно>.json` с точным временем коммитов — когда
     профиль менялся относительно дат съёмки;
  3. старты движка из `harness/logs/strata-ud-iq3s-<окно>.log` (бинарь + метка времени) и
     `prompt`-строки рядом — каким бинарём и когда реально снята каждая точка.
Вывод — не вердикт, а таблица: решение о разбиении оси принимает читающий.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
GLM = HERE.parent
HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
LOGS = HARNESS / "logs"

START = re.compile(r"\[(strata)\] (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) engine started: (\S+)")
PROMPT = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) .*?prompt (\d+) tokens = \d+ reused"
                    r" \+ (\d+) read in \d+ ms \(([\d.]+) tok/s\), (\d+) generated in \d+ ms"
                    r" \(([\d.]+) tok/s\)")


def cov():
    spec = importlib.util.spec_from_file_location("grid_coverage", HERE / "grid_coverage_2026-11-10.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*args: str) -> str:
    return subprocess.run(("git", "-C", str(HARNESS)) + args, capture_output=True,
                          text=True, encoding="utf-8").stdout


def profile_history(window: str) -> list[tuple[str, str, str]]:
    """Коммиты, тронувшие профиль окна: (хеш, дата-время, subject)."""
    out = git("log", "--format=%h|%ad|%s", "--date=iso-strict", "--",
              f"config/strata-ud-iq3s-{window}.json")
    rows = []
    for line in out.splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append((parts[0], parts[1], parts[2]))
    return rows


def log_events(window: str) -> tuple[list[tuple[str, str]], list[tuple[str, str, str, str]]]:
    """Старты движка и prompt-строки лога окна: (время, бинарь) и (время, ptok, pp, tg)."""
    p = LOGS / f"strata-ud-iq3s-{window}.log"
    if not p.exists():
        return [], []
    text = p.read_text(encoding="utf-8", errors="replace")
    starts = [(m.group(2), m.group(3)) for m in START.finditer(text)]
    prompts = [(m.group(1), m.group(2), m.group(4), m.group(6)) for m in PROMPT.finditer(text)]
    return starts, prompts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", default="64k,80k,96k,128k,160k")
    a = ap.parse_args()
    c = cov()
    rows = [r for r in c.rows()
            if r["engine"] == "strata-fork" and r["model"] == "ud-iq3s" and r["window"]]

    for w in [x.strip() for x in a.windows.split(",") if x.strip()]:
        print(f"\n================ {w} ================")
        pts = sorted([r for r in rows if r["window"] == w], key=lambda r: (r["date"], r["pass"] or 0))
        if not pts:
            print("  точек ряда в первичниках нет")
        for r in pts:
            rej = c.prompt_reject(r)
            print(f"  {r['date']} pass={r['pass']} pp={r['pp']:8.1f} tg={r['tg'] if r['tg'] is None else round(r['tg'], 1):>6} "
                  f"ptok={r.get('prompt_tokens')} {'ВНЕ КАНОНА: ' + rej if rej else ''}"
                  f" — {r['file']}:{r['line']}")
        print("  --- история профиля (коммиты harness) ---")
        hist = profile_history(w)
        if not hist:
            print("    коммитов по файлу профиля не найдено (файл не в git или история пуста)")
        for h, when, subj in hist[:12]:
            print(f"    {when}  {h}  {subj}")
        print("  --- старты движка в лог ---")
        starts, prompts = log_events(w)
        for when, exe in starts:
            print(f"    {when}  {exe}")
        print("  --- prompt-строки лога (время, ptok, pp, tg) ---")
        for when, ptok, pp, tg in prompts:
            print(f"    {when}  ptok={ptok}  pp={pp}  tg={tg}")
        if not starts and not prompts:
            print("    лога нет или в нём нет ни стартов, ни prompt-строк")

    print("\n=== что лежит в профиле СЕЙЧАС (срез рычагов) ===")
    for w in [x.strip() for x in a.windows.split(",") if x.strip()]:
        p = HARNESS / "config" / f"strata-ud-iq3s-{w}.json"
        if not p.exists():
            print(f"  {w}: профиля нет")
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        exe = d.get("exe", "")
        args = d.get("args") or d.get("cli") or []
        env = d.get("env") or {}
        print(f"  {w}: exe={exe}")
        print(f"       args={' '.join(args) if isinstance(args, list) else args}")
        print(f"       env={json.dumps(env, ensure_ascii=False)}")
        print(f"       log={d.get('log')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
