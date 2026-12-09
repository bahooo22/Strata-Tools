#!/usr/bin/env python3
"""Две SVG-диаграммы по выжимке stageK-chart-data.json: без сети и внешних библиотек.

    chart1: вклад шагов оптимизации на 96k (Страта q36 и llama форк), pp и tg.
    chart2: heretic Q4_K_M по окнам 64k-160k — pp до и после VRAM-фикса (лог-шкала).

Выход: docs/assets/progress-96k.svg и docs/assets/windows-vram.svg (рядом с витриной).

Числа читаются из `--src` (по умолчанию - снимок 09.11), а не зашиты в код: раньше chart1
собирался из JSON, тут же перезаписывался литералом и путь, и значения были непроверяемы.
Каждое число src обязано стоять в строке, названной в поле `source` своей записи (для
`origin: computed` - среднее по `inputs_pp` / `inputs_tg` плюс сверка со `stated_mean`, и все
слагаемые по тем же якорям); это мерит `--selftest`, а `--check` доказывает побайтовое
совпадение с опубликованными SVG. На диаграмме числа могут быть округлены до целого -
мера проверяет значение src, а не отрисованную строку, иначе округление выглядело бы подменой.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import math
import pathlib
import re
import sys

SRC = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session/stageK-chart-data.json")
ROOTS = (pathlib.Path(r"C:/Projects/Strata-3060Ti"), SRC.parent.parent)
OUT = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/assets")

BG = "#f7f8fa"
INK = "#1c2733"
MUTED = "#6b7684"
GRID = "#dfe3e8"
BLUE = "#2f6fd0"
GREEN = "#2e8b57"
RED = "#c0392b"
GRAY = "#95a5a6"
FONT = "Segoe UI, Roboto, Helvetica, Arial, sans-serif"


def _load_kernel_module():
    """XML-гейт не переизобретается: `gate()` берётся из make_kernel_progress_svg.py (:90-103)."""
    path = pathlib.Path(__file__).resolve().parent / "make_kernel_progress_svg.py"
    spec = importlib.util.spec_from_file_location("ker_ref", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ker_ref"] = mod
    spec.loader.exec_module(mod)
    return mod


gate = _load_kernel_module().gate


def esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def text(x, y, s, size=13, fill=INK, anchor="start", weight="400"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{esc(s)}</text>')


def rect(x, y, w, h, fill, rx=4, opacity=1.0):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w,0):.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" opacity="{opacity}"/>'


def line(x1, y1, x2, y2, stroke=GRID, width=1, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
            f'stroke-width="{width}"{d}/>')


def dot(x, y, r, fill, stroke="#ffffff", sw=2):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


# ---------------------------------------------------------------- chart 1

# Селекторы подписей: подстрока поля `step` в src -> короткая подпись на диаграмме.
# Каждый обязан дать ровно одну строку, иначе --selftest краснеет (молча подставить литерал
# нельзя - это ровно та схема, из-за которой числа chart1 нельзя было проверить).
SEL_STRATA = [("super-chunk N=1 (05.11)", "super N=1"),
              ("super-chunk N=4 (05.11)", "super N=4"),
              ("+ FA all, super N=4", "+ FA all"),
              ("super N=8 (08.11", "super N=8")]
SEL_LLAMA = [(", флаг off", "stream off"), (", флаг on", "stream on")]


def pick(rows, sel, group, problems):
    """Строки диаграммы из src по подписям; отклонения селекторов идут в problems, не в подмену."""
    out = []
    for needle, label in sel:
        hit = [r for r in rows if needle in r["step"]]
        if len(hit) != 1:
            problems.append("%s: подпись %r дала %d строк вместо одной" % (group, needle, len(hit)))
        else:
            out.append((label, hit[0]))
    return out


def chart1(data, problems=None) -> str:
    problems = [] if problems is None else problems
    W, H = 980, 470
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           rect(0, 0, W, H, BG, rx=0)]
    out.append(text(28, 42, "What each optimization step gave at 96k", 22, INK, weight="600"))
    out.append(text(28, 68, "KAT IQ4_XS, master.txt, KV q4_0, FA on. pp = prefill tok/s, tg = decode tok/s.",
                    13, MUTED))

    def panel(x0, y0, pw, title, sub, rows, scale_lo, scale_hi, color, note):
        out.append(rect(x0, y0, pw, 300, "#ffffff", rx=10))
        out.append(text(x0 + 18, y0 + 30, title, 15, INK, weight="600"))
        out.append(text(x0 + 18, y0 + 50, sub, 11.5, MUTED))
        bx0, bx1 = x0 + 190, x0 + pw - 74
        for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
            v = scale_lo + (scale_hi - scale_lo) * tick
            gx = bx0 + (bx1 - bx0) * tick
            out.append(line(gx, y0 + 68, gx, y0 + 68 + 34 * len(rows) + 4))
            out.append(text(gx, y0 + 68 + 34 * len(rows) + 20, f"{v:.0f}", 10.5, MUTED, "middle"))
        for i, (name, pp, tg) in enumerate(rows):
            cy = y0 + 84 + 34 * i
            out.append(text(x0 + 18, cy + 5, name, 12, INK))
            frac = (pp - scale_lo) / (scale_hi - scale_lo)
            bw = (bx1 - bx0) * max(0.0, min(1.0, frac))
            out.append(rect(bx0, cy - 10, bw, 20, color, rx=3, opacity=0.85))
            label = f"{pp:.1f}" + (f"  ·  tg {tg:.1f}" if tg else "")
            out.append(text(bx0 + bw + 8, cy + 4, label, 12, INK, weight="600"))
        out.append(text(x0 + 18, y0 + 300 - 14, note, 11, MUTED))

    strata = pick(data["chart1_strata"], SEL_STRATA, "strata", problems)
    llama = pick(data["chart1_96k"], SEL_LLAMA, "llama", problems)
    for group, chosen in (("strata", strata), ("llama", llama)):
        for label, r in chosen:
            if r["pp"] is None:
                problems.append("%s: ступень %r без точки (pp=null) на график не вынесена" % (group, label))
    strata = [(lb, r["pp"], r["tg"]) for lb, r in strata if r["pp"] is not None]
    llama = [(lb, r["pp"], r["tg"]) for lb, r in llama if r["pp"] is not None]

    panel(28, 88, 450, "Strata q36", "super-chunk и flash attention, 05–08.11", strata,
          700, 1400, BLUE, "4 точки, одни и те же модель и промпт; tg падает по мере роста pp.")

    panel(502, 88, 450, "llama форк", "upload stream + event lifetime, 07.11", llama,
          940, 1000, GREEN, "шкала 940–1000: шаг +2.5 % pp, tg без изменений — это предел копий.")

    out.append(text(28, 418, "Источник: glm/2026-11-09_session/stageK-chart-data.json (chart1_strata, chart1_96k),",
                    11.5, MUTED))
    out.append(text(28, 436, "каждое нарисованное число стоит в строке, названной в его source; "
                             "мера - --selftest (пустой список якорей = провал меры, не успех).",
                    11.5, MUTED))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- chart 2

def chart2(data) -> str:
    W, H = 980, 540
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           rect(0, 0, W, H, BG, rx=0)]
    out.append(text(28, 42, "heretic Q4_K_M: prefill before and after the VRAM fix", 22, INK, weight="600"))
    out.append(text(28, 68, "one master.txt prompt per window (64 641-139 262 tokens), 128-256 response tokens. "
                            "pp on a log scale; the morning collapse is one allocation layout, not the window.",
                    13, MUTED))

    rows = data["chart2_windows"]
    px0, px1 = 190, 790
    py0 = 150
    rh = 52
    lo, hi = 50.0, 1200.0

    def X(v):
        return px0 + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (px1 - px0)

    for tick in (50, 100, 200, 400, 800):
        gx = X(tick)
        out.append(line(gx, py0 - 22, gx, py0 + rh * len(rows) - 10))
        out.append(text(gx, py0 - 30, str(tick), 11, MUTED, "middle"))
    out.append(text(28, py0 - 30, "pp, tok/s (log)", 11, MUTED))

    for i, r in enumerate(rows):
        cy = py0 + rh * i + 24
        out.append(text(28, cy + 4, r["window"], 14, INK, weight="600"))
        out.append(text(80, cy + 4, f"{r['prompt_n']:,}".replace(",", " ") + " tok", 11.5, MUTED))
        before, after, six = r.get("pp_28_30"), r.get("pp_33"), r.get("pp_36")
        close = before is not None and abs(X(before) - X(after)) < 46
        if before is not None:
            out.append(line(X(before), cy, X(after), cy, GRAY, 1.5, "4 3"))
            out.append(dot(X(before), cy, 6, RED))
            if close:
                out.append(text(X(before) - 9, cy - 12, f"{before:.0f}", 11.5, RED, "end", "600"))
            else:
                out.append(text(X(before), cy - 14, f"{before:.0f}", 11.5, RED, "middle", "600"))
        out.append(dot(X(after), cy, 6.5, GREEN))
        if close:
            out.append(text(X(after) + 9, cy - 12, f"{after:.0f}", 12, GREEN, "start", "600"))
            out.append(text(X(after), cy + 26, f"morning {before:.0f} · 33: {after:.0f} · 36: {six:.0f}",
                            10.5, MUTED, "middle"))
        else:
            out.append(text(X(after), cy - 14, f"{after:.0f}", 12, GREEN, "middle", "600"))
            out.append(dot(X(six), cy, 4.5, GRAY))
            out.append(text(X(six), cy + 26, f"36: {six:.0f}", 10.5, MUTED, "middle"))

    ly = py0 + rh * len(rows) + 34
    out.append(dot(px0 - 160, ly, 6, RED))
    out.append(text(px0 - 148, ly + 4, "morning, ncmoe 28/30", 12, INK))
    out.append(dot(px0 + 40, ly, 6.5, GREEN))
    out.append(text(px0 + 52, ly + 4, "ncmoe 33", 12, INK))
    out.append(dot(px0 + 160, ly, 4.5, GRAY))
    out.append(text(px0 + 172, ly + 4, "ncmoe 36", 12, INK))
    out.append(text(px0 + 270, ly + 4, "green labels: pp at 33 (tg 21.0 → 18.2 over the windows)",
                    11.5, MUTED))

    out.append(text(28, H - 40, "Series J/K, 08–09.11: 60.7 pp at ncmoe 30 against 853.3 at 33 on the same "
                                "prompt and binary; the morning 894.9 was VRAM headroom luck. 160k had no morning point (timing gate).", 11.5, MUTED))
    out.append(text(28, H - 20, "Источник: stageK-chart-data.json (chart2_windows), stageJ-ncmoe33-windows.txt; "
                                "мониторы nvidia-smi каждые 2 с.", 11.5, MUTED))
    out.append("</svg>")
    return "\n".join(out)


NUM = re.compile(r"\d+(?:[.,]\d+)?")
# Порядок по «хорошести» (меньше - лучше). «НЕ СХОДИТСЯ» - отдельный, худший класс: заявленное
# среднее не равно среднему по своим же слагаемым, то есть число подменено, а не разойдётся строкой.
RANK = {"ТОЧНО": 0, "РАСЧЁТ": 1, "СДВИНУТ": 2, "НЕТ": 3, "НЕТ ФАЙЛА": 4, "ЯКОРЯ НЕТ": 5,
        "НЕ СХОДИТСЯ": 6}
MEAN_TOL = 0.006


def read_lines(rel):
    """Текст первичника по относительному пути; None, если файла нет ни под одним корнем."""
    for root in ROOTS:
        p = root / rel
        if p.is_file():
            try:
                return p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                return None
    return None


def holds(t, value):
    """В тексте стоит число того же значения: точка или запятая как разделитель, толерант 0.051
    (литералы диаграмм округлены: 20.08 рисуется как 20.1, 1328.92 - как 1328.9)."""
    return any(abs(float(x.replace(",", ".")) - float(value)) <= 0.051 for x in NUM.findall(t))


def anchors_of(src):
    """Якоря `путь:строка:пояснение` из поля source; всё остальное (пояснения, теги) отбрасывается."""
    out = []
    for part in (src or "").split(";"):
        f = part.strip().split(":")
        if len(f) >= 2 and f[1].isdigit():
            out.append((f[0], int(f[1])))
    return out


def anchor_check(rel, ln, value):
    """Где реально стоит число относительно заявленного якоря: ТОЧНО ("0"), СДВИНУТ (дельта
    строк со знаком) или НЕТ. Дельта считается именно от строки, названной в source."""
    lines = read_lines(rel)
    if lines is None:
        return "НЕТ ФАЙЛА", rel
    if 0 < ln <= len(lines) and holds(lines[ln - 1], value):
        return "ТОЧНО", "0"
    hits = [i + 1 for i, t in enumerate(lines) if holds(t, value)]
    if not hits:
        return "НЕТ", "%s:%d не содержит %s (во всём файле тоже нет)" % (rel, ln, value)
    return "СДВИНУТ", "%+d (:→%d)" % (min(hits, key=lambda h: abs(h - ln)) - ln,
                                      min(hits, key=lambda h: abs(h - ln)))


def computed_check(value, src, inputs, stated):
    """Происхождение среднего: значение обязано равняться среднему по своим слагаемым, и каждое
    слагаемое (плюс опубликованное среднее `stated`) обязано стоять в строках, названных в source.
    Дельта для сдвинутых - рецепт: число -> номер строки, где оно действительно лежит."""
    if not inputs:
        return "ЯКОРЯ НЕТ", "нет inputs_%s" % value
    if abs(sum(inputs) / len(inputs) - float(value)) > MEAN_TOL:
        return "НЕ СХОДИТСЯ", "%s != mean(%s)" % (
            value, ",".join(str(x) for x in inputs))
    texts = []
    for rel, ln in anchors_of(src):
        lines = read_lines(rel)
        if lines is None:
            return "НЕТ ФАЙЛА", rel
        texts.append((ln, lines))
    if not texts:
        return "ЯКОРЯ НЕТ", src
    notes = []
    for x in list(inputs) + ([stated] if stated is not None else []):
        if any(0 < ln <= len(lines) and holds(lines[ln - 1], x) for ln, lines in texts):
            continue
        where = sorted({i + 1 for _, lines in texts for i, t in enumerate(lines) if holds(t, x)})
        if not where:
            return "НЕТ", "%s не найдено ни в одной названной строке" % x
        notes.append("%s->:%s" % (x, ",".join(str(w) for w in where[:3])))
    if not notes:
        return "РАСЧЁТ", "0"
    return "СДВИНУТ", " ".join(notes[:4])


def drawn_numbers(data, problems=None):
    """Все числа, уходящие на диаграммы, вместе с заявленными якорями: (что, значение, source, строка, единица)."""
    problems = [] if problems is None else problems
    out = []
    for key, sel in (("chart1_strata", SEL_STRATA), ("chart1_96k", SEL_LLAMA)):
        for label, r in pick(data[key], sel, key, problems):
            for unit in ("pp", "tg"):
                if r.get(unit) is not None:
                    out.append(("%s %s" % (label, unit), r[unit], r.get("source", ""), r, unit))
    for r in data["chart2_windows"]:
        for tag in ("28_30", "33", "36"):
            if r.get("pp_" + tag) is not None:
                out.append(("chart2 %s pp ncmoe %s" % (r["window"], tag), r["pp_" + tag],
                            r.get("source_" + tag, ""), r, "pp"))
    return out


def provenance(data, problems=None):
    """Вердикт по каждому числу: (что, значение, вердикт, дельта или строка, заявленные якоря)."""
    verdicts = []
    for what, value, src, row, unit in drawn_numbers(data, problems):
        if row.get("origin") == "computed":
            stated = row.get("stated_mean") if unit == "pp" else None
            verdict, detail = computed_check(value, src, row.get("inputs_" + unit) or [], stated)
        else:
            verdict, detail = "ЯКОРЯ НЕТ", None
            for rel, ln in anchors_of(src):
                v, d = anchor_check(rel, ln, value)
                if RANK[v] < RANK[verdict]:
                    verdict, detail = v, d
                if verdict == "ТОЧНО":
                    break
        verdicts.append((what, value, verdict, detail, src))
    return verdicts


def selftest(src_path, out_dir=OUT) -> int:
    p = pathlib.Path(src_path)
    if not p.is_file():
        print("ПРОВАЛ МЕРЫ: нет источника %s - сверка чисел не состоялась" % p)
        return 2
    data = json.loads(p.read_text(encoding="utf-8"))
    problems, ok, total = [], 0, 0

    def check(name, cond, detail=""):
        nonlocal ok, total
        total += 1
        print("%s  %s%s" % ("PASS" if cond else "FAIL", name, (" | " + detail) if detail else ""))
        if cond:
            ok += 1

    bodies = {"progress-96k.svg": chart1(data, problems), "windows-vram.svg": chart2(data)}
    check("селекторы chart1 дают ровно по одной строке и ни одной ступени без точки",
          not problems, "; ".join(problems[:3]))
    verdicts = provenance(data)
    check("мера непустая: проверяемых чисел больше нуля", len(verdicts) > 0,
          "чисел: %d" % len(verdicts))
    bad = [v for v in verdicts if v[2] not in RANK or RANK[v[2]] > RANK["СДВИНУТ"]]
    drift = [v for v in verdicts if v[2] == "СДВИНУТ"]
    check("каждое число src стоит в названном якорее (сдвиг - не провал, но и не молчание)",
          not bad, "; ".join("%s %s: %s" % (v[0], v[1], v[3]) for v in bad[:4]))
    for v in drift:
        print("      сдвиг якоря: %-30s %-9s %s" % (v[0], v[1], v[3]))
    for v in bad:
        print("      провал: %-30s %-9s %-12s %s" % (v[0], v[1], v[2], v[3]))
    check("якорей со сдвигом нет (правится в src, а не подгоном числа)", not drift,
          "сдвинутых: %d из %d" % (len(drift), len(verdicts)))
    for name, body in bodies.items():
        try:
            gate(body)
            parsed = True
        except ValueError as exc:
            parsed = False
            print("      гейт XML: %s: %s" % (name, exc))
        check("XML-гейт проходит по %s" % name, parsed)
        disk = pathlib.Path(out_dir) / name
        check("дефолт воспроизводит опубликованный %s побайтово" % name,
              disk.is_file() and disk.read_text(encoding="utf-8") == body,
              "нет файла" if not disk.is_file() else "")
    tampered = copy.deepcopy(data)
    row = tampered["chart1_strata"][1]
    row["pp"] = float(row["pp"]) + 50.0
    lost = [v for v in provenance(tampered) if v[2] == "НЕТ"]
    check("саботаж: подменённое на +50 pp число перестаёт стоять в своём якорее",
          bool(lost), str(lost[:1]))
    tampered2 = copy.deepcopy(data)
    comp = [r for r in tampered2["chart1_strata"] if r.get("origin") == "computed"][0]
    comp["pp"] = float(comp["pp"]) + 0.5
    wrong = [v for v in provenance(tampered2) if v[2] == "НЕ СХОДИТСЯ"]
    check("саботаж: среднее, не равное своим слагаемым, ловится как подмена, а не как сдвиг",
          bool(wrong), str(wrong[:1]))
    tampered3 = copy.deepcopy(data)
    tampered3["chart2_windows"][0]["pp_33"] = float(tampered3["chart2_windows"][0]["pp_33"]) + 7.0
    lost3 = [v for v in provenance(tampered3) if v[2] == "НЕТ"]
    check("саботаж chart2: подменённое число окна не стоит в первичнике", bool(lost3),
          str(lost3[:1]))
    print("самопроверка: %d/%d зелёных, чисел проверено %d, сдвинутых %d"
          % (ok, total, len(verdicts), len(drift)))
    return 0 if ok == total else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC), help="выжимка chart-data.json вместо зашитого пути")
    ap.add_argument("--out", default=str(OUT), help="каталог вывода SVG")
    ap.add_argument("--check", action="store_true", help="сверить с тем, что лежит в --out, не писать")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--report", action="store_true",
                    help="распечатать провенанс каждого числа (число -> якорь -> вердикт)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest(a.src, a.out)
    data = json.loads(pathlib.Path(a.src).read_text(encoding="utf-8"))
    problems = []
    bodies = [("progress-96k.svg", chart1(data, problems)), ("windows-vram.svg", chart2(data))]
    if problems:
        print("ПРОВАЛ: " + "; ".join(problems))
        return 1
    if a.report:
        for v in provenance(data):
            print("%-30s %-9s %-13s %-26s %s" % (v[0], v[1], v[2], v[3] or "", v[4][:60]))
    out = pathlib.Path(a.out)
    for name, body in bodies:
        gate(body)
        if a.check:
            disk = out / name
            if not disk.is_file() or disk.read_text(encoding="utf-8") != body:
                print("РАЗОШЛОСЬ: %s" % name)
                return 1
            print("ок (без записи):", name)
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(body, encoding="utf-8")
        print(name, (out / name).stat().st_size, "bytes, gate ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
