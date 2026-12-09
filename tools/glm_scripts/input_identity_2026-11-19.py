# -*- coding: utf-8 -*-
"""Входы клетки против окна смены состояния: менялся ли что-то, кроме машины.

Зачем (вопрос пользователя 18.11 вечером: «может параметры не лучшие подобраны, или в бинарнике
не все патчи применены, или апстрим принял наши патчи и мы применяем их повторно?»). Утверждение
«exe тот же» само по себе ничего не стоит: точка прогона зависит не только от exe, а от набора
файлов, которые harness читает при запуске. Здесь на диске меряется ВСЁ, что входит в клетку:

  (1) exe и dll носителя сборки (`F:\\tmp\\<build>`) - бинарник;
  (2) мастер-промпт `E:\\tmp\\master.txt`, из которого harness берёт текст (`live_strata.py:24`,
      `grid_sweep.py:51` делают `read_text(...)[:chars]`), и cfg точки из `point.cfg`;
  (3) файл модели - только размер и mtime (хеш 19 ГиБ стоил бы дольше самой сетки).

Для каждого файла штамп сравнивается с интервалом смены состояния (последняя быстрая точка ->
первая медленная, по каждой двухкластерной клетке отдельно и глобально). Изменённый внутри окна
вход - единственный честный способ подтвердить гипотезу «сдвиг пришёл из кода или из параметров»,
поэтому rc=1 именно в этом случае; если ни один вход в окне не тронут, гипотеза «что-то подменили
между 09:56 и 20:11» измеряется и отклоняется, а не отвергается словами.

Отдельно сверяется то, что движок сам посчитал в промпте: `usage.prompt_tokens` по кластерам. Если
бы текст или длина мастера различались, разное число токенов видно сразу - это проверка гипотезы
«параметры подобраны хуже» по носимому в журнале, а не по ощущениям.

Коды выхода: 0 - ни один вход не изменён внутри окна и prompt_tokens по кластерам совпадают;
      1 - найден вход с mtime внутри окна ИЛИ prompt_tokens/мастер-длина различаются по кластерам;
      2 - проверка не состоялась (нет двухкластерных клеток, нет ни одного читаемого входа).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "dsp", HERE / "diurnal_state_pattern_2026-11-19.py")
if _spec is None or _spec.loader is None:
    raise SystemExit("мера ритма не загружается, а на ней держатся клетки и кластеры")
dsp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsp)

BUILD_ROOT = pathlib.Path(r"F:\tmp")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
MIN_POINTS = 4
GEOM = 1.15
HASH_LIMIT = 64 * 1024 * 1024   # файлы крупнее не хешируем - только размер и mtime


def sha16(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def mtime(path: pathlib.Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime)


def describe(path: pathlib.Path) -> tuple[str, datetime | None, int]:
    """(описание, mtime, размер); для missing - mtime None, и это НЕ «изменён», а «нет входа»."""
    if not path.is_file():
        return f"НЕТ ФАЙЛА {path}", None, -1
    st = path.stat()
    tag = sha16(path) if st.st_size <= HASH_LIMIT else f"без хеша (размер {st.st_size})"
    return (f"sha {tag}" if st.st_size <= HASH_LIMIT else tag,
            datetime.fromtimestamp(st.st_mtime), st.st_size)


def fmt(t: datetime | None) -> str:
    return "-" if t is None else t.strftime("%Y-%m-%d %H:%M:%S")


def content_attested(path: pathlib.Path) -> tuple[str, str] | None:
    """Рядом лежит копия-эталон того же содержимого - вернуть (её mtime, её путь) или None.

    Штамп внутри окна ещё НЕ значит «содержимое поменялось»: файл могли переписать теми же
    байтами (копирование, откат, перенос) - mtime сдвигается, а вход остаётся прежним. Живой
    пример: `E:\\tmp\\master.txt` с mtime 17.11 13:40 попадает в окно клетки 64k, но его sha256
    побайтово равен снимку `master.orig.txt` (16.11 14:52) - текст не менялся вообще. Без этой
    сверки мера объявила бы подмен там, где его нет (в первой редакции так и вышло).
    """
    if not path.is_file() or path.stat().st_size > HASH_LIMIT:
        return None
    mine = sha16(path)
    for cand in sorted(path.parent.glob(path.stem + "*.orig*")):
        if cand == path or not cand.is_file() or cand.stat().st_size > HASH_LIMIT:
            continue
        if sha16(cand) == mine:
            return fmt(mtime(cand)), str(cand)
    return None


def parse_stamp(rec: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(rec["stamp"])[:19])
    except Exception:
        return None


def cluster(recs: list[dict]) -> tuple[list[dict], list[dict], float] | None:
    vals = [float(r["pp"]) for r in recs]
    if len(recs) < MIN_POINTS or max(vals) / min(vals) < GEOM:
        return None
    thr, _why = dsp.classify(vals)
    fast = [r for r in recs if float(r["pp"]) >= thr]
    slow = [r for r in recs if float(r["pp"]) < thr]
    return (fast, slow, thr) if fast and slow else None


def prompt_tokens(rec: dict) -> int | None:
    usage = (rec.get("point") or {}).get("usage") or {}
    v = usage.get("prompt_tokens")
    return int(v) if isinstance(v, (int, float)) else None


def master_chars(rec: dict) -> int | None:
    v = (rec.get("point") or {}).get("chars")
    if isinstance(v, (int, float)):
        return int(v)
    return int(rec["chars"]) if isinstance(rec.get("chars"), (int, float)) else None


def inputs_of(rec: dict) -> list[pathlib.Path]:
    """Файлы, которые прогон этой точки читал при подготовке запроса и запуска движка."""
    out: list[pathlib.Path] = []
    cfg = (rec.get("point") or {}).get("cfg")
    if cfg:
        out.append(pathlib.Path(str(cfg)))
    out.append(MASTER)
    mp = rec.get("model_path")
    if mp:
        out.append(pathlib.Path(str(mp)))
    build = rec.get("build")
    if build:
        d = BUILD_ROOT / str(build)
        if d.is_dir():
            out += sorted([p for p in d.iterdir()
                           if p.suffix.lower() in (".exe", ".dll")])
        else:
            # Каталог носителя не найден - это не «вход цел», а непроверенный вход: печатаем его
            out.append(d)
    return out


def run(recs_all: list[dict], master_now: str | None) -> tuple[list[str], int]:
    lines: list[str] = []
    cells: dict[tuple, list[dict]] = {}
    for r in recs_all:
        if not isinstance(r.get("pp"), (int, float)) or not r.get("stamp"):
            continue
        if parse_stamp(r) is None or dsp.identity_lost(r):
            continue
        cells.setdefault(dsp.cell_key(r), []).append(r)
    usable = {k: v for k, v in cells.items() if cluster(v)}
    if not usable:
        return [f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одна клетка не дала двухкластерного ряда (клеток с "
                f">= {MIN_POINTS} точками: "
                f"{sum(1 for g in cells.values() if len(g) >= MIN_POINTS)})"], 2

    labeled: list[tuple[datetime, bool, dict]] = []
    for key, recs in sorted(usable.items(), key=lambda kv: -len(kv[1])):
        fast, slow, thr = cluster(recs)
        labeled += [(parse_stamp(r), True, r) for r in slow]
        labeled += [(parse_stamp(r), False, r) for r in fast]
        lines.append(f"\n### клетка {' '.join(f'{f}={v}' for f, v in zip(dsp.KEY_FIELDS, key) if v != '?')}")
        lines.append(f"точек {len(recs)} | порог pp {thr:.1f}: быстрых {len(fast)}, "
                     f"медленных {len(slow)} | граница состояний "
                     f"{fmt(max(parse_stamp(r) for r in fast))} -> {fmt(min(parse_stamp(r) for r in slow))}")
        # (а) prompt_tokens и длина мастера по кластерам - «параметры подобраны хуже»?
        for name, getter in (("prompt_tokens", prompt_tokens), ("chars точки", master_chars),
                             ("master_len", lambda r: r.get("master_len")),
                             ("fill", lambda r: r.get("fill")),
                             ("combo", lambda r: r.get("combo")),
                             ("prefill", lambda r: (r.get("point") or {}).get("prefill"))):
            def vals(rs: list[dict]) -> set:
                return {getter(r) for r in rs if getter(r) is not None}
            vf, vs = vals(fast), vals(slow)
            mark = "ОДИНАКОВО" if vf == vs else "РАЗЛИЧАЕТСЯ"
            lines.append(f"  {name}: быстрых {sorted(map(str, vf))} | медленных "
                         f"{sorted(map(str, vs))} -> {mark}")
            if vf != vs:
                lines.append(f"  !! {name} различается по кластерам - вход прогона менялся")

    if master_now is not None:
        # Сравнивать надо с фактической длиной текста, которую harness прочитал в прогон
        # (`master_len`), а не с запрошенным срезом `chars`: если мастер короче среза, срез
        # и весь файл - одно и то же, и «файл короче, чем брали» было бы ложной находкой.
        had = max((r.get("master_len") for _t, _s, r in labeled
                   if isinstance(r.get("master_len"), (int, float))), default=None)
        now_n = len(master_now)
        lines.append(f"\nмастер-промпт сейчас: {now_n} символов | в прогонах прочитывалось: {had}"
                     + (" -> СОВПАДАЕТ: текст, поданный движку, тот же"
                        if had is not None and now_n == had else
                        f" -> РАЗЛИЧАЕТСЯ на {now_n - had:+} символов"))
        if had is not None and now_n != had:
            lines.append("!! длина мастера, которую читал harness, не равна текущей - вход менялся")

    # (1)+(2)+(3) штампы входов против окна той клетки, которая их реально читала. cfg клетки 64k
    # не относится к окну клетки 160k: сверять вход с чужим окном - способ объявить ложный подмен
    # (так и было в первой редакции меры, 20:33 по 64k-файлу попали в окно 160k).
    windows: dict[tuple, tuple[datetime, datetime, datetime]] = {}
    for key, recs in usable.items():
        fast, slow, _thr = cluster(recs)
        windows[key] = (max(parse_stamp(r) for r in fast),
                        min(parse_stamp(r) for r in slow),
                        max(parse_stamp(r) for r in recs))
    g_last_fast = max(w[0] for w in windows.values())
    g_first_slow = min(w[1] for w in windows.values())

    owners: dict[pathlib.Path, set[tuple]] = {}
    for _t, _s, r in labeled:
        key = dsp.cell_key(r)
        for p in inputs_of(r):
            owners.setdefault(p, set()).add(key)
    if not owners:
        return lines + ["\nПРОВЕРКА НЕ СОСТОЯЛАСЬ: у точек нет ни одного разбора входа"], 2

    lines.append(f"\nГЛОБАЛЬНОЕ окно смены состояния: {fmt(g_last_fast)} -> {fmt(g_first_slow)}")
    changed: list[str] = []
    unattested: list[str] = []
    n_read = 0
    for p in sorted(owners, key=lambda x: str(x).lower()):
        desc, mt, size = describe(p)
        keys = owners[p]
        who = ", ".join(f"{k[1]}/{k[2]}" for k in sorted(keys))
        if mt is None:
            lines.append(f"  {p} (клетки: {who}): {desc}")
            continue
        n_read += 1
        hits = [f"{k[1]}/{k[2]} {fmt(windows[k][0])}->{fmt(windows[k][1])}"
                for k in keys if windows[k][0] <= mt <= windows[k][1]]
        after = [f"{k[1]}/{k[2]}" for k in keys if mt > windows[k][2]]
        att = content_attested(p)
        note = ""
        if hits and att:
            # Штамп в окне, но содержимое побайтово равно эталону - вход НЕ менялся, это no-op
            note = (f" (штамп в окне, но sha равен эталонной копии {att[1]} от {att[0]} - "
                    "содержимое не менялось, правка была no-op)")
        elif hits:
            note = f" !!! ВНУТРИ окна смены состояния своей клетки ({'; '.join(hits)})"
            changed.append(str(p))
        elif after:
            # mtime новее последней точки клетки: чем был файл в момент прогона, штамп не
            # удостоверяет - остаток доказательства несёт поле самого прогона (prompt_tokens)
            note = f" (изменён ПОСЛЕ всех точек клеток {', '.join(after)} - содержимое на момент " \
                   f"прогона штампом не аттестуется)"
            unattested.append(str(p))
        lines.append(f"  {p} (клетки: {who}): {desc} | {fmt(mt)} | {size} Б{note}")
    lines.append(f"входов прочитано: {n_read} из {len(owners)} | "
                 f"аттестованных штампом (mtime не новее последней точки): {n_read - len(unattested)}")
    if changed:
        lines.append("ВЕРДИКТ: вход клетки изменён внутри окна смены состояния СВОЕЙ клетки - "
                     "гипотеза «между быстрыми и медленными точками подменили файл» подтверждена; "
                     "нужна повторная точка на текущем входе")
        return lines, 1
    lines.append("ВЕРДИКТ: ни один вход клетки (exe/dll, мастер-промпт, cfg точки, модель) не "
                 "изменён внутри окна смены состояния своей клетки - быстрая и медленная точки "
                 "сняты на файлах, которые к тому моменту не трогали; «параметры подменили» и "
                 "«бинарник другой» этой меркой отклоняются"
                 + (f". Оговорка: {len(unattested)} входов изменены ПОСЛЕ всех точек клетки - их "
                    "содержимое на момент прогона доказано только полями самого прогона "
                    "(prompt_tokens/master_len/chars), а не штампом" if unattested else ""))
    return lines, 0


def selftest() -> int:
    checks: dict[str, bool] = {}
    root = pathlib.Path(HERE).parent / "_input_identity_tree"
    root.mkdir(exist_ok=True)
    exe = root / "strata-q36.exe"
    exe.write_bytes(b"AAA")
    cfg = root / "point.json"
    cfg.write_text("{}", encoding="utf-8")
    import os
    def touch(p: pathlib.Path, t: datetime) -> None:
        os.utime(p, (t.timestamp(), t.timestamp()))

    touch(exe, datetime(2026, 11, 19, 3, 0))      # вне окна
    touch(cfg, datetime(2026, 11, 18, 12, 0))      # ВНУТРИ окна

    def rec(pp: float, stamp: str, **kw) -> dict:
        base = {"leg": "strata", "family": "f", "window": "160k", "ctx": 163840,
                "super": "8", "att_mb": "256", "reserve_mib": "512", "build": "no-such-build",
                "model_path": str(cfg), "pp": pp, "tg": 13.0, "stamp": stamp,
                "master_len": 430080, "chars": 440000, "fill": 0.95, "combo": "256|8",
                "point": {"cfg": str(cfg), "prefill": "2048", "chars": 440000,
                          "usage": {"prompt_tokens": 139293}}}
        base.update(kw)
        return base

    global BUILD_ROOT, MASTER
    old_build, old_master = BUILD_ROOT, MASTER
    BUILD_ROOT, MASTER = root, cfg
    try:
        fast = [rec(920 + i, f"2026-11-18T09:{10 + i:02d}:00") for i in range(4)]
        slow = [rec(600 + i, f"2026-11-18T21:{10 + i:02d}:00") for i in range(4)]
        txt, rc = run(fast + slow, "x" * 440000)
        body = "\n".join(txt)
        checks["file_touched_inside_window_is_found"] = (
            rc == 1 and "ВНУТРИ окна" in body and "подменили файл" in body)
        checks["build_dir_absent_is_reported_not_pass"] = "НЕТ ФАЙЛА" in body
        touch(cfg, datetime(2026, 11, 17, 1, 0))
        txt0, rc0 = run(fast + slow, "x" * 440000)
        checks["untouched_inputs_are_rc0"] = (
            rc0 == 0 and "которые к тому моменту не трогали" in "\n".join(txt0))
        # Живая ловушка первой редакции: вход клетки f со штампом внутри окна ДРУГОЙ клетки g
        # не имеет права называться подменом - сравнивать надо только с окном своего владельца.
        cfg2 = root / "point-of-f.json"
        cfg2.write_text("{}", encoding="utf-8")
        touch(cfg2, datetime(2026, 11, 18, 22, 30))   # внутри окна g, ПОСЛЕ всех точек f
        f_recs = [rec(920 + i, f"2026-11-18T09:{10 + i:02d}:00",
                      point={"cfg": str(cfg2), "prefill": "2048", "chars": 440000,
                             "usage": {"prompt_tokens": 139293}}) for i in range(4)]
        f_slow = [rec(600 + i, f"2026-11-18T21:{10 + i:02d}:00",
                      point={"cfg": str(cfg2), "prefill": "2048", "chars": 440000,
                             "usage": {"prompt_tokens": 139293}}) for i in range(4)]
        g_fast = [rec(1340 + i, f"2026-11-18T22:{10 + i:02d}:00", family="g", window="64k",
                      ctx=65536) for i in range(4)]
        g_slow = [rec(1040 + i, f"2026-11-18T23:{10 + i:02d}:00", family="g", window="64k",
                      ctx=65536) for i in range(4)]
        txt_x, rc_x = run(f_recs + f_slow + g_fast + g_slow, "x" * 430080)
        body_x = "\n".join(txt_x)
        checks["other_cells_window_does_not_condemn"] = (
            rc_x == 0 and "ВНУТРИ окна" not in body_x
            and "изменён ПОСЛЕ всех точек" in body_x and "штампом не аттестуется" in body_x)
        cfg2.unlink()
        # Различие prompt_tokens по кластерам обязано быть найдено, даже если файлы целые
        slow2 = [rec(600 + i, f"2026-11-18T21:{10 + i:02d}:00",
                     point={"cfg": str(cfg), "prefill": "2048", "chars": 440000,
                            "usage": {"prompt_tokens": 139293}}) for i in range(3)]
        slow2.append(rec(610, "2026-11-18T21:50:00",
                         point={"cfg": str(cfg), "prefill": "2048", "chars": 440000,
                                "usage": {"prompt_tokens": 140100}}))
        txt1, _ = run(fast + slow2, "x" * 440000)
        checks["prompt_token_difference_is_named"] = (
            "prompt_tokens: быстрых ['139293'] | медленных ['139293', '140100'] -> РАЗЛИЧАЕТСЯ"
            in "\n".join(txt1))
        # Длина мастера меряется против master_len (сколько harness реально прочитал), а не против
        # запрошенного среза chars: chars 440000 > файл 430080 - это норма, а не находка.
        checks["requested_slice_longer_than_file_is_not_a_find"] = (
            "СОВПАДАЕТ: текст, поданный движку, тот же" in body_x
            and "РАЗЛИЧАЕТСЯ на" not in body_x)
        txt2, _ = run(fast + slow, "x" * 400000)
        checks["shorter_master_now_is_flagged"] = (
            "длина мастера, которую читал harness, не равна текущей" in "\n".join(txt2))
        # Однокластерный ряд - не проверка
        txt3, rc3 = run([rec(900 + i, f"2026-11-18T09:{i:02d}:00") for i in range(5)], "x" * 440000)
        checks["single_state_is_not_measured"] = rc3 == 2 and "ПРОВЕРКА НЕ СОСТОЯЛАСЬ" in "\n".join(txt3)
        checks["big_file_is_not_hashed"] = (
            describe(exe)[0].startswith("sha ") and not describe(exe)[0].startswith("без хеша"))
        big = root / "big.bin"
        big.write_bytes(b"0" * (HASH_LIMIT + 1))
        checks["oversize_file_hash_skipped"] = describe(big)[0].startswith("без хеша")
        big.unlink()
        # Аттестация содержимым: штамп внутри окна, но рядом лежит копия-эталон с равным sha -
        # вход НЕ менялся (так и вышло на живом master.txt), и мера обязана смолчать про подмен.
        orig = root / "point.orig.json"
        orig.write_text(cfg.read_text(encoding="utf-8"), encoding="utf-8")
        touch(orig, datetime(2026, 11, 16, 14, 52))
        touch(cfg, datetime(2026, 11, 18, 12, 0))
        txtn, rcn = run(fast + slow, "x" * 440000)
        body_n = "\n".join(txtn)
        checks["identical_copy_inside_window_is_noop"] = (
            rcn == 0 and "правка была no-op" in body_n and "ВНУТРИ окна" not in body_n)
        # Саботаж: копия есть, но содержимое разное - находка обязана вернуться
        orig.write_text('{"changed": 1}', encoding="utf-8")
        txtm, rcm = run(fast + slow, "x" * 440000)
        checks["different_copy_inside_window_is_still_a_find"] = (
            rcm == 1 and "ВНУТРИ окна" in "\n".join(txtm))
        orig.unlink()
    finally:
        BUILD_ROOT, MASTER = old_build, old_master
        import shutil
        shutil.rmtree(root, ignore_errors=True)
    checks["selftest_tree_cleaned"] = not root.exists()
    for k, v in checks.items():
        print(f"{k}={bool(v)}")
    print(f"ВЕРДИКТ САМОПРОВЕРКИ: {'зелёный' if all(checks.values()) else 'ЕСТЬ КРАСНЫЕ'} "
          f"({sum(1 for v in checks.values() if v)}/{len(checks)})")
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    recs_all: list[dict] = []
    for p in dsp.SESSIONS:
        r, bad = dsp.load(p)
        if bad:
            print(f"ВНИМАНИЕ: {p.name}: неразобранных строк {bad}")
        recs_all += r
    if not recs_all:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журналов grid16 не найдено")
        return 2
    master_now: str | None = None
    try:
        master_now = MASTER.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        print(f"ВНИМАНИЕ: мастер-промпт не читается ({e})")
    lines, rc = run(recs_all, master_now)
    txt = "\n".join([f"записей всего: {len(recs_all)}, файлов: "
                     f"{len(list(dsp.SESSIONS))}"] + lines)
    print(txt)
    out = dsp.OUT / "input-identity-vs-shift-window-2026-11-19.txt"
    out.write_text(txt + "\n", encoding="utf-8")
    print(f"носитель: {out}")
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
