"""Диаграмма прогресса ядра Страты: обе базовые точки в одной сетке, лог-шкала pp по окнам.

Ряды (одна модель KAT IQ4_XS, один и тот же master.txt, KV q4_0, ответ 256 токенов, где не сказано
иное):

  stoka      Страта сток 146df3c4            grid-2026-11-08.md:200 (32k = 123.1; выше fp32 KV не пускает)
  b0111      Страта форк 01.11 без super     README.md:67 (64k = 170.5)
  super0511  Страта форк super-chunk N=4     README.md:69,73,76 (913.8 / 1024.0 / 813.4)
  now        Страта форк super N=4 + FA      grid-2026-11-07.md:10-14 (1504.0 / 1253.6 / 1308.9 / 1091.9 / 959.9)
  llama      llama форк (контроль)           grid-2026-11-07.md:49-52 (1050.5 / 1025.1 / 987.3 / 890.8)

Выход: kernel-progress.svg в docs/assets и engine/docs/assets (две живые копии витрины), затем
ET.parse как гейт целостности XML.

Запуск: python -X utf8 make_kernel_progress_svg.py [--out ДИРЕКТОРИЯ]
"""
from __future__ import annotations

import argparse
import math
import pathlib
import re
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
BG = "#f7f8fa"
INK = "#1c2733"
MUTED = "#6b7684"
GRID = "#dfe3e8"
BLUE = "#2f6fd0"
GREEN = "#2e8b57"
RED = "#c0392b"
GRAY = "#95a5a6"
AMBER = "#d98a1f"
FONT = "Segoe UI, Roboto, Helvetica, Arial, sans-serif"

WINDOWS = ["32k", "64k", "80k", "96k", "128k", "160k"]

SERIES = [
    {
        "key": "now",
        "title": "Страта форк: super-chunk N=4 + FA (07-08.11)",
        "sub": "рабочее ядро",
        "color": BLUE,
        "pp": {"64k": 1504.0, "80k": 1253.6, "96k": 1308.9, "128k": 1091.9, "160k": 959.9},
        "tg": {"64k": 18.1, "80k": 16.6, "96k": 15.3, "128k": 14.6, "160k": 13.6},
    },
    {
        "key": "llama",
        "title": "llama форк: тот же промпт, контроль",
        "sub": "ncmoe 28-30, -ub 2048-8192",
        "color": GREEN,
        "pp": {"64k": 1050.5, "80k": 1025.1, "96k": 987.3, "128k": 890.8},
        "tg": {"64k": 24.2, "80k": 24.3, "96k": 23.3, "128k": 20.2},
    },
    {
        "key": "super0511",
        "title": "Страта форк 05.11: super-chunk N=4, до FA",
        "sub": "MTP 0",
        "color": AMBER,
        "pp": {"64k": 913.8, "96k": 1024.0, "128k": 813.4},
        "tg": {"64k": 19.4, "96k": 17.2, "128k": 15.7},
    },
    {
        "key": "b0111",
        "title": "Страта форк 01.11: KV q4_0, без super-chunk",
        "sub": "первая базовая - наш собственный старт",
        "color": GRAY,
        "pp": {"64k": 170.5},
        "tg": {"64k": 33.4},
    },
    {
        "key": "stoka",
        "title": "Страта сток 146df3c4: fp32 KV, без FA и super",
        "sub": "вторая базовая - апстрим; окно 32k = потолок",
        "color": RED,
        "pp": {"32k": 123.1},
        "tg": {"32k": 11.34},
    },
]

LO, HI = 100.0, 1700.0
TICKS = (100, 200, 400, 800, 1600)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def gate(xml_text: str) -> None:
    """Гейт целостности перед парсером: DTD и сущностей в нашей разметке быть не может.

    Стандартный парсер ElementTree раскрывает внешние сущности, поэтому вход сначала проверяется
    на `<!DOCTYPE` / `<!ENTITY` и на `&`, который не является одним из трёх экранированных.
    """
    upper = xml_text.upper()
    for banned in ("<!DOCTYPE", "<!ENTITY", "<!ELEMENT"):
        if banned in upper:
            raise ValueError(f"в SVG запрещена разметка {banned}")
    for bad in re.findall(r"&(?![a-zA-Z][a-zA-Z0-9]{1,9};|#\d{1,6};|#[xX][0-9a-fA-F]{1,6};)[^;]{0,12}",
                          xml_text):
        raise ValueError(f"в SVG неэкранированная сущность: {bad!r}")
    ET.fromstring(xml_text)



def text(x, y, s, size=13, fill=INK, anchor="start", weight="400", style=None):
    extra = f' font-style="{style}"' if style else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}"{extra}>{esc(s)}</text>')


def rect(x, y, w, h, fill, rx=0, opacity=1.0):
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" '
            f'rx="{rx}" fill="{fill}" opacity="{opacity}"/>')


def line(x1, y1, x2, y2, stroke=GRID, width=1, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
            f'stroke-width="{width}"{d}/>')


def dot(x, y, r, fill, stroke="#ffffff", sw=2):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def chart() -> str:
    W, H = 1040, 620
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           rect(0, 0, W, H, BG)]
    out.append(text(28, 42, "Ядро Страты: prefill по окнам, от двух базовых точек к рабочей сетке",
                    22, INK, weight="600"))
    out.append(text(28, 68, "KAT IQ4_XS, промпт master.txt, KV q4_0, ответ 256 токенов. "
                            "Шкала pp логарифмическая: разрыв стока и форка в 12 раз виден рядом с шагом super-chunk.",
                    13, MUTED))

    px0, px1 = 150, 900
    py0, py1 = 100, 430

    def X(w):
        return px0 + WINDOWS.index(w) / (len(WINDOWS) - 1) * (px1 - px0)

    def Y(v):
        f = (math.log10(v) - math.log10(LO)) / (math.log10(HI) - math.log10(LO))
        return py1 - f * (py1 - py0)

    for tick in TICKS:
        gy = Y(tick)
        out.append(line(px0 - 20, gy, px1 + 20, gy))
        out.append(text(px0 - 30, gy + 4, f"{tick:,}".replace(",", " "), 11, MUTED, "end"))
    out.append(text(28, py0 - 8, "pp, tok/s (log)", 11, MUTED))
    for w in WINDOWS:
        out.append(text(X(w), py1 + 26, w, 13, INK, "middle", "600"))
    out.append(line(px0 - 20, py1, px1 + 20, py1, INK, 1))
    out.append(text(150, py1 + 48,
                    "выше 32k у стока окна нет: fp32 KV ~45 КБ/токен съедает 8 ГБ до границы",
                    11.5, RED, "start", "400", style="italic"))

    for s in SERIES:
        pts = [(w, v) for w, v in s["pp"].items()]
        for (w, v), (w2, v2) in zip(pts, pts[1:]):
            if WINDOWS.index(w2) - WINDOWS.index(w) == 1:
                out.append(line(X(w), Y(v), X(w2), Y(v2), s["color"], 2.5))
        for i, (w, v) in enumerate(pts):
            r = 7 if s["key"] == "now" else 5.5
            out.append(dot(X(w), Y(v), r, s["color"]))
            label = f"{v:.1f}"
            if w in s["tg"]:
                label += f"  ·  tg {s['tg'][w]:.1f}"
            anchor = "middle"
            dy = -16
            if s["key"] == "stoka":
                dy = 22
                anchor = "start"
                label = f"сток 32k: {v:.1f}  ·  tg {s['tg'][w]:.2f}"
            if s["key"] == "b0111":
                dy = 24
                label = f"01.11: {label}"
            out.append(text(X(w) + (6 if anchor == "start" else 0), Y(v) + dy, label,
                            11.5, s["color"], anchor, "600"))

    ly = py1 + 74
    out.append(rect(px0 - 20, ly - 20, px1 - px0 + 40, 60, "#ffffff", rx=10))
    for i, s in enumerate(SERIES):
        cx = px0 - 6 + (i % 3) * 290
        cy = ly + (0 if i < 3 else 26)
        out.append(dot(cx, cy, 5.5, s["color"]))
        out.append(text(cx + 12, cy + 4, s["title"], 11.5, INK))

    out.append(text(28, H - 62,
                    "Итог по числам: prefill 123.1 (сток, 32k) → 170.5 (01.11, 64k) → 1504.0 (форк, 64k); "
                    "потолок окна 32k → 160k.", 12, INK, weight="600"))
    out.append(text(28, H - 40,
                    "Источник: docs/measurements/grid-2026-11-07.md:10-14,49-53, grid-2026-11-08.md:200,209-212, "
                    "README.md:67,69,73,76 (сверка по JSONL-первичникам).", 11.5, MUTED))
    out.append(text(28, H - 20,
                    "Оговорка по маршруту: на UD-IQ3_S prompt-путь Страты идёт через native grouped kernels - "
                    "50.7 tok/s на 64k против 1106.5 у llama на том же UD: окно доступно, скорость нет.",
                    11.5, AMBER))
    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="писать только в этот каталог")
    args = ap.parse_args()
    targets = [pathlib.Path(args.out)] if args.out else [ROOT / "docs" / "assets", ROOT / "engine" / "docs" / "assets"]
    svg = chart()
    gate(svg)
    for d in targets:
        d.mkdir(parents=True, exist_ok=True)
        path = d / "kernel-progress.svg"
        path.write_text(svg, encoding="utf-8")
        print(path, path.stat().st_size, "байт, xml ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
