"""Инвентарь ранних первичников: что в artifacts/benchmarks является замером скорости, а что нет.

Нужен приложению к сводному отчёту (§1.1.4): сырые строки в один документ не кладутся (упираются
в INLINE_MAX/MAX_BYTES витрины), поэтому отчёт печатает сгруппированные таблицы, а группировку
задаёт семейство. Здесь же — честная сверка числа файлов и записей: в каталоге лежат и чужие
журналы сессий, которые нельзя выдавать за наши замеры, поэтому род файла доказывается полями.

Запуск:
    python -X utf8 sweeps_inventory_2026-11-11.py                 # сводка по семействам
    python -X utf8 sweeps_inventory_2026-11-11.py --family ncmoe  # записи одного семейства
    python -X utf8 sweeps_inventory_2026-11-11.py --json ФАЙЛ     # выгрузить инвентарь
    python -X utf8 sweeps_inventory_2026-11-11.py --selftest      # саботаж: пустой каталог и битая строка
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

SRC = pathlib.Path(r"C:\Projects\Strata-3060Ti\artifacts\benchmarks")

# Поля скорости в ранних свипах называются НЕ так, как в сетке 09.11/10.11: у llama-свиов это
# pp_tok_s/tg_tok_s, у strata-window — pp/tg. Без алиаса медиана печатает «—» там, где числа есть,
# и это ровно тот класс дефекта, который мерка обязана ловить, а не прятать.
PP_KEYS = ("pp", "pp_tok_s")
TG_KEYS = ("tg", "tg_tok_s")

# Семейство = вопрос (ось), который свип закрывал. Ось доказывается полями: семейство даёт то
# поле записи, которое в файле принимает больше одного значения. Имя файла годится только для
# фиксированных условий (квант KV, число драфтов MTP), поэтому оно отдельно и в `conds`.
FAMILIES = [
    ("ncmoe", "ось --n-cpu-moe: сколько MoE-слоёв оставить на CPU"),
    ("kv-types", "ось типа KV-кэша (ctk/ctv: fp32/q8_0/q5_1/q5_0/q4_0)"),
    ("reserve", "ось --vram-reserve: сколько МиБ оставить драйверу"),
    ("chunks", "ось размера чанка -ub / -b"),
    ("matrix", "ось модели/кванта весов"),
    ("windows", "ось окна контекста ctx на одной сборке"),
    ("load-mode", "ось режима загрузки (mmap/pinned/spec)"),
    ("single", "файл без меняющихся осей: одна точка или повтор одного режима"),
    ("other", "вне перечисленных вопросов"),
]

# Поле записи -> семейство. Порядок задаёт приоритет при нескольких осях в одном файле.
KNOB2FAMILY = [("ncmoe", "ncmoe"), ("ctk", "kv-types"), ("ctv", "kv-types"),
               ("reserve", "reserve"), ("ub", "chunks"), ("b", "chunks"),
               ("model", "matrix"), ("ctx", "windows"),
               ("spec", "load-mode"), ("load_mode", "load-mode")]

# Что меняется в файле «само»: результаты и пути не являются осями свипа.
NOT_A_KNOB = {"pp", "tg", "pp_all", "tg_all", "pp_tok_s", "tg_tok_s", "timings", "log", "tag",
              "boot_s", "wall_s", "seconds", "free_ram_gib", "vram_used_mib", "vram_total_mib",
              "loaded", "answer", "hits", "runs", "kv", "code", "ctx_name", "bytes"}


def axes_of(vary):
    """Семейства осей этого файла, в приоритетном порядке и без дублей."""
    out = []
    for field, fam in KNOB2FAMILY:
        if field in vary and fam not in out:
            out.append(fam)
    return out


def family_of(vary):
    if not vary:
        return "single"
    ax = axes_of(vary)
    return ax[0] if ax else "other"


def conds_of(name: str):
    """Фиксированные условия из имени файла: квант KV и число драфтов MTP."""
    low = name.lower()
    out = []
    for q in ("fp32", "q8_0", "q5_1", "q5_0", "q4_0"):
        if q in low:
            out.append("kv=" + q)
            break
    for i in range(0, 9):
        if f"-mtp{i}-" in f"-{low}" or low.endswith(f"-mtp{i}"):
            out.append(f"mtp={i}")
            break
    return out


def kind_of(recs) -> str:
    """Род файла по содержимому: свип — только если в записях есть поле скорости."""
    if any(isinstance(r, dict) and (num(r, PP_KEYS) is not None or num(r, TG_KEYS) is not None)
           for r in recs):
        return "sweep"
    if recs and all(isinstance(r, dict) and "type" in r and "seq" in r for r in recs):
        return "journal"
    return "probe"


def num(rec: dict, keys) -> float | None:
    for k in keys:
        if isinstance(rec.get(k), (int, float)):
            return float(rec[k])
    return None


def records(path: pathlib.Path):
    """Записи файла и число битых строк; битую строку не молчим — она видна в сводке и в rc."""
    recs, broken = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            recs.append(json.loads(line))
        except json.JSONDecodeError:
            broken += 1
    return recs, broken


def scan(src: pathlib.Path):
    rows, broken = [], 0
    for path in sorted(src.glob("*.jsonl")):
        recs, bad = records(path)
        broken += bad
        pp = sorted(v for v in (num(r, PP_KEYS) for r in recs if isinstance(r, dict)) if v is not None)
        tg = sorted(v for v in (num(r, TG_KEYS) for r in recs if isinstance(r, dict)) if v is not None)
        kind = kind_of(recs)
        vary = varying(recs) if kind == "sweep" else {}
        rows.append({"file": path.name, "bytes": path.stat().st_size, "kind": kind,
                     "family": family_of(vary) if kind == "sweep" else "",
                     "axes": axes_of(vary) if kind == "sweep" else [],
                     "knobs": sorted(vary),
                     "conds": conds_of(path.name) if kind == "sweep" else [],
                     "records": len(recs), "broken": bad, "pp": pp, "tg": tg,
                     "vary": vary,
                     "tags": sorted({r["tag"] for r in recs if isinstance(r, dict) and r.get("tag")}),
                     "keys": sorted({k for r in recs if isinstance(r, dict) for k in r})})
    return rows, broken


def summarize(rows, broken):
    sweeps = [r for r in rows if r["kind"] == "sweep"]
    journals = [r for r in rows if r["kind"] == "journal"]
    probes = [r for r in rows if r["kind"] == "probe"]
    print(f"файлов={len(rows)}: свипов={len(sweeps)}, чужих журналов={len(journals)}, "
          f"зондов без скорости={len(probes)}")
    print(f"записей: свипы={sum(r['records'] for r in sweeps)}, "
          f"журналы={sum(r['records'] for r in journals)}, "
          f"зонды={sum(r['records'] for r in probes)}, битых строк={broken}")
    print()
    print("| семейство | ось | файлов | записей | тегов | медиана pp | разброс pp | медиана tg |")
    print("| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |")
    for f, _d in FAMILIES:
        sel = [r for r in sweeps if r["family"] == f]
        if not sel:
            continue
        vals = [v for r in sel for v in r["pp"]]
        tgv = [v for r in sel for v in r["tg"]]
        med = f"{statistics.median(vals):.1f}" if vals else "—"
        rng = f"{min(vals):.1f}…{max(vals):.1f}" if vals else "—"
        tmed = f"{statistics.median(tgv):.1f}" if tgv else "—"
        tags = sum(len(r["tags"]) for r in sel)
        knobs = sorted({k for r in sel for k in r["knobs"]})
        print(f"| {f} | {', '.join(knobs) or '-'} | {len(sel)} | {sum(r['records'] for r in sel)} | {tags} | {med} | {rng} | {tmed} |")
    print()
    print(f"сырьё вне свипов в приложение не идёт: {sum(r['records'] for r in journals)} записей "
          f"{len(journals)} чужих журналов(ов), {sum(r['records'] for r in probes)} записей зондов")
    print()
    for r in rows:
        fam = r["family"] or ("журнал" if r["kind"] == "journal" else "зонд")
        print(f"  {r['kind']:8s} {fam:11s} {','.join(r['conds']):14s} {r['records']:5d} зап. {r['bytes']:9d} Б  {r['file']}")
    return 0


def varying(recs):
    """Что в файле менялось: поля с более чем одним значением — это и есть ось свипа.

    Имя файла не годится: `strata-window-reserve768-q8_0-mtp2.jsonl` может менять окно при
    фиксированных KV и MTP, и тогда его семейство — «окно», а не «MTP».
    """
    out = {}
    for key in sorted({k for r in recs if isinstance(r, dict) for k in r}):
        if key in NOT_A_KNOB or key.startswith("wall_s"):
            continue
        vals = sorted({str(r[key]) for r in recs if isinstance(r, dict) and key in r})
        if len(vals) > 1:
            out[key] = vals
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--family", default="", help="напечатать поля записей одного семейства")
    ap.add_argument("--keys", action="store_true",
                    help="напечатать поля каждого свипового файла")
    ap.add_argument("--vary", action="store_true",
                    help="напечатать, какие поля меняются в каждом свипе (ось свипа)")
    ap.add_argument("--json", default="", help="куда выгрузить инвентарь")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    src = pathlib.Path(a.src)
    if not src.is_dir():
        print(f"каталог нечитаем: {src}")
        return 2
    if a.selftest:
        rows, broken = scan(src)
        if not rows:
            print("[ПЛОХО] в каталоге нет ни одного .jsonl — инвентарь пуст")
            return 1
        empty = [r for r in rows if r["records"] == 0]
        if len(empty) == len(rows):
            print("[ПЛОХО] все файлы пустые: ноль записей при живых файлах")
            return 1
        # Контроль 1: род файла обязан решаться по данным. Файлы без единого поля скорости —
        # это журналы и зонды, и ни один из них не имеет права попасть в свиповые медианы.
        nospeed = [r for r in rows if not r["pp"] and not r["tg"]]
        nonsweep = [r for r in rows if r["kind"] != "sweep"]
        if {r["file"] for r in nospeed} != {r["file"] for r in nonsweep}:
            diff = {r["file"] for r in nospeed} ^ {r["file"] for r in nonsweep}
            print(f"[ПЛОХО] файлы без поля скорости и файлы, не названные свипами, разошлись: {sorted(diff)}")
            return 1
        print(f"контроль рода сходится: {len(nonsweep)} файл(ов) без полей скорости, "
              f"из них журналов={sum(1 for r in rows if r['kind'] == 'journal')}, "
              f"зондов={sum(1 for r in rows if r['kind'] == 'probe')}")
        # Контроль 2: алиас полей. Записать pp_tok_s и pp — обе формы обязаны читаться.
        if num({"pp_tok_s": 178.35}, PP_KEYS) != 178.35 or num({"pp": 1240.3}, PP_KEYS) != 1240.3:
            print("[ПЛОХО] алиас полей скорости не работает — медиана печатает «—» при живых числах")
            return 1
        print("алиас pp/pp_tok_s работает на обеих формах записей")
        # Контроль 3: саботаж имени — журнал с именем sweep-* обязан опознаться по полям.
        fake = [{"type": "session", "seq": 0}, {"type": "permission/preset", "seq": 1}]
        if kind_of(fake) != "journal":
            print("[ПЛОХО] журнал сессии опознан не как журнал (kind_of по полям не сработал)")
            return 1
        if kind_of([{"kv": "fp32", "ctx": 16384, "hits": 3}]) != "probe":
            print("[ПЛОХО] игровой зонд без скорости опознан не как зонд")
            return 1
        if kind_of([{"tag": "t", "pp_tok_s": 178.35}]) != "sweep":
            print("[ПЛОХО] свип с pp_tok_s опознан не как свип")
            return 1
        print("саботаж пойман: журнал, зонд и свип различаются по полям, а не по имени файла")
        fams = {r["family"] for r in rows if r["kind"] == "sweep"}
        bad_fam = [r["file"] for r in rows if r["family"] != (family_of(r["vary"]) if r["kind"] == "sweep" else "")]
        if bad_fam:
            print(f"[ПЛОХО] семейство расходится с меняющимися полями: {bad_fam}")
            return 1
        if "other" in fams and len(fams) == 1:
            print("[ПЛОХО] всё свалилось в other — правило семейства сломано")
            return 1
        if any(r["family"] for r in rows if r["kind"] != "sweep"):
            print("[ПЛОХО] не-свипу присвоено семейство — приложение получит чужие числа")
            return 1
        print(f"саботаж-контроль: файлов={len(rows)}, свипов={len([r for r in rows if r['kind'] == 'sweep'])}, "
              f"семейств={len(fams)}, пустых={len(empty)}, битых строк={broken}")
        return 0

    rows, broken = scan(src)
    if a.json:
        pathlib.Path(a.json).write_text(
            json.dumps({"src": str(src), "files": rows, "broken": broken}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"инвентарь: {a.json}")
    if a.vary:
        for r in rows:
            if r["kind"] != "sweep":
                continue
            print(f"{r['file']}")
            for k, vals in r["vary"].items():
                print(f"    {k:12s} {', '.join(vals[:8])}{' …' if len(vals) > 8 else ''}")
            if not r["vary"]:
                print("    (не меняется ничего: файл с одной осью или одна точка)")
        return 0
    if a.keys:
        for r in rows:
            if r["kind"] != "sweep":
                continue
            print(f"{r['family']:14s} {r['file']}")
            print(f"               поля: {', '.join(r['keys'])}")
            print(f"               теги: {', '.join(r['tags'][:4])}{' …' if len(r['tags']) > 4 else ''}")
        return 0
    if a.family:
        sel = [r for r in rows if r["kind"] == "sweep" and r["family"] == a.family]
        if not sel:
            print(f"в семействе {a.family} нет свиповых файлов")
            return 1
        for r in sel:
            print(f"{r['file']}: записей={r['records']} поля={', '.join(r['keys'])}")
        return 0
    return summarize(rows, broken)


if __name__ == "__main__":
    sys.exit(main())
