"""Сводка «до/после» фикса Q2_K-MMQ и контроль q4 на том же билде — из первичников JSONL.

    python -X utf8 q3_before_after_2026-11-10.py            # таблица
    python -X utf8 q3_before_after_2026-11-10.py --selftest # гейт меры на посаженном входе

Мера читает ТОЛЬКО строки вида {"src": "<json из stdout live_strata.py>"} и строку
"engine: ... (N tok/s)"; ничего не домысливает: нет строки — в таблице «нет точки».
Суммы/медианы не считаются в уме: pp и tg берутся из движковского лога (он печатает
скорость сам), секунды whole-point — из JSON-строки.

Оси:
  before = glm/2026-11-09_session/grid-udiq3s-2026-11-09.jsonl  (движок без MMQ для Q2_K)
  after  = glm/<сегодня>_session/grid-udiq3s-<сегодня>.jsonl    (build-q3)
  q4     = heretic Q4_K_M на том же build-q3 (сегодня) + HauhauCS IQ4_XS как общая модель
           того же размера из первичников 08.11 (её точки не переснимаются).
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
TODAY = f"{dt.date.today():%Y-%m-%d}"
SESSION = GLM / f"{TODAY}_session"
PREV09 = GLM / "2026-11-09_session"
PREV08 = GLM / "2026-11-08_session"
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
ENGINE_RE = re.compile(r"prompt (\d+) tokens = \d+ reused \+ \d+ read in \d+ ms \(([\d.]+) tok/s\), "
                       r"(\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")


def rows(pattern: str) -> dict[str, dict]:
    """Окно -> {pp, tg, seconds, prompt_tokens, passes}; последний выигрывает повтор."""
    out: dict[str, dict] = {}
    for f in sorted(glob.glob(pattern)):
        cur: dict | None = None
        for line in pathlib.Path(f).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            w, src = r.get("window"), r.get("src")
            if not w or not isinstance(src, str):
                continue
            if src.startswith("{"):
                try:
                    d = json.loads(src)
                except json.JSONDecodeError:
                    continue
                cur = out.setdefault(w, {})
                cur["seconds"] = d.get("seconds")
                u = d.get("usage") or {}
                cur["prompt_tokens"] = (u.get("prompt_tokens"), u.get("completion_tokens"))
                cur.setdefault("passes", set()).add(r.get("pass"))
            elif src.startswith("engine:"):
                m = ENGINE_RE.search(src)
                if m and cur is not None:
                    cur["pp"], cur["tg"] = float(m.group(2)), float(m.group(5))
                    cur["gen"] = f"{m.group(1)}+{m.group(3)}"
    return out


def cell(d: dict[str, dict], w: str, key: str) -> str:
    v = d.get(w, {}).get(key)
    return "нет точки" if v is None else (f"{v:.1f}" if isinstance(v, float) else str(v))


def ratio(a: str, b: str) -> str:
    try:
        x, y = float(a), float(b)
    except ValueError:
        return "—"
    if y == 0:
        return "—"
    return f"×{x / y:.1f}"


def table() -> int:
    before = rows(str(PREV09 / "grid-udiq3s-*.jsonl"))
    after = rows(str(SESSION / f"grid-udiq3s-{TODAY}.jsonl"))
    q4 = rows(str(SESSION / f"grid-hereticq4km-{TODAY}.jsonl"))
    hauhau = rows(str(PREV08 / "grid-hauhaucsiq4xs-*.jsonl"))
    empty = [n for n, d in [("before", before), ("after", after), ("q4 today", q4),
                           ("hauhau 08.11", hauhau)] if not d]
    if empty:
        print(f"[FAIL] пустой вход: {', '.join(empty)} — мера не состоялась")
        return 1
    print(f"| окно | pp до | pp после | × | pp q4 (heretic, сегодня) | pp q4 (HauhauCS 08.11) |")
    print("|---|---|---|---|---|---|")
    for w in WINDOWS:
        b, a = cell(before, w, "pp"), cell(after, w, "pp")
        print(f"| {w} | {b} | {a} | {ratio(a, b)} | {cell(q4, w, 'pp')} | {cell(hauhau, w, 'pp')} |")
    print()
    print(f"| окно | tg до | tg после | tg q4 сегодня | tg HauhauCS 08.11 |")
    print("|---|---|---|---|---|")
    for w in WINDOWS:
        print(f"| {w} | {cell(before, w, 'tg')} | {cell(after, w, 'tg')} "
              f"| {cell(q4, w, 'tg')} | {cell(hauhau, w, 'tg')} |")
    print()
    print(f"| окно | токенов промпта | сек до | сек после | повторов после |")
    print("|---|---|---|---|---|")
    for w in WINDOWS:
        r = after.get(w, {}) or before.get(w, {})
        toks = r.get("prompt_tokens")
        p = len(r.get("passes", [])) or "—"
        print(f"| {w} | {toks if toks else 'нет'} | {cell(before, w, 'seconds')} "
              f"| {cell(after, w, 'seconds')} | {p} |")
    return 0


def selftest() -> int:
    """Посаженный вход: кривой src не должен дать чисел, а regex обязан ловить эталонную строку."""
    good = ("engine: strata serve: session 0: prompt 64660 tokens = 0 reused + 64660 read in "
            "43133 ms (1499.7 tok/s), 256 generated in 14837 ms (17.3 tok/s), drafts accepted 0 of 0")
    m = ENGINE_RE.search(good)
    ok = bool(m) and m.group(2) == "1499.7" and m.group(5) == "17.3"
    bad = ENGINE_RE.search("engine: prompt без чисел")
    print(f"selftest: {'ok' if ok and not bad else 'FAIL'} (pp/tg из лога, пустой матрешки нет)")
    return 0 if ok and not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    return selftest() if a.selftest else table()


if __name__ == "__main__":
    sys.exit(main())
