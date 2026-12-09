"""Дельта «апстрим vs форк» по окнам на одном промпте (KAT IQ4_XS, master.txt).

    python -X utf8 delta_table.py [--out FILE] [--selftest]

Источники (парсятся, а не переписываются руками):
  1) docs/measurements/grid-2026-11-07.md — форковая сетка: таблица Страты и таблица llama;
  2) glm/2026-11-08_session/stock-grid-summary.md — стоковая лесенка llama (те же длины
     промпта, ветка «штатные флаги»).
Окно сопоставляется по числу токенов контекста (65536, 81920, 98304, 131072, 163840).

Саботаж-контроли: эталонные числа 128k, пропуск строки в источнике, битая строка, пустой
файл, отсутствие пары «сток есть — форка нет» (такое окно обязано остаться в таблице с
маркером, а не исчезнуть).
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
FORK_SRC = ROOT / "docs" / "measurements" / "grid-2026-11-07.md"
STOCK_SRC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                         r"\2026-11-08_session\stock-grid-summary.md")
WINDOWS = [("64k", 65536), ("80k", 81920), ("96k", 98304), ("128k", 131072), ("160k", 163840)]
NO_MEASURE = "{{нет меры}}"


def num(cell: str) -> float:
    """Первое число в ячейке; рядом может быть «(min..max)» — берём медиану до скобки."""
    m = re.search(r"\d[\d.,]*", cell.replace(" ", "").replace("_", ""))
    if not m:
        raise ValueError(f"в ячейке нет числа: {cell!r}")
    return float(m.group(0).replace(",", "."))


LABEL2CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840,
             "32k": 32768, "24k": 24576, "16k": 16384, "8k": 8192, "4k": 4096, "2k": 2048}


def ctx_of(cell: str) -> int:
    """Из ячейки «131072 (86 % окна)» — число токенов; из «128k» — то же самое через словарь."""
    m = re.search(r"\d{4,}", cell.replace(" ", ""))
    if m:
        return int(m.group(0))
    return LABEL2CTX.get(cell.split()[0].strip("|*` "), 0)


def parse_fork(text: str):
    """-> {ctx: {engine: (pp, tg, prompt_tokens, ttft_s)}} по двум таблицам сетки 07.11."""
    out: dict[int, dict[str, tuple]] = {}
    parts = text.split("## llama.cpp")
    chunks = [("strata", parts[0])]
    if len(parts) > 1:
        chunks.append(("llama", parts[1].split("## Сводка")[0]))
    for engine, chunk in chunks:
        for line in chunk.splitlines():
            if not line.startswith("|"):
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            if len(cols) < 5 or cols[0] == "окно" or set(cols[0]) <= {"-", " ", ":"}:
                continue
            ctx = ctx_of(cols[0])
            if not ctx:
                continue
            try:
                pp, tg = num(cols[3]), num(cols[4])
            except ValueError:
                continue
            pt = num(cols[2]) if cols[2] not in ("—", "") else 0
            ttft = num(cols[6]) if len(cols) > 6 and cols[6] not in ("—", "") else None
            prev = out.get(ctx, {}).get(engine)
            out.setdefault(ctx, {})[engine] = (pp, tg, int(pt), ttft if prev is None else prev[3])
    return out


def parse_stock(text: str):
    """-> {ctx: (pp, tg, ttft_s, prompt_tokens)} по строкам stock-gpu сводки стока."""
    out = {}
    for line in text.splitlines():
        if not line.startswith("|") or "stock-gpu" not in line:
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        # движок | tag | окно | повторы | pp | tg | TTFT | prompt tok | wall | почему
        ctx = ctx_of(cols[2])
        if not ctx:
            continue
        out[ctx] = (num(cols[4]), num(cols[5]), num(cols[6]), int(num(cols[7])))
    return out


def render(fork, stock) -> tuple[str, list[str]]:
    head = ("| окно | сток llama pp/tg/TTFT | форк llama pp/tg | форк Страта pp/tg/TTFT |"
            " pp сток→форк llama | pp сток→Страта | tg сток→форк llama |")
    sep = "|---|---|---|---|---|---|---|"
    notes = []
    rows = [head, sep]
    for win, ctx in WINDOWS:
        st = stock.get(ctx)
        fl = fork.get(ctx, {}).get("llama")
        fs = fork.get(ctx, {}).get("strata")
        st_s = f"{st[0]}/{st[1]}/{st[2]} с" if st else NO_MEASURE
        fl_s = f"{fl[0]}/{fl[1]}" if fl else NO_MEASURE
        fs_s = f"{fs[0]}/{fs[1]}/{fs[3]} с" if (fs and fs[3] is not None) else (
            f"{fs[0]}/{fs[1]}" if fs else NO_MEASURE)
        d_fl = f"×{fl[0] / st[0]:.2f}" if (fl and st) else "—"
        d_fs = f"×{fs[0] / st[0]:.2f}" if (fs and st) else "—"
        d_tg = f"×{fl[1] / st[1]:.2f}" if (fl and st) else "—"
        missing = [n for n, v in (("сток", st), ("форк llama", fl), ("форк Страта", fs)) if not v]
        if missing:
            notes.append(f"{win} ({ctx}): нет {', '.join(missing)}")
        rows.append(f"| {win} ({ctx}) | {st_s} | {fl_s} | {fs_s} | {d_fl} | {d_fs} | {d_tg} |")
    return "\n".join(rows), notes


def selftest() -> int:
    fails = []
    fork_text = FORK_SRC.read_text(encoding="utf-8")
    stock_text = STOCK_SRC.read_text(encoding="utf-8")
    fork, stock = parse_fork(fork_text), parse_stock(stock_text)

    ctl1 = fork.get(131072, {}).get("strata")
    ctl2 = fork.get(131072, {}).get("llama")
    ctl3 = stock.get(131072)
    if not ctl1 or ctl1[0] != 1091.9 or ctl1[1] != 14.6:
        fails.append(f"контроль 1: форк Страта 128k разобран не так: {ctl1}")
    if not ctl2 or ctl2[0] != 890.8:
        fails.append(f"контроль 2: форк llama 128k разобран не так: {ctl2}")
    if not ctl3 or ctl3[0] != 598.3 or ctl3[1] != 7.05:
        fails.append(f"контроль 3: сток llama 128k разобран не так: {ctl3}")

    # контроль 4: выкидываем строку стока -> окно обязано остаться с маркером
    stripped = "\n".join(l for l in stock_text.splitlines() if "131072" not in l)
    _, notes = render(fork, parse_stock(stripped))
    table, _ = render(fork, parse_stock(stripped))
    if not any("131072" in n for n in notes) or NO_MEASURE not in table:
        fails.append(f"контроль 4: удалённая строка стока не стала маркером: notes={notes}")

    # контроль 5: битая ячейка (нет числа) обязана дать ValueError, а не 0
    try:
        num("**нет**")
        fails.append("контроль 5: num() молча съела ячейку без числа")
    except ValueError:
        pass

    # контроль 6: пустой источник -> ни окон, и render не падает, но notes полные
    t6, n6 = render({}, {})
    if len(n6) != len(WINDOWS):
        fails.append(f"контроль 6: пустые источники дали не все замечания: {len(n6)}")

    for f in fails:
        print("[FAIL]", f)
    print("саботаж-контролей: 6 | проваленных:", len(fails))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    for p in (FORK_SRC, STOCK_SRC):
        if not p.exists():
            print(f"[FAIL] нет источника {p}")
            return 2
    fork, stock = parse_fork(FORK_SRC.read_text(encoding="utf-8")), \
        parse_stock(STOCK_SRC.read_text(encoding="utf-8"))
    if not fork or not stock:
        print(f"[FAIL] разобрано пусто: fork={len(fork)} stock={len(stock)}")
        return 1
    table, notes = render(fork, stock)
    text = ("# Дельта «апстрим vs форк» по окнам (KAT IQ4_XS, один и тот же master.txt)\n\n"
            f"Сток: `{STOCK_SRC.name}`, ветка llama «штатные флаги» (-ngl 99, --n-cpu-moe 30, "
            f"-ctk/-ctv q4_0, -fa on, -b 2048, -ub 2048, -t 6 -tb 8). Форк: `{FORK_SRC.name}` "
            "(Страта = main с FA+super, KV q4_0; llama = build-master с нашими патчами, "
            "96k/128k на -ub 8192).\n\n"
            "Оговорка сопоставимости: у llama-строк форка на 96k и 128k стоит `-ub 8192`, "
            "у стока — 2048, поэтому дельта pp у llama включает и смену `-ub`; чтобы отделить "
            "патчи от флага, нужны контрольные точки форка на ровно стоковом наборе флагов "
            "(задача в плане). TG-дельта смешана ещё и с длиной ответа: сток снят на 64 токенах, "
            "форк — на 256 (замер на 256 — отдельная задача). tg от `-ub` почти не зависит "
            "(прежний свип: 21.18 против 23.3 "
            "на 96k), так что decode-дельта остаётся в силе.\n\n" + table +
            "\n\nЗамечания разборщика:\n" + ("\n".join(f"- {n}" for n in notes) if notes else "- нет") +
            f"\n\nОкон в сопоставлении: {len(WINDOWS)}, снято стоковых: {len(stock)}, "
            f"форковых строк Страты: {len([c for c in fork if 'strata' in fork[c]])}.\n")
    if a.out:
        pathlib.Path(a.out).write_text(text, encoding="utf-8")
        print(f"записано: {a.out}")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
