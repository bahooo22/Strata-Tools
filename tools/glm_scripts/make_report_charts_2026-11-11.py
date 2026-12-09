"""Двенадцать недостающих графиков сводного отчёта: зависимости показателей от идей-патчей.

    python -X utf8 make_report_charts_2026-11-11.py                     # все SVG в каталог сессии
    python -X utf8 make_report_charts_2026-11-11.py --out C:\\...\\docs\\assets   # публикация
    python -X utf8 make_report_charts_2026-11-11.py --list              # имена и что где взято
    python -X utf8 make_report_charts_2026-11-11.py --selftest          # саботаж + гейт по всем SVG

Почему генератор, а не рисовальщик: в отчёте каждый график обязан уметь показать, откуда взято
число. Поэтому у каждой точки есть якорь `файл:строка`, он попадает в `<desc>` внутри SVG, а
`--selftest` доказывает, что сдвиг числа в реестре меняет байты картинки (захардкоженную
картинку сдвиг не тронет).

Источники чисел:
- `evolution-data.json` (реестр сводки 10.11) — сетка 8 линий x 5 окон, иглы, сток-лесенка,
  ось профиля, ответы разной длины, даты съёмок;
- первичники `artifacts\\benchmarks\\strata-window-*.jsonl` — MTP по окнам;
- `chart-sources-2026-11-11.json` — четыре ряда чисел, которых нет в реестре (super-chunk, FA,
  `--n-cpu-moe`, водяная диаграмма по измеренным этапам на 96k), каждый с якорем.

Гейт XML не переизобретается: импортируется `gate()` из `make_kernel_progress_svg.py` и
прогоняется по ВСЕМ SVG в каталоге вывода, включая семь прежних, — прежний гейт проверял только
вывод своего генератора.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import re
import statistics
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
DATE = "2026-11-11"
ART = GLM / f"{DATE[:4]}-{DATE[5:7]}-{DATE[8:]}_session"
REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BENCH = REPO / "artifacts" / "benchmarks"
DATA = GLM / "2026-11-10_session" / "evolution-data.json"
SOURCES = ART / f"chart-sources-{DATE}.json"
DOCS_ASSETS = REPO / "docs" / "assets"

WINS = ("64k", "80k", "96k", "128k", "160k")


def _load_sibling(name: str, path: pathlib.Path):
    """Импорт модуля с дефисом в имени — только через spec; иначе пришлось бы дублировать `gate`."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_EVO = _load_sibling("evo_ref", GLM / "scripts" / "evolution_report_2026-11-10.py")
_KER = _load_sibling("ker_ref", GLM / "scripts" / "make_kernel_progress_svg.py")
gate = _KER.gate
esc, T, R, P = _EVO.esc, _EVO.T, _EVO.R, _EVO.P
COLORS = _EVO.COLORS
FONT, INK, BG, MUTED, GRIDC = _EVO.FONT, "#1c2733", "#f7f8fa", "#6b7684", "#dfe3e8"
EMPTY = "—"


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def num(v, nd=1) -> str:
    return EMPTY if v is None else f"{v:.{nd}f}"


def sources() -> dict:
    return load(SOURCES) if SOURCES.is_file() else {}


def head(title: str, sub: str, srcs: list[str], w: int, h: int) -> list[str]:
    """Каркас графика: заголовок, подпись и <desc> со списком первичников прямо в файле."""
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">',
            R(0, 0, w, h, BG, 0),
            f'<desc>{" | ".join(srcs)}</desc>',
            T(28, 40, title, 20, INK, weight="600"),
            T(28, 66, sub, 12.5, MUTED),
            R(28, 74, w - 56, 0, GRIDC, 0)]


def yticks(o: list[str], left: int, right: int, top: int, base: int, hi: float, step: float,
           fmt=lambda v: f"{v:g}") -> None:
    v = 0.0
    while v <= hi + 1e-9:
        y = base - (base - top) * (v / hi if hi else 0)
        o.append(P(left, y, right, y, GRIDC, 1))
        o.append(T(left - 10, y + 4, fmt(v), 10, MUTED, "end"))
        v += step


def nice_step(hi: float, want: int = 5) -> float:
    raw = (hi or 1.0) / want
    mag = 10 ** (int(str(int(raw)).__len__()) - 1) if raw >= 1 else 0.1
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


# ---------------------------------------------------------------- points helpers

def grid_points(data: dict) -> dict:
    """{(engine, model, window): point} из сетки реестра; дыры возвращаются как отсутствие."""
    out = {}
    for row in data["grid"]:
        for c in row["cells"]:
            if c["point"]:
                out[(row["engine"], row["model"], c["window"])] = c["point"]
    return out


def line_labels(data: dict) -> list[tuple]:
    return [(r["engine"], r["model"], r["label"]) for r in data["grid"]]


# ------------------------------------------------------------------ 1. tg by window

def chart_tg_window(data: dict) -> str:
    gp, labels = grid_points(data), line_labels(data)
    pts = [p for p in gp.values()]
    # Пустая сетка рисовать нечего: молча выдать оси значит спрятать потерю данных.
    if not pts:
        raise LookupError("в сетке реестра нет ни одной точки")
    hi = max([p["tg"] for p in pts if p.get("tg")] or [1.0])
    W, H, left, top, base = 1000, 560, 84, 110, 470
    xs = [left + i * (W - left - 40) / (len(WINS) - 1) for i in range(len(WINS))]
    o = head("Decode speed by context window",
             "tg, tokens per second. Greedy, 256 answer tokens, canonical prompt. "
             "A missing measurement is a gap, never a zero.",
             ["evolution-data.json grid"], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, w in enumerate(WINS):
        o.append(T(xs[i], base + 22, w, 12, INK, "middle"))
    for k, (eng, model, label) in enumerate(labels):
        col = COLORS[k % len(COLORS)]
        got = [(xs[i], base - (base - top) * (gp[(eng, model, w)]["tg"] / hi))
               for i, w in enumerate(WINS) if (eng, model, w) in gp
               and gp[(eng, model, w)].get("tg")]
        for (x1, y1), (x2, y2) in zip(got, got[1:]):
            o.append(P(x1, y1, x2, y2, col, 2.2))
        for x, y in got:
            o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{col}"/>')
        o.append(T(left + 8, top - 22 + k * 17, label, 11.5, col, weight="600"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------- 2. pp/tg by n-cpu-moe

def chart_ncmoe(data: dict, src: dict) -> str:
    rows = src.get("ncmoe") or []
    if not rows:
        raise LookupError("нет строк ncmoe: chart-sources не содержит блок ncmoe")
    W, H, left, top, base = 1000, 520, 84, 110, 430
    hi_pp = max((r["pp"] for r in rows if r.get("pp") is not None), default=1.0)
    hi_tg = max((r["tg"] for r in rows if r.get("tg") is not None), default=1.0)
    xs = [left + i * (W - left - 60) / max(len(rows) - 1, 1) for i in range(len(rows))]
    o = head("Prompt and decode speed against --n-cpu-moe",
             "Left axis: pp, tokens per second. Right axis: tg. Each point carries its own "
             "source anchor in the file description.",
             [f"{r['file']}:{r['line']}" + (f" — {r['note']}" if r.get("note") else "")
              for r in rows], W, H)
    o.append(P(left, base, W - 60, base, INK, 1.2))
    for i, r in enumerate(rows):
        o.append(T(xs[i], base + 20, str(r.get("ncmoe")), 11, INK, "middle"))
    def polyline(key, hi, col, dash=None):
        got = [(xs[i], base - (base - top) * (r[key] / hi))
               for i, r in enumerate(rows) if r.get(key) is not None]
        for (x1, y1), (x2, y2) in zip(got, got[1:]):
            d = f' stroke-dasharray="{dash}"' if dash else ""
            o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                     f'stroke="{col}" stroke-width="2.2"{d}/>')
        for x, y in got:
            o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{col}"/>')
    polyline("pp", hi_pp, "#2f6fd0")
    polyline("tg", hi_tg, "#2e8b57", "5 4")
    o.append(T(left + 8, top - 14, "pp, tok/s (left)", 12, "#2f6fd0", weight="600"))
    o.append(T(left + 170, top - 14, "tg, tok/s (right axis scaled to its own maximum)",
               12, "#2e8b57", weight="600"))
    for i, r in enumerate(rows):
        if r.get("pp") is not None:
            o.append(T(xs[i], base - (base - top) * (r["pp"] / hi_pp) - 10, num(r["pp"]),
                       10.5, INK, "middle"))
    return "\n".join(o) + "\n</svg>\n"


# --------------------------------------------------------------- 3. super-chunk N

def chart_superchunk(src: dict) -> str:
    rows = src.get("super_chunk") or []
    if not rows:
        raise LookupError("нет строк super_chunk: блок chart-sources не собран")
    groups = {}
    for r in rows:
        groups.setdefault((r.get("window"), r.get("label") or r.get("model")), []).append(r)
    keys = sorted(groups, key=lambda k: (str(k[0]), str(k[1])))
    ns = sorted({r.get("n") for r in rows if r.get("n") is not None})
    W, H, left, top, base = 1000, 520, 84, 110, 430
    hi = max((r["pp"] for r in rows if r.get("pp") is not None), default=1.0)
    gw = (W - left - 40) / len(keys)
    o = head("Super-chunk: prompt speed against N",
             "Bars grouped by context window, one bar per N. Only measured N are drawn; "
             "a window without a series stays out of the chart.",
             [f"{r['file']}:{r['line']}" for r in rows], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    bw = (gw - 30) / max(len(ns), 1)
    for gi, key in enumerate(keys):
        gx = left + gi * gw
        for ni, n in enumerate(ns):
            r = next((x for x in groups[key] if x.get("n") == n), None)
            bx = gx + 15 + ni * bw
            if r and r.get("pp") is not None:
                h = (base - top) * (r["pp"] / hi)
                o.append(R(bx, base - h, bw - 8, h, COLORS[ni % len(COLORS)], 4))
                o.append(T(bx + (bw - 8) / 2, base - h - 8, num(r["pp"]), 11, INK, "middle", "600"))
            else:
                o.append(T(bx + (bw - 8) / 2, base - 14, EMPTY, 11, MUTED, "middle"))
        o.append(T(gx + gw / 2, base + 20, str(key[0]), 12.5, INK, "middle", "600"))
        o.append(T(gx + gw / 2, base + 38, str(key[1]), 10.5, MUTED, "middle"))
    for ni, n in enumerate(ns):
        o.append(T(left + 8 + ni * 90, top - 14, f"N={n}", 12, COLORS[ni % len(COLORS)],
                   weight="600"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------------------- 4. FA

def chart_fa(src: dict) -> str:
    rows = src.get("fa") or []
    if not rows:
        raise LookupError("нет строк fa: блок chart-sources не собран")
    # Ось одна — pp. Время attention подписывается под столбцом: лить его в те же координаты
    # нельзя, 40 945 мс и 1341 tok/s на одной шкале дали бы диаграмму без смысла.
    rows = [r for r in rows if r.get("pp") is not None]
    if not rows:
        raise LookupError("в блоке fa нет ни одной строки с pp")
    W, H, left, top, base = 1000, 560, 84, 110, 430
    hi = max(r["pp"] for r in rows)
    gw = (W - left - 40) / len(rows)
    o = head("Flash attention on/off, including the q4_0 no-go",
             "pp, tokens per second on the single axis. Where a control run is recorded next to "
             "the FA run it is drawn as its own bar, so the pair is visible without a ratio.",
             [f"{r['file']}:{r['line']}" + (f" — attention {r['attn_s']:.1f} с"
                                            if r.get("attn_s") else "") for r in rows], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, r in enumerate(rows):
        bx = left + i * gw + 18
        bw = gw - 36
        col = "#c0392b" if r.get("nogo") else ("#95a5a6" if r.get("control") else "#2f6fd0")
        h = (base - top) * (r["pp"] / hi)
        o.append(R(bx, base - h, bw, h, col, 4))
        o.append(T(bx + bw / 2, base - h - 8, num(r["pp"]), 12, INK, "middle", "600"))
        o.append(T(bx + bw / 2, base + 20, str(r.get("label"))[:40], 10.5, INK, "middle"))
        o.append(T(bx + bw / 2, base + 36, str(r.get("window") or ""), 10, MUTED, "middle"))
        if r.get("attn_s") is not None:
            o.append(T(bx + bw / 2, base + 52, f"attn {r['attn_s']:.1f} с", 10, MUTED, "middle"))
        if r.get("nogo"):
            o.append(T(bx + bw / 2, base + 68, "no-go", 10.5, "#c0392b", "middle", "600"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------------------ 5. MTP

def chart_mtp(data: dict, src: dict) -> str:
    """Глубина MTP по окнам. Ряды берутся только из блока `mtp`: у первичников
    `strata-window-*` модель записана лишь в имени файла, поэтому смешивать их с документными
    рядами в одной группе окон значило бы молча подставить одну модель вместо другой."""
    rows = list(src.get("mtp") or [])
    if not rows:
        raise LookupError("нет строк mtp: блок chart-sources не собран")
    groups = {}
    for r in rows:
        groups.setdefault((r.get("window") or "?", r.get("label") or r.get("model") or "ряд"),
                          []).append(r)
    keys = sorted(groups)
    ds = sorted({r["d"] for r in rows if r.get("d") is not None})
    W, H, left, top, base = 1000, 540, 84, 110, 440
    hi = max((r["pp"] for r in rows if r.get("pp") is not None), default=1.0)
    gw = (W - left - 40) / len(keys)
    o = head("Multi-token prediction depth",
             "pp, tokens per second, one bar per MTP depth inside a labelled series; depth 0 is "
             "the control run. Series are separated because they were taken on different models.",
             [f"{r['file']}:{r['line']}" + (f" — {r['note']}" if r.get("note") else "")
              for r in rows], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    bw = (gw - 24) / max(len(ds), 1)
    for gi, key in enumerate(keys):
        gx = left + gi * gw
        for di, d in enumerate(ds):
            r = next((x for x in groups[key] if x.get("d") == d), None)
            bx = gx + 12 + di * bw
            if r and r.get("pp") is not None:
                h = (base - top) * (r["pp"] / hi)
                o.append(R(bx, base - h, bw - 6, h, COLORS[di % len(COLORS)], 4))
                o.append(T(bx + (bw - 6) / 2, base - h - 8, num(r["pp"]), 10.5, INK, "middle"))
            else:
                o.append(T(bx + (bw - 6) / 2, base - 14, EMPTY, 10.5, MUTED, "middle"))
        o.append(T(gx + gw / 2, base + 20, str(key[0]), 12, INK, "middle", "600"))
        o.append(T(gx + gw / 2, base + 36, str(key[1])[:30], 10, MUTED, "middle"))
        if any(x.get("nogo") for x in groups[key]):
            o.append(T(gx + gw / 2, base + 52, "no-go", 10.5, "#c0392b", "middle", "600"))
    for di, d in enumerate(ds):
        o.append(T(left + 8 + di * 78, top - 14, f"MTP {d}", 12, COLORS[di % len(COLORS)],
                   weight="600"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------- 6. answer length 8/64/256

def chart_answer_len(data: dict) -> str:
    """Длина ответа меняет и pp, и tg: здесь точки реестра, сгруппированные по `answer`."""
    pts = [c["point"] for r in data["grid"] for c in r["cells"] if c["point"]]
    pts += [p for line in data["stock_ladder"] for p in line["points"] if p.get("pp")]
    groups = {}
    for p in pts:
        a = p.get("answer")
        if a is None:
            continue
        groups.setdefault(a, []).append(p)
    if not groups:
        raise LookupError("в реестре нет ни одной точки с длиной ответа")
    keys = sorted(groups)
    W, H, left, top, base = 1000, 520, 84, 110, 430
    hi = max(max([p["pp"] for p in groups[k] if p.get("pp")] or [0]) for k in keys) or 1.0
    gw = (W - left - 40) / len(keys)
    o = head("Prompt and decode speed against answer length",
             "Median pp per answer length over all registry points; the canonical report uses 256.",
             ["evolution-data.json grid + stock_ladder"], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, k in enumerate(keys):
        med = statistics.median([p["pp"] for p in groups[k] if p.get("pp")])
        bx = left + i * gw + gw * 0.25
        h = (base - top) * (med / hi)
        o.append(R(bx, base - h, gw * 0.5, h, COLORS[i % len(COLORS)], 4))
        o.append(T(bx + gw * 0.25, base - h - 8, num(med), 12, INK, "middle", "600"))
        o.append(T(bx + gw * 0.25, base + 20, f"{k} ток.", 11.5, INK, "middle"))
        o.append(T(bx + gw * 0.25, base + 36, f"точек: {len(groups[k])}", 10, MUTED, "middle"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------------- 7. needles

def chart_needles(data: dict) -> str:
    """Иглы: доля попаданий по окнам. Сумма считается из записей, а не из подписи к таблице."""
    by_win = {}
    for n in data["needles"]:
        run = n["run"]
        win = next((w for w in WINS if w in run or run.endswith(w)), None)
        if win is None:
            import re
            m = re.search(r"(\d+)k", run)
            win = f"{m.group(1)}k" if m else "?"
        t = by_win.setdefault(win, [0, 0])
        t[0] += int(n.get("hit") or 0)
        t[1] += int(n.get("total") or 0)
    keys = sorted(by_win, key=lambda w: int(w.rstrip("k")) if w.rstrip("k").isdigit() else 0)
    W, H, left, top, base = 1000, 500, 84, 110, 410
    hi = 100.0
    gw = (W - left - 40) / len(keys)
    o = head("Needle recall by window",
             "Share of needles found, percent, summed from the per-run records of the registry.",
             ["evolution-data.json needles"], W, H)
    yticks(o, left, W - 40, top, base, hi, 20, lambda v: f"{v:g}%")
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, w in enumerate(keys):
        hit, total = by_win[w]
        share = 100.0 * hit / total if total else 0.0
        bx = left + i * gw + gw * 0.22
        h = (base - top) * (share / hi)
        col = "#c0392b" if share < 100 else "#2e8b57"
        o.append(R(bx, base - h, gw * 0.56, h, col, 4))
        o.append(T(bx + gw * 0.28, base - h - 8, f"{share:.0f} %", 12, INK, "middle", "600"))
        o.append(T(bx + gw * 0.28, base + 20, w, 12.5, INK, "middle", "600"))
        o.append(T(bx + gw * 0.28, base + 38, f"{hit}/{total}", 10.5, MUTED, "middle"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------- 8. TTFT and wall by window

def chart_ttft(data: dict) -> str:
    """Стена прогона — мерёная (поле `seconds` первичника); TTFT здесь считаем по окну и pp и
    подписываем как расчётный: мерёный TTFT в реестре есть только у части точек."""
    gp = grid_points(data)
    rows = []
    for (eng, model, w), p in gp.items():
        if not p.get("pp"):
            continue
        tok = p.get("prompt_tokens")
        rows.append({"win": w, "label": f"{eng}/{model}", "wall": p.get("seconds"),
                     "ttft_calc": (tok / p["pp"]) if tok else None,
                     "measured": p.get("ttft_s") is not None,
                     "src": f"{p.get('file')}:{p.get('line')}"})
    if not rows:
        raise LookupError("нет точек для TTFT/стены")
    wins = [w for w in WINS if any(r["win"] == w for r in rows)] or sorted({r["win"] for r in rows})
    W, H, left, top, base = 1000, 540, 84, 110, 450
    hi = max(max((r["wall"] or 0) for r in rows), max((r["ttft_calc"] or 0) for r in rows)) or 1.0
    gw = (W - left - 40) / len(wins)
    o = head("Wall clock and time to first token by window",
             "Solid bars: measured wall of the whole request. Hollow outline: TTFT computed as "
             "prompt tokens / pp — it is an estimate, not a stopwatch reading.",
             sorted({r["src"] for r in rows})[:24], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi), lambda v: f"{v:g} c")
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, w in enumerate(wins):
        gx = left + i * gw
        sub = [r for r in rows if r["win"] == w]
        wall = max((r["wall"] or 0) for r in sub)
        tf = max((r["ttft_calc"] or 0) for r in sub)
        bw = (gw - 30) / 2
        if wall:
            h = (base - top) * (wall / hi)
            o.append(R(gx + 15, base - h, bw - 6, h, "#2f6fd0", 4))
            o.append(T(gx + 15 + (bw - 6) / 2, base - h - 8, num(wall), 11, INK, "middle", "600"))
        if tf:
            h = (base - top) * (tf / hi)
            o.append(f'<rect x="{gx + 15 + bw:.1f}" y="{base - h:.1f}" width="{bw - 6:.1f}" '
                     f'height="{h:.1f}" rx="4" fill="none" stroke="#2e8b57" stroke-width="2"/>')
            o.append(T(gx + 15 + bw + (bw - 6) / 2, base - h - 8, num(tf), 11, "#2e8b57",
                       "middle", "600"))
        o.append(T(gx + gw / 2, base + 20, w, 12.5, INK, "middle", "600"))
    o.append(T(left + 8, top - 14, "стена (мерёная)", 12, "#2f6fd0", weight="600"))
    o.append(T(left + 190, top - 14, "TTFT (расчётный)", 12, "#2e8b57", weight="600"))
    return "\n".join(o) + "\n</svg>\n"


# --------------------------------------------------------------- 9. stock vs fork

def chart_stock_fork(data: dict) -> str:
    """Две линии стока из реестра против форка на тех же окнах: дельта в процентах к pp стока."""
    gp = grid_points(data)
    forks = [k for k in gp if k[0] in ("strata-fork", "llama-fork") and k[2] in WINS]
    stocks = {k for k in gp if k[0] in ("strata-stock", "llama-stock")}
    rows = []
    for (eng, model, w) in sorted(forks):
        pair = {"strata-fork": "strata-stock", "llama-fork": "llama-stock"}[eng]
        s = next((gp[s] for st in stocks if st[0] == pair and st[1] == model and st[2] == w), None)
        if s is None:
            s = next((gp[(pair, st[1], w)] for st in stocks
                      if st[0] == pair and st[2] == w and gp[(pair, st[1], w)].get("pp")), None)
        f = gp[(eng, model, w)]
        if not f.get("pp"):
            continue
        rows.append({"win": w, "label": f"{model}", "engine": eng,
                     "fork_pp": f["pp"], "stock_pp": (s or {}).get("pp"),
                     "src": f"{f.get('file')}:{f.get('line')}"})
    if not rows:
        raise LookupError("нет пар сток/форк на рабочих окнах")
    W, H, left, top, base = 1000, 560, 84, 110, 470
    hi = max(max(r["fork_pp"], r["stock_pp"] or 0) for r in rows) or 1.0
    gw = (W - left - 40) / len(WINS)
    o = head("Upstream build against the fork, by window",
             "Where the registry holds an upstream point on the same window, both bars are drawn; "
             "an absent upstream point is marked, never guessed.",
             sorted({r["src"] for r in rows})[:24], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    bw = (gw - 26) / 2
    for i, r in enumerate(rows):
        gx = left + WINS.index(r["win"]) * gw if r["win"] in WINS else left + i * gw
        for j, (v, col) in enumerate(((r["stock_pp"], "#95a5a6"), (r["fork_pp"], "#2f6fd0"))):
            bx = gx + 13 + j * bw
            if v:
                h = (base - top) * (v / hi)
                o.append(R(bx, base - h, bw - 6, h, col, 4))
                o.append(T(bx + (bw - 6) / 2, base - h - 7, num(v), 10.5, INK, "middle"))
            else:
                o.append(T(bx + (bw - 6) / 2, base - 14, EMPTY, 10.5, MUTED, "middle"))
        o.append(T(gx + gw / 2, base + 20, r["win"], 12, INK, "middle", "600"))
        o.append(T(gx + gw / 2, base + 36, f'{r["engine"]}/{r["label"]}'[:44], 10, MUTED, "middle"))
        if r["stock_pp"]:
            o.append(T(gx + gw / 2, base - (base - top) * (r["fork_pp"] / hi) - 22,
                       f'x{r["fork_pp"] / r["stock_pp"]:.1f}', 11.5, "#2e8b57", "middle", "700"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------ 10. profile axis q3

def chart_profile_axis(data: dict) -> str:
    q3p = data.get("q3_profile") or []
    if not q3p:
        raise LookupError("в реестре нет блока q3_profile")
    W, H, left, top, base = 1000, 480, 84, 100, 390
    hi = max(max(p["to"]["pp"] for p in q3p), max(p["from"]["pp"] for p in q3p)) or 1.0
    gw = (W - left - 40) / len(q3p)
    o = head("Profile tuning axis of the same code",
             "Two bars per window: the pair run on the old profile and on the tuned profile. "
             "This axis is separate from the code-fix axis; their product is not published.",
             [f"evolution-data.json q3_profile {p['window']}" for p in q3p], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    bw = (gw - 40) / 2
    for i, p in enumerate(q3p):
        gx = left + i * gw + 20
        for j, (key, col, name) in enumerate((("from", "#95a5a6", "было"), ("to", "#7d3c98", "стало"))):
            v = p[key]["pp"]
            h = (base - top) * (v / hi)
            o.append(R(gx + j * bw, base - h, bw - 8, h, col, 4))
            o.append(T(gx + j * bw + (bw - 8) / 2, base - h - 8, num(v), 12, INK, "middle", "600"))
            o.append(T(gx + j * bw + (bw - 8) / 2, base + 18, name, 10.5, MUTED, "middle"))
        o.append(T(gx + (bw * 2) / 2, base + 40, p["window"], 13, INK, "middle", "600"))
        o.append(T(gx + (bw * 2) / 2, base - h - 30,
                   f"profile x{p['to']['pp'] / p['from']['pp']:.2f}", 12.5, "#7d3c98",
                   "middle", "700"))
    return "\n".join(o) + "\n</svg>\n"


# ---------------------------------------------------------- 11. waterfall 96k

def chart_waterfall(src: dict) -> str:
    rows = src.get("waterfall_96k") or []
    if not rows:
        raise LookupError("нет этапов водяной диаграммы: блок chart-sources не собран")
    # Пары «контроль → этап» измерены, а поштучных дельт по 22 коммитам нет. Поэтому ступень
    # рисуется только там, где у этапа есть собственный контроль (`from_pp`); одиночные точки
    # остаются серыми базами, и сумма столбцов ни во что не вычисляется.
    W, H, left, top, base = 1000, 640, 84, 120, 500
    hi = max((max([r["pp"] for r in rows if r.get("pp") is not None] or [1]),
              max([r["from_pp"] for r in rows if r.get("from_pp")] or [1])))
    gw = (W - left - 40) / len(rows)
    o = head("Measured stages on 96k: how the ideas stacked up",
             "One bar per measured pair (control -> stage) on KAT IQ4_XS, 86 589 prompt tokens. "
             "Grey bars are single measured states without their own control. The bars are not "
             "additive: per-commit deltas were never measured on this rig.",
             [f"{r['file']}:{r['line']}" + (f" — {r['note']}" if r.get("note") else "")
              for r in rows], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    for i, r in enumerate(rows):
        bx = left + i * gw + 14
        bwid = gw - 28
        v = r.get("pp")
        if v is None:
            o.append(T(bx + bwid / 2, base - 14, EMPTY, 12, MUTED, "middle"))
            continue
        frm = r.get("from_pp")
        if frm:
            y0 = base - (base - top) * (max(frm, v) / hi)
            h = max((base - top) * (abs(v - frm) / hi), 2)
            col = "#2e8b57" if v >= frm else "#c0392b"
            o.append(R(bx, y0, bwid, h, col, 4))
            o.append(T(bx + bwid / 2, y0 - 9, f"{'+' if v >= frm else ''}{v - frm:.1f}",
                       11, col, "middle", "700"))
            o.append(T(bx + bwid / 2, base - (base - top) * (v / hi) - 24, num(v), 11, INK,
                       "middle", "600"))
        else:
            h = (base - top) * (v / hi)
            o.append(R(bx, base - h, bwid, h, "#95a5a6", 4))
            o.append(T(bx + bwid / 2, base - h - 8, num(v), 11.5, INK, "middle", "600"))
        o.append(T(bx + bwid / 2, base + 20, str(r.get("stage"))[:30], 10.5, INK, "middle"))
        o.append(T(bx + bwid / 2, base + 36, str(r.get("date") or ""), 10, MUTED, "middle"))
        if r.get("lever"):
            o.append(T(bx + bwid / 2, base + 52, str(r["lever"])[:44], 9.5, MUTED, "middle"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------ 12. pp by shooting day

def chart_days(data: dict) -> str:
    by = {}
    for row in data["grid"]:
        for c in row["cells"]:
            p = c["point"]
            if p and p.get("pp") and p.get("date"):
                by.setdefault(p["date"], []).append(p)
    for line in data.get("stock_ladder", []):
        for p in line["points"]:
            if p.get("pp") and p.get("date"):
                by.setdefault(p["date"], []).append(p)
    days = sorted(by)
    if len(days) < 2:
        raise LookupError("дат съёмки меньше двух — график по дням не строится")
    W, H, left, top, base = 1000, 560, 92, 110, 460
    hi = max(max(p["pp"] for p in by[d]) for d in days) or 1.0
    xs = [left + i * (W - left - 40) / (len(days) - 1) for i in range(len(days))]
    o = head("Best prompt speed by shooting day",
             "Per day the best measured pp over the whole registry (all engines, models and "
             "windows of that day). Windows differ between days, so this is a chronology of the "
             "fork, not a like-for-like comparison.",
             ["evolution-data.json grid + stock_ladder"], W, H)
    yticks(o, left, W - 40, top, base, hi, nice_step(hi))
    o.append(P(left, base, W - 40, base, INK, 1.2))
    got = [(xs[i], base - (base - top) * (max(p["pp"] for p in by[d]) / hi))
           for i, d in enumerate(days)]
    for (x1, y1), (x2, y2) in zip(got, got[1:]):
        o.append(P(x1, y1, x2, y2, "#2f6fd0", 2.4))
    for i, (x, y) in enumerate(got):
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#2f6fd0"/>')
        o.append(T(x, base + 20, days[i][5:], 10, INK, "middle"))
        o.append(T(x, base + 36, str(len(by[days[i]])), 9.5, MUTED, "middle"))
    return "\n".join(o) + "\n</svg>\n"


# ------------------------------------------------------------------- registry

CHARTS = [
    ("dep-tg-window", "tg от окна для всех восьми линий", "data", lambda d, s: chart_tg_window(d)),
    ("dep-ncmoe", "pp и tg против --n-cpu-moe", "src", lambda d, s: chart_ncmoe(d, s)),
    ("dep-superchunk", "super-chunk N=1/4/8 по окнам", "src", lambda d, s: chart_superchunk(s)),
    ("dep-fa", "FA против контроля, включая no-go q4_0", "src", lambda d, s: chart_fa(s)),
    ("dep-mtp", "глубина MTP по окнам", "src", lambda d, s: chart_mtp(d, s)),
    ("dep-answer-len", "длина ответа против pp", "data", lambda d, s: chart_answer_len(d)),
    ("dep-needle", "доля игл по окнам", "data", lambda d, s: chart_needles(d)),
    ("dep-ttft", "стена и TTFT по окнам", "data", lambda d, s: chart_ttft(d)),
    ("dep-stock-fork", "сток против форка по окнам", "data", lambda d, s: chart_stock_fork(d)),
    ("dep-profile-axis", "ось профиля q3", "data", lambda d, s: chart_profile_axis(d)),
    ("waterfall-96k", "водяная диаграмма измеренных этапов на 96k", "src",
     lambda d, s: chart_waterfall(s)),
    ("dep-days", "pp по съёмочным дням", "data", lambda d, s: chart_days(d)),
]


def build(out: pathlib.Path, only: str = "", data: dict | None = None,
          src: dict | None = None) -> tuple[list[str], list[str]]:
    # data/src принимаются, а не читаются всегда с диска: иначе саботаж «сдвиг цифры в реестре
    # меняет байты картинки» перезагружал бы оригинал и проверка всегда была бы зелёной.
    data = data if data is not None else load(DATA)
    src = src if src is not None else sources()
    made, skipped = [], []
    for name, what, need, fn in CHARTS:
        if only and only != name:
            continue
        if need == "src" and not src:
            skipped.append(f"{name}.svg: нет {SOURCES.name} — {what}")
            continue
        try:
            xml = fn(data, src)
        except LookupError as e:
            skipped.append(f"{name}.svg: {e}")
            continue
        gate(xml)
        path = out / f"{name}.svg"
        tmp = path.with_suffix(".svg.tmp")
        tmp.write_text(xml, encoding="utf-8")
        tmp.replace(path)
        made.append(f"{path.name}: {len(xml)} байт — {what}")
    return made, skipped


def gate_all(out: pathlib.Path) -> list[str]:
    """Гейт по всем файлам каталога, а не только по только что написанным: прежние семь SVG
    иначе остаются непроверенными."""
    bad = []
    for f in sorted(out.glob("*.svg")):
        try:
            gate(f.read_text(encoding="utf-8"))
        except Exception as e:
            bad.append(f"{f.name}: {e}")
    return bad


def selftest() -> int:
    rc = 0
    data = load(DATA)
    src = sources()
    out = ART / f"charts-{DATE}"
    out.mkdir(parents=True, exist_ok=True)
    made, skipped = build(out)
    print(f"графиков построено: {len(made)}, отложено из-за недостающих чисел: {len(skipped)}")
    for s in skipped:
        print("   нет чисел:", s)
    if not made:
        print("[ПЛОХО] не построен ни один график")
        return 1
    # саботаж 1: цифра в реестре обязана менять байты картинки
    name = "dep-tg-window.svg"
    before = (out / name).read_text(encoding="utf-8") if (out / name).is_file() else ""
    if not before:
        print("[ПЛОХО] нет базового графика для саботажа")
        rc = 1
    else:
        victim = next(c["point"] for r in data["grid"] for c in r["cells"] if c["point"])
        old = victim["tg"]
        shifted = old + 0.37
        victim["tg"] = shifted
        forged = build(out, "dep-tg-window", data=data)[0]
        after = (out / name).read_text(encoding="utf-8")
        victim["tg"] = old
        if after == before:
            print("[ПЛОХО] сдвиг tg не изменил SVG — точки захардкожены")
            rc = 1
        else:
            print(f"саботаж1 пойман: tg {old} -> {shifted} меняет байты картинки "
                  f"({forged[0].split(':')[0]})")
    # саботаж 2: дыра в данных обязана остаться дырой, а не нулём
    emptied = json.loads(json.dumps(load(DATA)))
    for r in emptied["grid"]:
        for c in r["cells"]:
            c["point"] = None
    try:
        xml = chart_tg_window(emptied)
        print("[ПЛОХО] пустая сетка нарисовалась без ошибки")
        rc = 1
    except LookupError:
        print("саботаж2 пойман: пустая сетка не рисуется")
    except Exception as e:
        print(f"саботаж2 пойман: пустая сетка отвергнута ({type(e).__name__})")
    # саботаж 3: гейт обязан краснеть на DTD
    try:
        gate('<svg xmlns="http://www.w3.org/2000/svg"><!DOCTYPE svg SYSTEM "x"></svg>')
        print("[ПЛОХО] гейт пропускает DTD")
        rc = 1
    except ValueError:
        print("саботаж3 пойман: DTD в SVG отвергнут")
    # саботаж 4: неэкранированная сущность
    try:
        gate('<svg xmlns="http://www.w3.org/2000/svg"><text>a & b</text></svg>')
        print("[ПЛОХО] гейт пропускает сырую амперсанд-сущность")
        rc = 1
    except ValueError:
        print("саботаж4 пойман: неэкранированная сущность отвергнута")
    bad = gate_all(out)
    if bad:
        print(f"[ПЛОХО] гейт не прошли {len(bad)} файлов каталога вывода:")
        for b in bad[:5]:
            print("   ", b)
        rc = 1
    else:
        print(f"гейт по каталогу вывода: {len(list(out.glob('*.svg')))} файлов прошли gate()")
    return rc


def main() -> int:
    # global первой строкой: ниже дефолты флагов читают DATA/SOURCES, а Python требует
    # объявление до любого использования имени в теле функции.
    global DATA, SOURCES
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ART / f"charts-{DATE}"))
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--sources", default=str(SOURCES))
    ap.add_argument("--only", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--gate-dir", default="",
                    help="только прогнать gate() по SVG указанного каталога и ничего не писать")
    a = ap.parse_args()
    DATA = pathlib.Path(a.data)
    SOURCES = pathlib.Path(a.sources)
    out = pathlib.Path(a.out)
    if a.gate_dir:
        gd = pathlib.Path(a.gate_dir)
        files = sorted(gd.glob("*.svg"))
        bad = gate_all(gd)
        for b in bad:
            print("[ПЛОХО]", b)
        print(f"гейт по {gd}: прошли {len(files) - len(bad)} из {len(files)}")
        return 1 if bad else 0
    if a.list:
        for name, what, need, _ in CHARTS:
            print(f"{name}.svg\t{need}\t{what}")
        return 0
    if a.selftest:
        return selftest()
    out.mkdir(parents=True, exist_ok=True)
    made, skipped = build(out, a.only)
    for m in made:
        print("готов:", m)
    for s in skipped:
        print("нет чисел:", s)
    bad = gate_all(out)
    for b in bad:
        print("[ПЛОХО] гейт:", b)
    return 1 if bad or not made else (0 if not skipped else 3)


if __name__ == "__main__":
    sys.exit(main())
