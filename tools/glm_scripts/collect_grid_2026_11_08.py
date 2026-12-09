"""Сводка первичников за 08.11: один прогон по всем JSONL каталога сессии.

    python collect_grid_2026_11_08.py [--dir <путь к YYYY-MM-DD_session>] [--json <файл>]

Форматы записей разные: стоковый раннер пишет pp/tg сам, llama_grid пишет pp/tg и флаги, а
grid_run.py через live_strata фиксирует usage в одной записи и сырую serve-строку движка (в ней
pp/tg) в соседней — их сливаем по cfg в порядке следования. Коды выхода хвоста прогона (rc)
помечаем в колонке флагов, замер при этом сохраняется. Ничего не domыкается: нет поля — прочерк.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re

# serve-строка Страты: prompt <N> tokens = ... in <ms> (<pp> tok/s), <M> generated in <ms> (<tg> tok/s)
SRV = re.compile(r"prompt (\d+) tokens =.*?in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")


def num(v, nd: int = 1) -> str:
    if v is None or v == "—":
        return "—"
    try:
        return f"{float(v):,.{nd}f}".replace(",", " ")
    except (TypeError, ValueError):
        return str(v)


def flags_of(d: dict) -> str:
    cmd = d.get("cmd")
    if isinstance(cmd, list):
        pairs = []
        want = {"-c", "--n-cpu-moe", "-ub", "-b", "-ngl", "-ctk", "-ctv", "-fa", "--load-mode", "-t", "-tb"}
        for i, tok in enumerate(cmd):
            if tok in want and i + 1 < len(cmd):
                pairs.append(f"{tok}={cmd[i + 1]}")
        return " ".join(pairs)
    bits = []
    for k in ("ncmoe", "ub", "b", "window", "family"):
        if d.get(k) not in (None, ""):
            bits.append(f"{k}={d[k]}")
    if d.get("model_path"):
        bits.append(f"model={pathlib.Path(str(d['model_path'])).name}")
    return " ".join(bits)


def rows_for(path: pathlib.Path):
    """Один проход по JSONL в порядке записи.

    grid_run.py пишет группу из трёх записей на точку: `src` = JSON usage (секунды, длина
    промпта), затем `src` = сырая serve-строка движка (в ней pp/tg) и `rc` хвоста прогона.
    Слияние по cfg в порядке следования: serve-строка дописывает pp/tg в ближайшую незаполненную
    usage-запись того же профиля. rc=1 — ненулевой код выхода хвоста, а не потерянный замер,
    поэтому отдельно помечаем его в колонке флагов.
    """
    open_rows: dict[str, list[dict]] = {}
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        cfg = d.get("cfg") or d.get("tag") or "—"
        src = d.get("src")
        if isinstance(src, str) and src.startswith("{"):
            try:
                inner = json.loads(src)
            except json.JSONDecodeError:
                inner = {}
            u = inner.get("usage") or {}
            row = {"engine": "strata", "tag": cfg, "ptok": u.get("prompt_tokens"),
                   "ctok": u.get("completion_tokens"), "pp": None, "tg": None,
                   "ttft": None, "wall": inner.get("seconds"),
                   "flags": f"pass={d.get('pass')} win={d.get('window')}", "src": path.name}
            rows.append(row)
            open_rows.setdefault(cfg, []).append(row)
            continue
        if isinstance(src, str):
            m = SRV.search(src)
            if m:
                ptok, pp, tg = int(m.group(1)), float(m.group(3)), float(m.group(6))
                cand = [r for r in open_rows.get(cfg, []) if r["pp"] is None and r["ptok"] == ptok]
                if cand:
                    # serve-строка всегда идёт сразу за своей usage-записью: берём последнюю незакрытую
                    row = cand[-1]
                    row["pp"], row["tg"] = pp, tg
                    row["ctok"] = row["ctok"] or int(m.group(4))
                else:
                    rows.append({"engine": "strata", "tag": cfg, "ptok": ptok, "ctok": int(m.group(4)),
                                 "pp": pp, "tg": tg, "ttft": None, "wall": int(m.group(5)) / 1000.0,
                                 "flags": f"pass={d.get('pass')} win={d.get('window')} serve",
                                 "src": path.name})
                continue
        if "rc" in d and src is None:
            tail = [r for r in open_rows.get(cfg, []) if "rc=" not in r["flags"]]
            if tail:
                tail[-1]["flags"] += f" rc={d['rc']}"
            else:
                rows.append({"engine": "strata", "tag": cfg, "ptok": None, "ctok": None, "pp": None,
                             "tg": None, "ttft": None, "wall": None,
                             "flags": f"pass={d.get('pass')} win={d.get('window')} rc={d['rc']} (без замера)",
                             "src": path.name})
            continue
        pp = d.get("pp", d.get("pp_tok_s"))
        tg = d.get("tg", d.get("tg_tok_s"))
        eng = d.get("engine") or ("llama" if "prompt_n" in d else "?")
        tag = str(d.get("tag", "—"))
        if tag in ("grid", "smoke") and d.get("ctx"):
            tag = f"{tag}-{d['ctx']}"
        flags = flags_of(d)
        if d.get("error"):
            flags = (flags + f" error={d['error']}").strip()
        rows.append({"engine": eng, "tag": tag,
                     "ptok": d.get("prompt_tokens", d.get("prompt_n")),
                     "ctok": d.get("completion_tokens", d.get("n_predict")),
                     "pp": pp, "tg": tg, "ttft": d.get("ttft_s"),
                     "wall": d.get("wall_s", d.get("seconds")), "flags": flags, "src": path.name})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
                                         / f"{dt.date.today():%Y-%m-%d}_session"))
    ap.add_argument("--json", default="", help=" additionally dump the table as JSON")
    a = ap.parse_args()
    root = pathlib.Path(a.dir)
    files = sorted(p for p in root.glob("*.jsonl") if p.stat().st_size > 0)
    if not files:
        print(f"пусто: в {root} нет непустых JSONL")
        return 1
    rows = [r for f in files for r in rows_for(f)]
    head = (f"{'движок':7} {'тег':34} {'промпт':>8} {'ответ':>6} {'pp':>9} {'tg':>7} "
            f"{'TTFT':>7} {'стена':>7}  {'файл':26} флаги")
    lines = [head, "-" * len(head)]
    for r in rows:
        lines.append(f"{str(r['engine']):7} {str(r['tag'])[:34]:34} {num(r['ptok'],0):>8} "
                     f"{num(r['ctok'],0):>6} {num(r['pp'],1):>9} {num(r['tg'],2):>7} "
                     f"{num(r['ttft'],1):>7} {num(r['wall'],1):>7}  {str(r['src'])[:26]:26} {r['flags']}")
    text = "\n".join(lines)
    out = pathlib.Path(r"E:\tmp\collect-grid-2026-11-08.txt")
    out.write_text(text + "\n", encoding="utf-8")
    print(f"строк в таблице: {len(rows)} (записей во всех JSONL: "
          f"{sum(1 for f in files for l in f.read_text(encoding='utf-8', errors='replace').splitlines() if l.strip().startswith('{'))})")
    print(f"копия: {out}")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"json: {a.json}")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
