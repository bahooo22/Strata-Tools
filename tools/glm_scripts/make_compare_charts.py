#!/usr/bin/env python3
"""Две сравнительные SVG-диаграммы по проверенным данным profiles.md.

    quant-compare.svg  — квант против кванта на одной модели (KAT Coder, heretic), pp и tg.
    models-windows.svg — тепловая матрица pp по моделям и окнам 64k–160k; пропуск = серое «—».

Источники чисел (пересняты 10.11 мерой chart_literal_anchors_2026-11-11.py; прежде здесь
стояли мёртвые ссылки :268-276 для HauhauCS - там аудит VRAM, и :180 для llmfan - там диалог 80k):
  profiles.md:193-196  KAT IQ4_XS 64k 1050.5/24.2, 80k 1025.1/24.3, 96k 987.3/23.3, 128k 890.8/20.2
  profiles.md:127,129  KAT Q5_K_S (coder) 96k 704.4/20.08, 128k 694.1/19.3
  profiles.md:46,59,72 HauhauCS IQ4_XS 64k 901.0/19.47, 80k 868.8/19.00, 96k 838.9/18.64
  profiles.md:205,128,117,103  llmfan Q5_K_S 80k 700.4/17.1, 96k 710.7/20.11, 128k 702.2/19.4,
                       160k 279.1/16.68
  profiles.md:252-256  heretic Q4_K_M в llama (серия J/K, ncmoe 33) 64k 883.0, 80k 871.0,
                       96k 853.3, 128k 799.3, 160k 777.4
  profiles.md:282,206  тот же heretic в кванте Q5_K_S 96k 678.7/18.04, 128k 660.5 (07.11, ncmoe 32)
  profiles.md:225-229  Страта heretic Q4_K_M 64k 1386.5, 80k 1273.0, 96k 1215.6, 128k 1026.1, 160k 932.4

`llmfan46 Q5_K_S` и `heretic Q5_K_S` - один GGUF (profiles.md:117), но фасеты линии это различают:
в QUANT модель подписана как heretic, в MODELS - как llmfan, и привязка по имени считает их двумя
линиями. Это осознанный остаток: переименование сдвинуло бы опубликованные диаграммы, а не числа.

Два режима чисел (§2.7): по умолчанию клетки берутся из литералов этого файла (опубликованные
диаграммы обязаны оставаться побайтово прежними - это проверяет --check), а с `--data ФАЙЛ`
числа ищутся в выжимке `extract_numbers.py --json` по ИМЕНИ линии (движок/сборка/модель/квант)
и окну. Подбор по значению запрещён: клетка без именованной привязки остаётся пропуском и
попадает в отчёт `--report`, а не подгоняется под прежний график.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import xml.etree.ElementTree as ET

OUT = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/assets")
BG, INK, MUTED, GRID = "#f7f8fa", "#1c2733", "#6b7684", "#dfe3e8"
BLUE, GREEN, RED, GRAY, ORANGE = "#2f6fd0", "#2e8b57", "#c0392b", "#95a5a6", "#d68910"
FONT = "Segoe UI, Roboto, Helvetica, Arial, sans-serif"


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def T(x, y, s, size=13, fill=INK, anchor="start", weight="400"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{esc(s)}</text>')


def R(x, y, w, h, fill, rx=3, op=1.0):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w,0):.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" opacity="{op}"/>'


def L(x1, y1, x2, y2, stroke=GRID, w=1):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{w}"/>'


# ---------------------------------------------------------------- линии диаграмм

FKEYS = ("engine", "build", "model", "quant")
CONFIRM_TOL = 0.05


def FACET(engine=None, build=None, model=None, quant=None):
    """Имя линии четырьмя словами. Именно по ним клетка ищется в выжимке: число без имени
    линии в привязке не участвует (подбор по значению планом запрещён)."""
    return {"engine": engine, "build": build, "model": model, "quant": quant}


# ---------------------------------------------------------------- quant compare

QUANT = [
    # группа, окно, q4 pp/tg + её линия, q5 pp/tg + её линия, подпись q5
    ("KAT Coder", "96k", 987.3, 23.3, FACET("llama", "fork", "kat", "IQ4_XS"),
     704.4, 20.1, FACET("llama", "fork", "kat", "Q5_K_S"), "Q5_K_S"),
    ("KAT Coder", "128k", 890.8, 20.2, FACET("llama", "fork", "kat", "IQ4_XS"),
     694.1, 19.3, FACET("llama", "fork", "kat", "Q5_K_S"), "Q5_K_S"),
    ("heretic", "96k", 853.3, 20.3, FACET("llama", "fork", "heretic", "Q4_K_M"),
     678.7, 18.0, FACET("llama", "fork", "heretic", "Q5_K_S"), "Q5_K_S"),
    ("heretic", "128k", 799.3, 18.9, FACET("llama", "fork", "heretic", "Q4_K_M"),
     660.5, 16.4, FACET("llama", "fork", "heretic", "Q5_K_S"), "Q5_K_S (07.11)"),
]


def load_index(path):
    """Записи выжимки, годные для привязки: pp/tg с окном и хотя бы одним named-фасетом."""
    obj = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    recs = obj["records"] if isinstance(obj, dict) and "records" in obj else obj
    idx = []
    for r in recs:
        if r.get("unit") not in ("pp", "tg") or not r.get("window"):
            continue
        f = r.get("facets") or {}
        if not any(f.get(k) for k in FKEYS):
            continue
        idx.append((tuple(f.get(k) for k in FKEYS), r["window"], r["unit"],
                    r["value"], r.get("ctx") or ""))
    if not idx:
        raise SystemExit("ПРОВАЛ: в %s нет ни одной pp/tg-записи с фасетом линии - привязывать нечем"
                         % path)
    return idx


def lookup(idx, line, window, unit="pp"):
    """(значение, якорь, статус) по именам линии и окну.

    Названные серией фасеты обязаны совпасть; фасет, которого в записи нет, не запрещает
    совпадение (строка могла не назвать сборку). Несколько разных значений под одну клетку -
    неоднозначность: число не выбираем, статус его и так покажет.
    """
    want = tuple(line.get(k) for k in FKEYS)
    hits = {}
    for f, w, u, v, c in idx:
        if w != window or u != unit:
            continue
        if any(x is not None and x != y for x, y in zip(want, f)):
            continue
        hits.setdefault(v, c)
    if not hits:
        return None, None, "нет линии с такими именами"
    if len(hits) > 1:
        return None, "; ".join(sorted(hits.values())), "%d разных значений" % len(hits)
    (v, c), = hits.items()
    return v, c, "ок"


def resolve(idx):
    """QUANT и MODELS с числами из выжимки + построчный отчёт «клетка → значение → якорь».

    Правило подтверждения: имя линии в диаграмме обязано различать серию. Если под тем же
    именем и окном выжимка даёт число, отличное от нарисованного литералом, серия не
    идентифицирована - в корпусе под одним именем лежат разные дни сетки и разные тюнинги
    (HauhauCS IQ4_XS: 901.0 на 08.11 при ncmoe 28 и 975.8 на 10.11 при ncmoe 33). Такую линию
    гасим целиком: молча подставить число другой серии значило бы нарисовать другой график.
    """
    def key(line):
        return "|".join(v for v in (line.get(k) for k in FKEYS) if v)

    cells = []
    for grp, win, q4, t4, l4, q5, t5, l5, _name5 in QUANT:
        for line, pp_d, tg_d in ((l4, q4, t4), (l5, q5, t5)):
            cells.append({"line": line, "k": key(line), "cell": "%s %s %s" % (grp, win, key(line)),
                          "win": win, "pp_d": pp_d, "tg_d": tg_d})
    for name, vals, line in MODELS:
        for w, dv in zip(WINDOWS, vals):
            cells.append({"line": line, "k": key(line), "cell": "%s | %s" % (name, w),
                          "win": w, "pp_d": dv, "tg_d": None})

    def differs(c):
        out = []
        for unit, v, d in (("pp", c["pp"], c["pp_d"]), ("tg", c["tg"], c["tg_d"])):
            if v is not None and d is not None and abs(v - d) > CONFIRM_TOL:
                out.append("%s данные %s против диаграммы %s" % (unit, fmt(v), fmt(d)))
        return out

    clash = {}
    for c in cells:
        c["pp"], c["cpp"], c["s"] = lookup(idx, c["line"], c["win"])
        if c["tg_d"] is None:
            c["tg"], c["ctp"], c["stg"] = None, None, "-"
        else:
            c["tg"], c["ctp"], c["stg"] = lookup(idx, c["line"], c["win"], "tg")
        for msg in differs(c):
            clash.setdefault(c["k"], []).append(msg)

    rows = []
    for c in cells:
        pp, tg, s, stg, ctx = c["pp"], c["tg"], c["s"], c["stg"], c["cpp"]
        if c["k"] in clash:
            pp = tg = None
            s = "серия не подтверждена (%s)" % clash[c["k"]][0]
            if stg != "-":
                stg = s if not differs(c) else "расхождение (%s)" % differs(c)[0]
        rows.append({"cell": c["cell"], "line": c["k"], "pp": pp, "ctx": ctx, "status": s,
                     "tg": tg, "tg_status": stg, "default": c["pp_d"]})
        c["pp"], c["tg"] = pp, tg

    q = cells[:2 * len(QUANT)]
    quant = [(grp, win, c4["pp"], c4["tg"], l4, c5["pp"], c5["tg"], l5, name5)
             for (grp, win, _q4, _t4, l4, _q5, _t5, l5, name5), c4, c5
             in zip(QUANT, q[0::2], q[1::2])]
    models, i = [], 2 * len(QUANT)
    for name, vals, line in MODELS:
        chunk = cells[i:i + len(WINDOWS)]
        models.append((name, [c["pp"] for c in chunk], line))
        i += len(WINDOWS)
    return quant, models, rows


def fmt(v):
    return "-" if v is None else "%.1f" % v


def render_rows(rows):
    """Текст отчёта привязки: клетка, число, статус, якорь. Статус не обрезаем - в нём оба
    числа расхождения, и именно он объясняет, почему клетка осталась пропуском."""
    return ["%-44s pp=%-7s %-76s tg=%-6s %-20s %s"
            % (r["cell"], fmt(r["pp"]), r["status"], fmt(r["tg"]), r["tg_status"],
               r["ctx"] or "")
            for r in rows]


def chart_quant(quant=None, note=None) -> str:
    quant = QUANT if quant is None else quant
    W, H = 980, 520
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', R(0, 0, W, H, BG, 0)]
    o.append(T(28, 42, "One model, two quants: what the heavier quant costs at 96k and 128k", 21, INK, weight="600"))
    o.append(T(28, 68, "llama.cpp fork, master.txt, 128-256 response tokens. Bar = pp, label = pp and tg.", 13, MUTED))
    base = 400.0
    scale = (base - 150.0) / 1100.0
    gw = (W - 56) / len(quant)
    for i, (grp, win, q4, t4, l4, q5, t5, l5, q5name) in enumerate(quant):
        gx = 28 + i * gw
        o.append(T(gx + gw / 2, 110, f"{grp}, {win}", 14, INK, "middle", "600"))
        bw = gw / 2 - 26
        for j, (pp, tg, name, col) in enumerate(((q4, t4, l4["quant"], BLUE),
                                                (q5, t5, q5name, ORANGE))):
            bx = gx + 18 + j * (bw + 16)
            if pp is None:
                # клетка без именованной привязки: пустое место с подписью, а не подогнанное число
                o.append(R(bx, base - 5, bw, 5, col, 3, 0.35))
                o.append(T(bx + bw / 2, base - 16, "не подтверждено", 10.5, MUTED, "middle"))
                o.append(T(bx + bw / 2, base + 20, name, 11.5, MUTED, "middle"))
                continue
            h = pp * scale
            o.append(R(bx, base - h, bw, h, col, 4, 0.9))
            o.append(T(bx + bw / 2, base - h - 24, f"{pp:.1f}", 13.5, INK, "middle", "600"))
            o.append(T(bx + bw / 2, base - h - 9,
                       ("tg %.1f" % tg) if tg is not None else "tg нет", 11, MUTED, "middle"))
            o.append(T(bx + bw / 2, base + 20, name, 11.5, MUTED, "middle"))
        o.append(T(gx + gw / 2, base + 44, "Q4-класс" if i % 2 == 0 else "Q5-класс", 10.5, GRAY, "middle"))
    o.append(L(28, base, W - 28, base, INK, 1.2))
    for v in (0, 200, 400, 600, 800, 1000):
        y = base - v * scale
        o.append(L(28, y, 40, y, GRAY))
        o.append(T(24, y + 4, str(v), 10, MUTED, "end"))
    o.append(T(28, H - 52, "heretic Q4_K_M 96k/128k: ncmoe 33, серия J/K 08.11 (:252-256). heretic Q5_K_S 96k: ncmoe 33 (:282), "
                           "128k: ncmoe 32 и -ub 2048, 07.11 (:205-206).", 11.5, MUTED))
    if note is None:
        o.append(T(28, H - 32, "KAT IQ4_XS 96k/128k: ncmoe 30, -ub 8192, 07.11 (:195-196). KAT Q5_K_S: ncmoe 32, 05.11 (:127-130):", 11.5, MUTED))
        o.append(T(28, H - 12, "пара KAT снята в разные дни, строгого A/B по квантам здесь нет.", 11.5, MUTED))
    else:
        o.append(T(28, H - 32, note, 11.5, MUTED))
        o.append(T(28, H - 12, "Числа и ctx берутся из выжимки extract_numbers.py, привязка - по имени линии и окну.", 11.5, MUTED))
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- models x windows

WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
MODELS = [
    ("Страта · heretic Q4_K_M", [1386.5, 1273.0, 1215.6, 1026.1, 932.4],
     FACET("strata", "fork", "heretic", "Q4_K_M")),
    ("llama · KAT IQ4_XS", [1050.5, 1025.1, 987.3, 890.8, None], FACET("llama", "fork", "kat", "IQ4_XS")),
    ("llama · heretic Q4_K_M (33)", [883.0, 871.0, 853.3, 799.3, 777.4],
     FACET("llama", "fork", "heretic", "Q4_K_M")),
    ("llama · HauhauCS IQ4_XS", [901.0, 868.8, 838.9, None, None], FACET("llama", "fork", "hauhau", "IQ4_XS")),
    ("llama · llmfan Q5_K_S", [None, 700.4, 710.7, 702.2, 279.1], FACET("llama", "fork", "llmfan", "Q5_K_S")),
    ("llama · KAT Q5_K_S", [None, None, 704.4, 694.1, None], FACET("llama", "fork", "kat", "Q5_K_S")),
]


def heat(v: float | None) -> str:
    if v is None:
        return "#e6e9ee"
    t = max(0.0, min(1.0, (v - 600.0) / 800.0))
    r = int(232 - 120 * t)
    g = int(240 - 60 * t)
    b = int(250 - 10 * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def chart_models(models=None, note=None) -> str:
    models = MODELS if models is None else models
    W = 980
    rh = 46
    H = 170 + rh * len(models) + 92
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', R(0, 0, W, H, BG, 0)]
    o.append(T(28, 42, "Prefill pp by model and window: where each engine and quant lands", 21, INK, weight="600"))
    o.append(T(28, 68, "Cells: pp (tok/s) on master.txt; grey — no point for that model/window. Colour scale 600–1400 pp.", 13, MUTED))
    x0, y0 = 330, 100
    cw = (W - 56 - (x0 - 28)) / len(WINDOWS)
    for j, w in enumerate(WINDOWS):
        o.append(T(x0 + j * cw + cw / 2, y0 + 16, w, 13, INK, "middle", "600"))
    for i, spec in enumerate(models):
        name, vals = spec[0], spec[1]
        y = y0 + 30 + i * rh
        o.append(T(28, y + rh / 2 + 5, name, 13, INK))
        for j, v in enumerate(vals):
            cx = x0 + j * cw
            o.append(R(cx + 4, y + 4, cw - 8, rh - 8, heat(v), 5))
            label = f"{v:.0f}" if v is not None else "—"
            o.append(T(cx + cw / 2, y + rh / 2 + 5, label, 13.5, INK if v else MUTED, "middle", "600" if v else "400"))
    o.append(T(28, H - 72, "Страта: prefill 2048, MTP 0, KV q4_0, FA all, super N=4 (profiles.md:220-221). llama: ncmoe 28-30 для KAT IQ4_XS и HauhauCS,", 11.5, MUTED))
    if note is None:
        # публикация из литералов: обязано быть названо место, где каждое число лежит в первичнике
        o.append(T(28, H - 52, "ncmoe 32 для обеих Q5 и 33 для heretic Q4_K_M; съёмка 05-08.11. Пропуски не интерполируются.", 11.5, MUTED))
        o.append(T(28, H - 30, "Источники: profiles.md:193-196 KAT IQ4_XS, :225-229 Страта, "
                               ":252-256 heretic (серия J/K), :46/:59/:72 HauhauCS.", 11.5, MUTED))
        o.append(T(28, H - 12, "profiles.md:103/:117/:128/:130 llmfan Q5, :127/:129 KAT Q5.", 11.5, MUTED))
    else:
        o.append(T(28, H - 52, note, 11.5, MUTED))
        o.append(T(28, H - 30, "Источники: имена линий и окон в выжимке extract_numbers.py, ctx = файл:строка.", 11.5, MUTED))
    o.append("</svg>")
    return "\n".join(o)


def build(data=None):
    """Пары (имя файла, тело SVG) и отчёт привязки; без data - опубликованные литералы."""
    if data is None:
        return [("quant-compare.svg", chart_quant()), ("models-windows.svg", chart_models())], []
    idx = load_index(data)
    quant, models, rows = resolve(idx)
    n_ok = sum(1 for r in rows if r["pp"] is not None)
    note_q = ("extract_numbers --data: %d из %d клеток подтверждены именем линии и окном, "
              "остальные - пропуск (имя линии не различает серии)." % (n_ok, len(rows)))
    return ([("quant-compare.svg", chart_quant(quant, note_q)),
             ("models-windows.svg", chart_models(models, note_q))], rows)


NUMBERS = pathlib.Path(__file__).resolve().parent.parent / "2026-11-11_session" / "numbers-2026-11-11.json"


def selftest() -> int:
    """Меры: дефолт без --data побайтово равен опубликованному SVG; привязка берёт число своей
    линии; клетка без имени - пропуск; неоднозначность - пропуск; индекс из самих литералов
    подтверждает все 31 клетку с нарисованным числом (7 пропусков литерала подтверждать нечему -
    механизм не пуст); одно расхождение гасит всю серию целиком; на реальных данных ни одна
    клетка не рисует число, не подтверждённое привязкой."""
    ok = total = 0

    def check(name, cond, note=""):
        nonlocal ok, total
        total += 1
        print("%s  %s%s" % ("PASS" if cond else "FAIL", name, (" | " + note) if note and not cond else ""))
        ok += 1 if cond else 0

    for name, body in build()[0]:
        disk = OUT / name
        check("дефолт без --data воспроизводит опубликованный %s побайтово" % name,
              disk.exists() and disk.read_text(encoding="utf-8") == body,
              "нет файла на диске" if not disk.exists() else "разошлось с %s" % disk)
    idx = [(("llama", "fork", "heretic", "Q4_K_M"), "96k", "pp", 853.3, "docs/m.md:10"),
           (("llama", "fork", "heretic", "Q4_K_M"), "96k", "tg", 20.3, "docs/m.md:10"),
           (("llama", "fork", "kat", "IQ4_XS"), "96k", "pp", 999.9, "docs/m.md:11"),
           (("llama", "stock", "kat", "IQ4_XS"), "96k", "pp", 700.0, "docs/m.md:12")]
    check("привязка берёт число той линии, что названа, а не соседней сборки",
          lookup(idx, FACET("llama", "fork", "kat", "IQ4_XS"), "96k") == (999.9, "docs/m.md:11", "ок")
          and lookup(idx, FACET("llama", "stock", "kat", "IQ4_XS"), "96k")[0] == 700.0,
          str(lookup(idx, FACET("llama", "fork", "kat", "IQ4_XS"), "96k")))
    check("клетка без именованной привязки - пропуск с причиной, а не ноль и не чужое число",
          lookup(idx, FACET("llama", "fork", "llmfan", "Q5_K_S"), "96k")
          == (None, None, "нет линии с такими именами"))
    check("несколько разных значений под одну клетку - неоднозначность, число не выбирается",
          lookup(idx + [(("llama", "fork", "heretic", "Q4_K_M"), "96k", "pp", 860.0, "docs/m.md:99")],
                 FACET("llama", "fork", "heretic", "Q4_K_M"), "96k")[0] is None)
    def lit_index(drop=None, add=()):
        """Индекс из самих литералов диаграмм: контроль на то, что механизм привязки не пуст.
        drop=(имена линии, окно, единица) убирает запись, add дописывает свою: мутант обязан
        ЗАМЕНИТЬ число, иначе lookup честно вернул бы «2 разных значений», а не расхождение."""
        out = []
        for _grp, win, q4, t4, l4, q5, t5, l5, _n in QUANT:
            for line, pp, tg in ((l4, q4, t4), (l5, q5, t5)):
                fk = tuple(line.get(k) for k in FKEYS)
                out.append((fk, win, "pp", pp, "lit"))
                out.append((fk, win, "tg", tg, "lit"))
        for _name, vals, line in MODELS:
            for w, v in zip(WINDOWS, vals):
                if v is not None:
                    out.append((tuple(line.get(k) for k in FKEYS), w, "pp", v, "lit"))
        return [x for x in out if x[:3] != (drop or ())] + list(add)

    _q, _m, lit_rows = resolve(lit_index())
    lit_need = [r for r in lit_rows if r["default"] is not None]
    check("индекс из самих литералов подтверждает каждую клетку с нарисованным числом: "
          "механизм привязки не пуст",
          len(lit_rows) == 38 and len(lit_need) == 31 and all(r["pp"] is not None for r in lit_need),
          "%d из 38 клеток с литералом, не подтверждено %d"
          % (len(lit_need), sum(1 for r in lit_need if r["pp"] is None)))
    heretic = ("llama", "fork", "heretic", "Q4_K_M")
    _q, _m, bad_rows = resolve(lit_index(drop=(heretic, "128k", "pp"),
                                           add=[(heretic, "128k", "pp", 1111.1, "docs/m.md:77")]))
    hurt = [r for r in bad_rows if r["line"] == "|".join(v for v in heretic if v)]
    check("одно расхождение гасит всю серию, а не подменяет половину клеток; причина с обоими числами",
          len(hurt) == 7 and all(r["pp"] is None and "серия не подтверждена" in r["status"]
                                 for r in hurt)
          and any("1111.1" in r["status"] and "799.3" in r["status"] for r in hurt),
          str([(r["cell"], r["status"][:60]) for r in hurt]))
    if not NUMBERS.exists():
        print("ПРОВАЛ МЕРЫ: нет %s - привязка на реальных данных не проверялась" % NUMBERS)
        return 2
    _files, rows = build(str(NUMBERS))
    drawn = [r for r in rows if r["pp"] is not None]
    silent = ["%s: %s против %s" % (r["cell"], fmt(r["pp"]), fmt(r["default"])) for r in drawn
              if r["default"] is not None and abs(r["pp"] - r["default"]) > CONFIRM_TOL]
    print("клеток: %d, с подтверждённым числом %d, причин: %s"
          % (len(rows), len(drawn),
             ", ".join(sorted({r["status"].split(":")[0] for r in rows if r["pp"] is None}))))
    check("в --data ни одна клетка не рисует число, не подтверждённое своей серией", not silent,
          "; ".join(silent[:6]))
    print("самопроверка: %d/%d зелёных" % (ok, total))
    return 0 if ok == total else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="выжимка extract_numbers --json: числа из неё, а не из литералов")
    ap.add_argument("--report", help="файл отчёта привязки (клетка → значение → якорь)")
    ap.add_argument("--out", default=str(OUT), help="каталог вывода SVG")
    ap.add_argument("--check", action="store_true", help="сверить с тем, что лежит в --out, не писать")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    out = pathlib.Path(a.out)
    files, rows = build(a.data)
    if rows:
        n_ok = sum(1 for r in rows if r["pp"] is not None)
        print("клеток с привязанным числом: %d из %d" % (n_ok, len(rows)))
        if a.report:
            pathlib.Path(a.report).write_text("\n".join(render_rows(rows)) + "\n", encoding="utf-8")
            print("отчёт привязки:", a.report)
    for name, body in files:
        if a.check:
            disk = out / name
            if not disk.exists() or disk.read_text(encoding="utf-8") != body:
                print("РАЗОШЛОСЬ: %s" % name)
                return 1
            print("ок (без записи):", name)
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(body, encoding="utf-8")
        ET.parse(out / name)
        print(name, (out / name).stat().st_size, "bytes, xml ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
