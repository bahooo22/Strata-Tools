# -*- coding: utf-8 -*-
"""Сдвиг pp в клетке pin: профиль загрузки движка по её же логу.

Зачем: в клетке pin (sync1622-build-strata, kat-iq4xs, 160k) pp падает с ~928
утром до ~608 вечером при байт-идентичном exe; полное время прогона растёт
(253 с -> 340 с). Поля времени загрузки в журнале нет, поэтому состояние
грузится из двух оставшихся носителей: (а) строки самого журнала - `note`
(гейт свободной VRAM) и `engine` (сколько токенов переиспользовано), (б) лог
движка, путь к которому записан в конфиге точки (`point.cfg` -> `log`).

Мера берёт ОДНУ клетку с идентичными условиями съёмки (группировка по полям
условий из pp_time_shift_probe, а не только сборка/семейство/окно) и сравнивает
лог каждой точки с логом базовой. Различия: SAME_DIFF - тот же шаблон строки с
другими числами, ONLY_BASE - строка пропала, ONLY_MARK - строка появилась.

Коды выхода: 0 - раскладок loading-состояния совпали во всех точках,
1 - расходятся, 2 - проверка не состоялась (журнал/клетка/база/лог недоступны).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_LOG_BYTES = 16 * 1024 * 1024

STATE_RE = re.compile(
    r"(?i)(vram|vid?mem|memory|mem_|offload|unload|expert|layer|ncmoe|slot|kv"
    r"|cache|graph|mmap|reserve|pinned|context|batch|chunk|thread"
    r"|device|cuda|clock|warmup|alloc|load)")
NOISE_RE = re.compile(r"(?i)(\b\d+(?:[.,]\d+)?\s*%|\bt/s\b|processing|progress)")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def masked(line: str) -> str:
    return NUM_RE.sub("#", line.strip())


def digits(line: str) -> list[str]:
    return NUM_RE.findall(line)


def profile(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for raw in text.splitlines():
        s = raw.strip()
        if not s or len(s) > 300:
            continue
        if not STATE_RE.search(s) or NOISE_RE.search(s):
            continue
        out.setdefault(masked(s), []).append(s)
    return out


def diff_profile(base: dict[str, list[str]], mark: dict[str, list[str]]) -> dict:
    same_diff, only_base, only_mark, identical = [], [], [], 0
    for k in sorted(set(base) | set(mark)):
        if k in base and k in mark:
            if digits(base[k][0]) == digits(mark[k][0]):
                identical += 1
            else:
                same_diff.append((base[k][0], mark[k][0]))
        elif k in base:
            only_base.append(base[k][0])
        else:
            only_mark.append(mark[k][0])
    return {"same_diff": same_diff, "only_base": only_base,
            "only_mark": only_mark, "identical": identical}


def load_probe():
    spec = importlib.util.spec_from_file_location(
        "pts", HERE / "pp_time_shift_probe_2026-11-18.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def groups_of(pts, summary) -> list[tuple[tuple, list[dict]]]:
    rows, _bad, _arts = summary.load_days(summary.GLM)
    clean, _dirty, _susp = summary.split_dirty(rows)
    use = [r for r in clean if isinstance(r.get("pp"), (int, float)) and r.get("stamp")]
    by: dict[tuple, list[dict]] = {}
    for r in use:
        sig = r.get("_sig")
        if sig is None:
            sig = tuple(sorted(pts.cond_fields(r).items()))
            r["_sig"] = sig
        by.setdefault(sig, []).append(r)
    for v in by.values():
        v.sort(key=lambda r: str(r.get("stamp")))
    return sorted(by.items(), key=lambda kv: -len(kv[1]))


def pick_cell(pts, summary, build: str, family: str,
              window: str) -> tuple[tuple, list[dict], list[tuple]]:
    near = []
    for sig, recs in groups_of(pts, summary):
        d = dict(sig)
        if d.get("build") == build and d.get("family") == family \
                and d.get("window") == window:
            near.append((sig, recs))
    if not near:
        return (), [], []
    near.sort(key=lambda sr: -len(sr[1]))
    return near[0][0], near[0][1], [sr[0] for sr in near[1:]]


def log_of(rec: dict) -> tuple[str | None, str]:
    p = rec.get("log")
    src = "поле log записи"
    if not p:
        point = rec.get("point") if isinstance(rec.get("point"), dict) else {}
        cfg = point.get("cfg") or rec.get("cfg")
        if not cfg:
            return None, "ни log, ни cfg у записи нет"
        src = f"cfg {cfg}"
        path = Path(str(cfg))
        if not path.is_absolute() or not path.exists():
            return None, f"cfg не найден: {src}"
        try:
            p = json.loads(path.read_text(encoding="utf-8",
                                          errors="replace")).get("log")
        except (OSError, ValueError) as exc:
            return None, f"cfg не разобран ({exc.__class__.__name__}): {src}"
    if not p:
        return None, f"в {src} ключ log пуст"
    path = Path(str(p))
    if not path.is_absolute():
        return None, f"путь к логу не абсолютный ({src}): {p}"
    if not path.exists():
        return None, f"лог не найден ({src}): {p}"
    try:
        return str(path), ""
    except OSError as exc:
        return None, f"лог не читается ({exc.__class__.__name__}): {p}"


def read_profile(rec: dict) -> tuple[dict | None, str, str]:
    path, why = log_of(rec)
    if path is None:
        return None, "", why
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return profile(fh.read(MAX_LOG_BYTES)), path, ""
    except OSError as exc:
        return None, path, f"лог не читается ({exc.__class__.__name__})"


def state_lines(rec: dict) -> str:
    note = rec.get("note")
    notes = "; ".join(str(x) for x in note) if isinstance(note, list) else str(note or "-")
    eng = re.sub(r"\s+", " ", str(rec.get("engine") or "-"))
    return (f"    состояние журнала: {notes[:160]}\n"
            f"    строка движка: {eng[:190]}")


def report(recs: list[dict], sig: dict, baseline_tag: str | None) -> tuple[str, int]:
    if not recs:
        return ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: клетка с такими условиями пуста", 2)
    base_i = 0
    if baseline_tag:
        hits = [i for i, r in enumerate(recs) if r.get("tag") == baseline_tag]
        if not hits:
            return (f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: tag={baseline_tag} в клетке нет "
                    f"(метки: {', '.join(str(r.get('tag')) for r in recs)})", 2)
        base_i = hits[0]
    base = recs[base_i]
    prof, path, why = read_profile(base)
    if prof is None:
        return (f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: лог базы недоступен: {why}", 2)
    # Лог - ПЕРЕЗАПИСЫВАЕМЫЙ носитель: если на одном пути сидит несколько точек клетки,
    # их «профили загрузки» тождественны по построению, и нулевой diff ничего не утверждает.
    # Подлинные посимвольные свидетели каждого прогона живут в полях engine/note -
    # для них есть journal_state_numbers_2026-11-18.py.
    on_same = sum(1 for r in recs if log_of(r)[0] == path)
    head = ("Клетка (все условия совпадают): "
            + " ".join(f"{k}={sig[k]}" for k in sorted(sig) if k in
                       ("leg", "build", "family", "window", "super", "att_mb",
                        "reserve_mib", "ctx", "chars", "combo"))
            + f" | точек {len(recs)}")
    lines = [head, f"База: {base.get('stamp')} tag={base.get('tag')} "
                   f"pp={base.get('pp')} tg={base.get('tg')} "
                   f"строк-состояний {len(prof)}",
             f"Лог базы: {path}", state_lines(base)]
    total = 0
    for i, r in enumerate(recs):
        if i == base_i:
            continue
        p2, path2, why2 = read_profile(r)
        if p2 is None:
            lines.append(f"  {r.get('stamp')} tag={r.get('tag')} "
                         f"pp={r.get('pp')}: ЛОГ НЕДОСТУПЕН ({why2})")
            continue
        d = diff_profile(prof, p2)
        n = len(d["same_diff"]) + len(d["only_base"]) + len(d["only_mark"])
        total += n
        lines.append(f"  {r.get('stamp')} tag={r.get('tag')} pp={r.get('pp')} "
                     f"tg={r.get('tg')} sec={r.get('seconds')}: "
                     f"совпало {d['identical']}, другие числа {len(d['same_diff'])}, "
                     f"пропало {len(d['only_base'])}, новое {len(d['only_mark'])}")
        lines.append(state_lines(r))
        for b, m in d["same_diff"][:10]:
            lines.append(f"      было:  {b[:150]}")
            lines.append(f"      стало: {m[:150]}")
        for b in d["only_base"][:4]:
            lines.append(f"      пропало: {b[:150]}")
        for m in d["only_mark"][:4]:
            lines.append(f"      новое:   {m[:150]}")
    if total == 0:
        if on_same > 1:
            lines.append(
                f"ВЕРДИКТ НЕ СОСТОЯСЯ: на одном логовом носителе ({path}) сидят "
                f"{on_same} точки клетки - сравнение по логу пустое, оно не умеет "
                "ничего опровергнуть. Числа состояния брать из engine/note "
                "(journal_state_numbers_2026-11-18.py).")
            return "\n".join(lines), 2
        lines.append("ВЕРДИКТ: профиль загрузки одина во всех точках - падение pp "
                     "не объясняется раскладкой памяти/offload. Сравнивать "
                     "значения из строк выше (время чтения промпта, гейт VRAM).")
        return "\n".join(lines), 0
    lines.append(f"ВЕРДИКТ: раскладка загрузки различается, расхождений {total}.")
    return "\n".join(lines), 1


def selftest() -> int:
    checks: dict[str, bool] = {}
    morning = """strata: vram free 8123 MiB of 8576 MiB
strata: offloaded experts 4 of 40 layers
strata: kv cache 163840 tokens, type q4_0
llama_perf: processing 45%, 1200 t/s
build: 2026-11-16 06:18
"""
    evening_diff = morning.replace("8123", "3110").replace(
        "experts 4 of 40", "experts 40 of 40")
    pm, pd = profile(morning), profile(evening_diff)
    checks["state_rows_found"] = len(pm) == 3
    checks["progress_excluded"] = "llama_perf: processing #%, # t/s" not in pm
    checks["build_stamp_not_state"] = "build: #" not in pm
    checks["self_identical_no_diff"] = (
        diff_profile(pm, pm)["identical"] == 3 and not
        diff_profile(pm, pm)["same_diff"])
    d = diff_profile(pm, pd)
    checks["catches_two_changes"] = len(d["same_diff"]) == 2
    checks["no_false_only_side"] = not d["only_base"] and not d["only_mark"]
    d3 = diff_profile(pm, profile("strata: kv cache 163840 tokens, type q4_0\n"))
    checks["missing_lines_reported"] = len(d3["only_base"]) == 2
    checks["present_line_not_flagged"] = not d3["same_diff"]
    d4 = diff_profile(pm, profile(morning + "\nstrata: new marker 12 pinned\n"))
    checks["new_line_reported"] = len(d4["only_mark"]) == 1
    # саботаж: недоступный носитель -> rc=2, а не «всё совпало»
    miss = {"stamp": "2026-11-18T09:44:00", "tag": "r1", "pp": 924.5,
            "log": str(HERE / "_definitely_missing_9f2c.log")}
    _t, rc = report([miss], {"build": "x"}, None)
    checks["missing_log_says_not_started"] = rc == 2
    _t, rc = report([], {"build": "x"}, None)
    checks["empty_cell_says_not_started"] = rc == 2
    _t, rc = report([miss], {"build": "x"}, "нет-такой-метки")
    checks["bad_baseline_says_not_started"] = rc == 2
    # лог из cfg: cfg отсутствует -> rc=2 с внятной причиной
    rec_cfg = {"stamp": "2026-11-18T09:44:00", "tag": "r1", "pp": 924.5,
               "point": {"cfg": str(HERE / "_no_such_cfg_9f2c.json")}}
    _t, rc = report([rec_cfg], {"build": "x"}, None)
    checks["missing_cfg_says_not_started"] = rc == 2
    good = HERE / "_pin_log_state_ctl_in.txt"
    good.write_text(morning, encoding="utf-8")
    good2 = HERE / "_pin_log_state_ctl_in2.txt"
    good2.write_text(morning, encoding="utf-8")
    cfg = HERE / "_pin_log_state_ctl_cfg.json"
    cfg.write_text(json.dumps({"log": str(good)}), encoding="utf-8")
    cfg2 = HERE / "_pin_log_state_ctl_cfg2.json"
    cfg2.write_text(json.dumps({"log": str(good2)}), encoding="utf-8")
    try:
        def rec(stamp, tag, pp, cfgpath, **kw):
            r = {"stamp": stamp, "tag": tag, "pp": pp,
                 "point": {"cfg": str(cfgpath)}}
            r.update(kw)
            return r
        # разные носители, идентичное содержимое -> истинный нулевой diff
        recs = [rec("2026-11-18T09:44:00", "r1", 924.5, cfg, tg=13.9,
                    note=["vram gate: 0 MiB занято"], engine="x"),
                rec("2026-11-18T21:28:00", "r3", 603.7, cfg2, tg=9.2, seconds=353.8,
                    note=[], engine="y")]
        _t, rc = report(recs, {"build": "x"}, None)
        checks["distinct_carriers_zero_diff_rc0"] = rc == 0
        # саботаж: тот же файл обслуживает обе точки -> вердикт не состоялся
        same = [rec("2026-11-18T09:44:00", "r1", 924.5, cfg, tg=13.9),
                rec("2026-11-18T21:28:00", "r3", 603.7, cfg, tg=9.2)]
        _t, rc = report(same, {"build": "x"}, None)
        checks["shared_carrier_says_not_started"] = (rc == 2
                                                     and "одном логовом носителе" in _t)
        bad = {"stamp": "2", "tag": "b", "pp": 1.0,
               "log": str(cfg)}  # cfg как лог -> шаблон не совпадёт с логом базы
        _t, rc2 = report(recs[:1] + [bad], {"build": "x"}, None)
        checks["wrong_carrier_detected"] = rc2 == 1
    finally:
        good.unlink(missing_ok=True)
        cfg.unlink(missing_ok=True)
        good2.unlink(missing_ok=True)
        cfg2.unlink(missing_ok=True)
    for k, v in checks.items():
        print(f"{k}={v}")
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--build", default="sync1622-build-strata")
    ap.add_argument("--family", default="kat-iq4xs")
    ap.add_argument("--window", default="160k")
    ap.add_argument("--baseline", default=None, help="tag точки-базы")
    ap.add_argument("--all-cells", action="store_true",
                    help="показать условие всех клеток сборки/семейства/окна")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    pts = load_probe()
    summary = pts.load_summary()
    sig, recs, others = pick_cell(pts, summary, a.build, a.family, a.window)
    if not recs:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет ни одной клетки с "
              f"build={a.build} family={a.family} window={a.window}")
        return 2
    print(f"Клеток с этим build/family/window: {1 + len(others)} "
          f"(берётся самая многоточечная; точек {len(recs)})")
    if a.all_cells:
        for s in [sig] + others:
            d = dict(s)
            print("  клетка: " + " ".join(f"{k}={d[k]}" for k in sorted(d)))
        return 0
    txt, rc = report(recs, dict(sig), a.baseline)
    print(txt)
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
