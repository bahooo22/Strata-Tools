"""Сводка форковой сетки по окнам: JSONL от grid_run.py -> markdown-таблица.

    python -X utf8 fork_grid_table.py [--dir GLM_DIR] [--out FILE] [--selftest]

Читает `grid-<family>-<date>.jsonl`: строки `src` от live_strata.py (одна точка = JSON с
usage + строка `engine:` с таймингами движка) и строки с `rc`. Считает, что каждая точка
имеет и usage, и engine-строку; нехватку печатает отдельной строкой «не снялось», а не
молча пропускает. Цифры берутся из строк движка (tok/s), а не из wall-секунд клиента.

Саботаж-контроли (--selftest, каждый обязан дать rc=1, зелёный контроль — rc=0):
  1) разбор эталонной engine-строки даёт ровно ожидающиеся числа;
  2) точка без engine-строки не считается снятой;
  3) битая engine-строка (нет tok/s) даёт ошибку разбора, а не 0;
  4) пустой файл даёт rc=1;
  5) rc!=0 у точки попадает в «не снялось».
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

ENGINE_RE = re.compile(
    r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms \(([\d.]+) tok/s\), "
    r"(\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")


def parse_engine(line: str):
    m = ENGINE_RE.search(line)
    if not m:
        return None
    return {
        "prompt_tokens": int(m.group(1)),
        "reused": int(m.group(2)),
        "read_ms": int(m.group(4)),
        "pp": float(m.group(5)),
        "gen_tokens": int(m.group(6)),
        "decode_ms": int(m.group(7)),
        "tg": float(m.group(8)),
    }


def collect(paths):
    """-> (rows, problems). rows: dict по окнам; problems: список строк-объяснений."""
    rows, problems = [], []
    for path in paths:
        fam = path.stem.replace("grid-", "")
        points = {}
        for raw in path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            rec = json.loads(raw)
            win = rec.get("window")
            if win is None:
                continue
            p = points.setdefault(win, {"family": fam, "window": win, "cfg": rec.get("cfg"),
                                        "src": [], "rc": None, "usage": None})
            if "rc" in rec:
                p["rc"] = rec["rc"]
                continue
            src = rec.get("src", "")
            if src.startswith("{"):
                try:
                    p["usage"] = json.loads(src)
                except json.JSONDecodeError:
                    problems.append(f"{fam} {win}: не распарсен JSON usage")
            elif src.startswith("engine:") or "generated in" in src:
                e = parse_engine(src)
                if e is None:
                    problems.append(f"{fam} {win}: engine-строка есть, числа не распарсились: {src[:80]}")
                else:
                    p["engine"] = e
            p["src"].append(src)
        for win, p in sorted(points.items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0)):
            if p.get("rc"):
                problems.append(f"{fam} {win}: rc={p['rc']} — точка не снялась")
                continue
            if p.get("engine") is None:
                problems.append(f"{fam} {win}: нет engine-строки (pp/tg не замерены)")
                continue
            u = p.get("usage") or {}
            rows.append({
                "family": fam, "window": win, "cfg": p["cfg"],
                "chars": u.get("chars"), "prompt_tokens": p["engine"]["prompt_tokens"],
                "gen_tokens": p["engine"]["gen_tokens"], "pp": p["engine"]["pp"],
                "tg": p["engine"]["tg"], "ttft_s": round(p["engine"]["read_ms"] / 1000, 2),
                "decode_s": round(p["engine"]["decode_ms"] / 1000, 2),
                "wall_s": u.get("seconds"), "finish": u.get("finish"),
            })
    return rows, problems


HEAD = ("| модель | окно | повторы | chars | prompt ток | pp | tg | TTFT с | decode с | wall с | finish |"
        "|---|---|---|---|---|---|---|---|---|---|---|")


def render(rows, problems):
    per = {}
    for r in rows:
        per.setdefault((r["family"], r["window"]), []).append(r)
    lines = [HEAD]
    for (fam, win), group in sorted(per.items(), key=lambda kv: (kv[0][0], int(re.sub(r"\D", "", kv[0][1]) or 0))):
        def med(key):
            vals = sorted(g[key] for g in group)
            n = len(vals)
            return vals[n // 2] if n % 2 else round((vals[n // 2 - 1] + vals[n // 2]) / 2, 2)
        rng = (f"{min(g['pp'] for g in group):.1f}..{max(g['pp'] for g in group):.1f}"
               if len(group) > 1 else f"{group[0]['pp']:.1f}")
        lines.append(f"| {fam} | {win} | {len(group)}/{len(group)} | {group[0]['chars']} "
                     f"| {group[0]['prompt_tokens']} | **{med('pp')}** ({rng}) | {med('tg')} "
                     f"| {med('ttft_s')} | {med('decode_s')} | {med('wall_s')} | {group[0]['finish']} |")
    return "\n".join(lines) + ("\n\n## Не снялось\n\n" + "\n".join(f"- {p}" for p in problems)
                                if problems else "\n\n## Не снялось\n\n- пусто")


REF_LINE = ("strata serve: session 0: prompt 64660 tokens = 0 reused + 64660 read in 46709 ms "
            "(1384.3 tok/s), 256 generated in 15532 ms (16.5 tok/s), drafts accepted 0 of 0 (length)")


def selftest(tmp: pathlib.Path) -> int:
    fails = []
    e = parse_engine(REF_LINE)
    if not e or (e["pp"], e["tg"], e["prompt_tokens"], e["read_ms"]) != (1384.3, 16.5, 64660, 46709):
        fails.append(f"контроль 1: эталонная строка разобралась не так: {e}")

    p1 = tmp / "grid-missingengine-2099-01-01.jsonl"
    p1.write_text(json.dumps({"window": "64k", "cfg": "x", "src": '{"chars": 1, "seconds": 2}'}) + "\n"
                             + json.dumps({"window": "64k", "cfg": "x", "rc": 0}) + "\n", encoding="utf-8")
    rows, probs = collect([p1])
    if rows or not any("нет engine-строки" in p for p in probs):
        fails.append(f"контроль 2: точка без engine-строки признана снятой: rows={len(rows)} probs={probs}")

    p2 = tmp / "grid-broken-2099-01-01.jsonl"
    p2.write_text(json.dumps({"window": "64k", "cfg": "x",
                              "src": "engine: prompt 10 tokens = 0 reused read in bad ms"}) + "\n",
                  encoding="utf-8")
    _, probs = collect([p2])
    if not any("не распарсились" in p for p in probs):
        fails.append(f"контроль 3: битая engine-строка не найдена: {probs}")

    p3 = tmp / "grid-empty-2099-01-01.jsonl"
    p3.write_text("", encoding="utf-8")
    rows, probs = collect([p3])
    if rows or probs:
        fails.append("контроль 4: пустой файл дал данные")

    p4 = tmp / "grid-failed-2099-01-01.jsonl"
    p4.write_text(json.dumps({"window": "64k", "cfg": "x", "src": REF_LINE}) + "\n"
                  + json.dumps({"window": "64k", "cfg": "x", "rc": 1}) + "\n", encoding="utf-8")
    rows, probs = collect([p4])
    if rows or not any("rc=1" in p for p in probs):
        fails.append(f"контроль 5: rc=1 не попал в «не снялось»: rows={len(rows)} probs={probs}")

    p5 = tmp / "grid-ok-2099-01-01.jsonl"
    p5.write_text(json.dumps({"window": "64k", "cfg": "x",
                              "src": json.dumps({"chars": 190000, "seconds": 168.5, "finish": "length"})}) + "\n"
                  + json.dumps({"window": "64k", "cfg": "x", "src": "engine: " + REF_LINE}) + "\n"
                  + json.dumps({"window": "64k", "cfg": "x", "rc": 0}) + "\n", encoding="utf-8")
    rows, probs = collect([p5])
    if len(rows) != 1 or rows[0]["pp"] != 1384.3 or probs:
        fails.append(f"зелёный контроль: одиночная точка не собралась: rows={rows} probs={probs}")
    if "1384.3" not in render(rows, probs):
        fails.append("зелёный контроль: в markdown нет ожидающегося pp")

    for f in fails:
        print("[FAIL]", f)
    print("саботаж-контролей:", 5, "| проваленных:", len(fails))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
    ap.add_argument("--glob", default="grid-*.jsonl")
    ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        tmp = pathlib.Path(r"E:\tmp")
        rc = selftest(tmp)
        for f in tmp.glob("grid-*2099-01-01.jsonl"):
            f.unlink()
        return rc
    paths = sorted(pathlib.Path(a.dir).glob(a.glob))
    if not paths:
        print(f"[FAIL] нет файлов {a.glob} в {a.dir}")
        return 2
    rows, problems = collect(paths)
    if not rows and not problems:
        print("[FAIL] не разобрано ни одной записи")
        return 1
    text = (f"# Форковая сетка по окнам: {a.dir} (файлов: {len(paths)})\n\n"
            f"Снято {dt.datetime.now():%d.%m.%Y}. pp/tg — из строк движка, TTFT — время чтения промпта.\n\n"
            + render(rows, problems) + f"\n\nРазобрано точек: {len(rows)}, проблем: {len(problems)}.\n")
    if a.out:
        pathlib.Path(a.out).write_text(text, encoding="utf-8")
        print(f"записано: {a.out}")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
