#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ряд слотов экспертов Страты по живым логам патченого движка (heretic Q4_K_M).

Мерка делает три вещи:
  1) вытаскивает из логов фактические точки (окно, free VRAM, reserve, слоты, staging);
  2) проверяет формулу движка S = floor((free - reserve - staging) / per_slot) на этих
     точках - если хотя бы одна не сходится, прогноз на новые окна не имеет права;
  3) считает прогноз free по эмпирическому наклону и ряд слотов на 176k/192k при
     reserve 1024/768/512 МиБ.

--selftest портит одну точку (завышает free на 0.50 ГиБ) и обязан получить провал
контроля формулы: иначе проверка пустая.
"""

import math
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

LOGS = r"C:\Projects\Strata-3060Ti\harness\logs"
FILES = ["strata-heretic-q4kd-smoke.log",
         "heretic-q4km-64k.log", "heretic-q4km-80k.log", "heretic-q4km-96k.log",
         "heretic-q4km-128k.log", "heretic-q4km-160k.log"]
RE_CTX = re.compile(r"context (\d+) cells, prompt chunk \d+, ([\d.]+) GiB of VRAM free")
RE_SLOTS = re.compile(r"hybrid experts: (\d+) of (\d+) per layer in VRAM \(([\d.]+) GiB\)"
                      r".*?\(([\d.]+) GiB staging\)")
RE_RES = re.compile(r"--vram-reserve-mib (\d+)")
RE_GGW = re.compile(r"(\d+) tensors \(layout checked\), ([\d.]+) GiB on the GPU")
MIB = 1048576.0
GIB = 1073741824.0


def points(corrupt=None):
    """Последняя точка каждого файла; corrupt = (имя файла, delta GiB) для саботажа."""
    out = []
    for f in FILES:
        path = os.path.join(LOGS, f)
        if not os.path.exists(path):
            continue
        txt = open(path, encoding="utf-8", errors="replace").read()
        ctx, free = RE_CTX.findall(txt)[-1]
        slots, ne, gib, staging = RE_SLOTS.findall(txt)[-1]
        res = int(RE_RES.findall(txt)[-1])
        nt, ongpu = RE_GGW.findall(txt)[-1]
        free = float(free)
        if corrupt and corrupt[0] == f:
            free += corrupt[1]
        out.append({"file": f, "ctx": int(ctx), "free": free, "reserve_mib": res,
                    "slots": int(slots), "ne": int(ne), "slot_gib": float(gib),
                    "staging": float(staging), "ongpu_gib": float(ongpu), "tensors": int(nt)})
    return out


def per_slot(pts):
    """per_slot по печатям: ГиБ в слотах / число слотов (средневзвешенное по всем точкам)."""
    num = sum(p["slot_gib"] for p in pts if p["slots"])
    den = sum(p["slots"] for p in pts if p["slots"])
    return num / den


def formula_check(pts, ps, census_total_gib):
    bad = 0
    print("контроль формулы S = floor((free - reserve - staging) / per_slot):")
    for p in pts:
        room = p["free"] - p["reserve_mib"] / 1024.0 - p["staging"]
        pred = max(0, math.floor(room / ps))
        flag = "совпало" if pred == p["slots"] else "РАСХОЖДЕНИЕ"
        if pred != p["slots"]:
            bad += 1
        print("  %18s ctx %6d free %5.2f reserve %4d MiB staging %4.2f -> остаток %+6.3f ГиБ"
              " -> %2d против %2d в логе (%s)"
              % (p["file"], p["ctx"], p["free"], p["reserve_mib"], p["staging"], room,
                 pred, p["slots"], flag))
    print("  per_slot по печатям %.5f ГиБ = %.1f МиБ; по census %.5f ГиБ (18.164 ГиБ / 256)"
          % (ps, ps * 1024, census_total_gib))
    return bad


def slope(pts):
    """МНК-наклон free по окну (Б/токен) на точках 64k и выше + парные наклоны."""
    hi = [p for p in pts if p["ctx"] >= 65536]
    n = len(hi)
    mx = sum(p["ctx"] for p in hi) / n
    my = sum(p["free"] for p in hi) / n
    num = sum((p["ctx"] - mx) * (p["free"] - my) for p in hi)
    den = sum((p["ctx"] - mx) ** 2 for p in hi)
    bp = -num / den * GIB
    pairs = []
    for a, b in zip(hi, hi[1:]):
        pairs.append((b["free"] - a["free"]) / (b["ctx"] - a["ctx"]) * -GIB)
    return bp, min(pairs), max(pairs)


def free_at(pts, b, bp, bmin, bmax):
    """Прогноз free на окне b: от последней фактической точки, вилка по наклонам."""
    last = max(pts, key=lambda p: p["ctx"])
    d = b - last["ctx"]
    return last["free"] - d * bmax / GIB, last["free"] - d * bp / GIB, last["free"] - d * bmin / GIB


def slot_row(pts, ps, census_total_gib, windows, reserves):
    kv_theory = 5760.0
    print("\nряд слотов (staging %.2f ГиБ из тех же логов, per_slot %.5f ГиБ):"
          % (pts[-1]["staging"], ps))
    print("| окно | ГиБ KV по формуле (5760 Б/токен) | прогноз free, мин/МНК/макс (ГиБ) | "
          + " | ".join("слоты при reserve %d" % r for r in reserves) + " |")
    print("|---" * (4 + len(reserves)) + "|")
    for w in windows:
        lo, mid, hi = free_at(pts, w, *sorted_vals(pts))
        cells = []
        for r in reserves:
            vals = [max(0, math.floor((f - r / 1024.0 - pts[-1]["staging"]) / ps))
                    for f in (lo, mid, hi)]
            cells.append("%d..%d" % (min(vals), max(vals)))
        print("| %d | %.1f МиБ (%.3f ГиБ) | %.3f / %.3f / %.3f | " %
              (w, w * kv_theory / MIB, w * kv_theory / GIB, lo, mid, hi)
              + " | ".join(cells) + " |")


def sorted_vals(pts):
    bp, bmin, bmax = slope(pts)
    return bp, bmin, bmax


def last_free_theory(pts, w):
    """Прогноз free на окне w при теоретическом наклоне KV 5760 Б/токен."""
    last = max(pts, key=lambda p: p["ctx"])
    return last["free"] - (w - last["ctx"]) * 5760.0 / GIB


def main():
    selftest = "--selftest" in sys.argv
    pts = points()
    if len(pts) < 5:
        print("ПРОВАЛ: логов меньше пяти - мерка не на чём")
        return 2
    ps = per_slot(pts)
    census_total = 18.164 / 256
    bad = formula_check(pts, ps, census_total)
    bp, bmin, bmax = slope(pts)
    print("\nэмпирический наклон free: МНК %.1f Б/токен, парные %.1f..%.1f Б/токен "
          "- против %.1f Б/токен по заголовку и alloc_session" % (bp, bmin, bmax, 5760.0))
    print("погрешность печатей (+-0.005 ГиБ) на интервале 16384 токенов = %.0f Б/токен, "
          "на 32768 = %.0f Б/токен" % (0.01 * GIB / 16384, 0.01 * GIB / 32768))
    for w in (180224, 196608):
        lo, mid, hi = free_at(pts, w, bp, bmin, bmax)
        need = 1.0 + pts[-1]["staging"] + ps
        st = pts[-1]["staging"]
        print("\nокно %d: free %.3f..%.3f ГиБ (МНК %.3f); порог одного слота при reserve 1024 "
              "= %.3f ГиБ -> %s" % (w, lo, hi, mid, need,
                                    "слотов нет при любом наклоне в вилке"
                                    if hi < need else "вилка пересекает порог"))
        for label, f in (("мин", lo), ("МНК", mid), ("макс", hi)):
            room = f - 1.0 - st
            print("    free %6.3f (%s): остаток под слоты %+7.1f МиБ; дефицит до одного "
                  "слота %.1f МиБ" % (f, label, room * 1024, (ps - room) * 1024))
        theory = last_free_theory(pts, w)
        print("    по теории KV (5760 Б/токен, без ctx-зависимого сверху): free %.3f, "
              "остаток %+7.1f МиБ -> слотов %d"
              % (theory, (theory - 1.0 - st) * 1024,
                 max(0, math.floor((theory - 1.0 - st) / ps))))
    slot_row(pts, ps, census_total, [163840, 180224, 196608], [1024, 768, 512])
    if selftest:
        print("\n== саботаж: free последней точки +0.50 ГиБ ==")
        bad2 = formula_check(points(("heretic-q4km-160k.log", 0.5)), ps, census_total)
        print("саботаж: %s" % ("поймано" if bad2 else "НЕ поймано"))
        return 0 if (bad == 0 and bad2) else 1
    print("\nконтроль формулы: %s (расхождений %d)" % ("OK" if bad == 0 else "ЕСТЬ", bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
