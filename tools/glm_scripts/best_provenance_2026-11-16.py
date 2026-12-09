#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Следствие грязного окна для подбора: best-файл несёт оси победителя, а `apply_best`
разносит их по профилям. Если победитель отобран по точке, снятой под компилятором, то оси
уже могли попасть в профили - это состояние стенда, а не число в отчёте.

Формат best-файла (пишет `run_tune` в носителе): оси лежат ВЕРХНИМИ ключами `att` / `super` /
`reserve`, а `combo` - строка вида `256|8`. Прежняя версия этой меры разбирала `combo` как
словарь и потому вала traceback на первом же живом файле; заодно она держала СВОЁ правило
грязи. Теперь вердикт берётся у `apply_best.winner_verdict` - у той же функции, по которой
перенос разрешается или запрещается, иначе две меры могли бы разойтись ровно в спорном случае.

Provenance доказывается штампом точки-победителя, а его пишут только best-файлы, созданные
после правки носителя. Для прежних файлов `winner_verdict` сопоставляет pp/tg с записями
артефакта; если совпала только грязная запись - победитель грязный, если не совпала ни одна
вердикт - «не доказан», и перенесённые такие оси считаются дефектом, подлежащим пересъёму.

Запуск:  python -X utf8 glm/scripts/best_provenance_2026-11-16.py [--dir КАТАЛОГ]
Контроль: python -X utf8 glm/scripts/best_provenance_2026-11-16.py --selftest
Коды:   0 - ни один рабочий профиль и ни один след лесенки не стоит на грязных/недоказанных осях,
        1 - такие профили есть (перенос лечится `apply_best` после пересъёма, след лесенки -
            только пересъёмкой самой лесенки),
        2 - best-файлов нет либо носитель/переносчик не читаются, то есть проверка не состоялась.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

SCRIPTS = pathlib.Path(__file__).resolve().parent
PROF_DIR = pathlib.Path(r"E:\tmp\grid16")
ART = (pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm"
                    r"\glm\2026-11-16_session\grid16-2026-11-16.jsonl"))
_mods: dict[str, object] = {}


def load_module(key: str, filename: str):
    """Импорт файла с дефисом в имени (имена носителя и переносчика нельзя import'ом)."""
    if key not in _mods:
        path = SCRIPTS / filename
        spec = importlib.util.spec_from_file_location(f"best_prov_{key}", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"{filename} не загружается")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _mods[key] = mod
    return _mods[key]


def axes_of_profile(p: pathlib.Path) -> tuple[str, str, str]:
    """Оси профиля в том же порядке, что и в best-файле: att, super, reserve."""
    data = json.loads(p.read_text(encoding="utf-8"))
    args = [str(x) for x in data.get("args") or []]
    env = data.get("env") or {}

    def flag(name: str) -> str:
        for i, a in enumerate(args):
            if a == name and i + 1 < len(args):
                return args[i + 1]
        return "?"
    return flag("--att-mb"), str(env.get("STRATA_Q36_SUPER_CHUNK", "?")), \
        flag("--vram-reserve-mib")


def best_axes(data: dict, ab) -> dict | None:
    """Верхние ключи осей best-файла; None - если ни одной оси в файле нет (тогда переноса быть не могло)."""
    axes = {k: (str(data[k]) if data.get(k) not in (None, "") else "") for k in ab.AXES}
    return axes if any(axes.values()) else None


def matches(prof_axes: tuple[str, str, str], axes: dict, ab) -> bool:
    """Профиль стоит на осях победителя.

    Обязательные оси - `att` и `super`: их именно варит подбор (combo вида `256|8`). Reserve -
    ось контрольная: профиль без флага `--vram-reserve-mib` не мог получить её из best-файла,
    поэтому требовать её совпадения значило бы тихо подать ложную чистоту именно там, где перенос
    уже случился. Если флаг в профиле объявлен - сверяем и его.
    """
    got = dict(zip(ab.AXES, prof_axes))
    required = [k for k in ("att", "super") if axes.get(k)]
    if required:
        if not all(got.get(k) == axes[k] for k in required):
            return False
    elif not axes.get("reserve"):
        return False
    if axes.get("reserve") and got.get("reserve") not in ("?", None) \
            and got["reserve"] != axes["reserve"]:
        return False
    return True


def report_one(bf: pathlib.Path, rows: list[dict], ab) -> dict:
    """Вердикт по одному best-файлу и два класса профилей, стоящих на его осях.

    Рабочий профиль (`grid16-<fam>-<win>.json`) - это то, что читают иглы и кодовая мера: если
    в нём оси грязного победителя, мерка качества идёт по неверным осям. След прогона (`-L<окно>`)
    пишет сама лесенка из `best_params`: он значит, что лесенка УЖЕ отмеряна на осях, выбранных
    грязной мерой. Разница важна: первое лечится переносом, второе - только пересъёмкой.
    """
    data = json.loads(bf.read_text(encoding="utf-8"))
    axes = best_axes(data, ab)
    verdict, why = ab.winner_verdict(data, rows)
    if axes is None:
        print(f"\n{bf.name}: осей нет ({why}) - переносить было нечего")
        return {"verdict": verdict, "work": [], "trace": []}
    fam = bf.name[len("grid16-best-"):-len("-strata.json")]
    hit = [p.name for p in ab.profiles_of(fam, bf.parent)
           if matches(axes_of_profile(p), axes, ab)]
    work = [n for n in hit if "-L" not in n]
    trace = [n for n in hit if "-L" in n]
    print(f"\n{bf.name}: axes={axes} combo={data.get('combo', '')} вердикт={verdict} ({why})")
    print(f"  рабочих профилей на этих осях: {len(work)}" + (f" - {', '.join(work)}" if work else ""))
    if trace:
        print(f"  следов прогона лесенки: {len(trace)} - {', '.join(trace)}")
    return {"verdict": verdict, "work": work, "trace": trace}


def run(prof_dir: pathlib.Path, rows: list[dict], ab) -> int:
    bests = [p for p in sorted(prof_dir.glob("grid16-best-*-strata.json"))
             if ab.BEST_RE.match(p.name)]
    if not bests:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в {prof_dir} нет grid16-best-*-strata.json")
        return 2
    tune = [r for r in rows if str(r.get("tag")) == "tune"]
    print(f"записей tune в артефакте: {len(tune)}, из них грязных: "
          f"{sum(1 for r in tune if ab.carrier().is_dirty(r))}")
    counts = {f"{v}:{k}": 0 for v in ("грязный", "не доказан")
              for k in ("рабочий", "след лесенки")}
    broken = 0
    for bf in bests:
        try:
            got = report_one(bf, rows, ab)
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            print(f"\n{bf.name}: РАЗОБРАТЬ НЕ УДАЛОСЬ - {exc}", file=sys.stderr)
            broken += 1
            continue
        if got["verdict"] in ("грязный", "не доказан"):
            counts[f'{got["verdict"]}:рабочий'] = len(got["work"])
            counts[f'{got["verdict"]}:след лесенки'] = len(got["trace"])
    print("\nитог: " + "; ".join(f"{k} - {v}" for k, v in counts.items())
          + f"; best-файлов не разобрано - {broken}")
    if broken:
        return 2
    return 1 if any(counts.values()) else 0


def selftest() -> int:
    import tempfile
    ab = load_module("ab", "apply_best_2026-11-16.py")
    g16 = ab.carrier()
    checks: dict[str, bool] = {}

    def write_best(d: pathlib.Path, fam: str, stamp: str, att: str, super_n: str) -> None:
        (d / f"grid16-best-{fam}-strata.json").write_text(json.dumps(
            {"family": fam, "leg": "strata", "window": "160k", "combo": f"{att}|{super_n}",
             "att": att, "super": super_n, "reserve": "256",
             "stamp": stamp, "seconds": 700, "pp": 900.0, "tg": 14.0}), encoding="utf-8")

    def write_profile(d: pathlib.Path, fam: str, att: str, super_n: str,
                      reserve: str = "") -> pathlib.Path:
        args = ["--engine", "s", "--att-mb", att]
        if reserve:
            args += ["--vram-reserve-mib", reserve]
        p = d / f"grid16-{fam}-160k.json"
        p.write_text(json.dumps({"args": args,
                                 "env": {"STRATA_Q36_SUPER_CHUNK": super_n}}), encoding="utf-8")
        return p

    with tempfile.TemporaryDirectory(prefix="best-prov-") as td:
        d = pathlib.Path(td)
        # 1. победитель внутри окна компиляции, профиль на его осях -> единственный верный сигнал
        write_best(d, "heretic-q4km", "2026-11-16T14:45:00", "256", "8")
        write_profile(d, "heretic-q4km", "256", "8", "256")
        checks["грязный победитель в профиле = 1"] = run(d, [], ab) == 1
        # 2. тот же профиль, но победитель снят вне окна -> проверки не нужны
        (d / "grid16-best-heretic-q4km-strata.json").unlink()
        write_best(d, "heretic-q4km", "2026-11-16T13:45:00", "256", "8")
        checks["чистый победитель = 0"] = run(d, [], ab) == 0
        # 3. недоказанный победитель (ни штампа, ни совпадения pp/tg с артефактом) на осях профиля
        (d / "grid16-best-heretic-q4km-strata.json").unlink()
        write_profile(d, "kat-q5km", "512", "4", "256")
        (d / "grid16-best-kat-q5km-strata.json").write_text(json.dumps(
            {"family": "kat-q5km", "leg": "strata", "att": "512", "super": "4",
             "pp": 123.4, "tg": 5.6}), encoding="utf-8")
        checks["недоказанный победитель = 1"] = run(d, [], ab) == 1
        # 4. best без осей: переноса быть не могло, ложной тревоги не поднимаем
        nodir = d / "noaxes"
        nodir.mkdir()
        (nodir / "grid16-best-mixtal-q4km-strata.json").write_text(json.dumps(
            {"family": "mixtal-q4km", "leg": "strata", "combo": ""}), encoding="utf-8")
        checks["best без осей = 0"] = run(nodir, [], ab) == 0
        # 5. ступенческий профиль свипа (-t3) не считается перенесённым
        sw = d / "sweep"
        sw.mkdir()
        write_best(sw, "huihui-q5km", "2026-11-16T14:45:00", "256", "8")
        (sw / "grid16-huihui-q5km-160k-t3.json").write_text(json.dumps(
            {"args": ["--att-mb", "256"], "env": {"STRATA_Q36_SUPER_CHUNK": "8"}}), encoding="utf-8")
        checks["ступень свипа не в счёт"] = run(sw, [], ab) == 0
        # 6. саботаж: best-файл не JSON -> проверка не состоялась, а не «всё чисто»
        bad = d / "bad"
        bad.mkdir()
        (bad / "grid16-best-kat-iq4xs-strata.json").write_text("{ это не json", encoding="utf-8")
        checks["битый best = 2"] = run(bad, [], ab) == 2
        # 7. саботаж: пустой каталог -> 2, молчаливый ноль недопустим
        empty = d / "empty"
        empty.mkdir()
        checks["пустой каталог = 2"] = run(empty, [], ab) == 2
        # 8. профиль БЕЗ флага reserve, но на осях грязного победителя - перенос считаем
        #    (иначе ложная чистота именно там, где оси уже разнесены).
        nr = d / "noreserve"
        nr.mkdir()
        write_best(nr, "kat-iq4xs", "2026-11-16T14:45:00", "256", "8")
        write_profile(nr, "kat-iq4xs", "256", "8")
        checks["без флага reserve всё равно перенос = 1"] = run(nr, [], ab) == 1
        # 9. а если reserve объявлен и НЕ совпал - это другие оси, не перенос.
        (nr / "grid16-kat-iq4xs-160k.json").write_text(json.dumps(
            {"args": ["--att-mb", "256", "--vram-reserve-mib", "0"],
             "env": {"STRATA_Q36_SUPER_CHUNK": "8"}}), encoding="utf-8")
        checks["reserve рассогласован = 0"] = run(nr, [], ab) == 0
        # 10. оси грязного победителя всплыли только в следе лесенки (-L): лесенка отмеряна на
        #     осях, выбранных под компилятором, - это тоже находка, а не «чисто».
        tr = d / "trace"
        tr.mkdir()
        write_best(tr, "kat-iq4xs", "2026-11-16T14:45:00", "256", "8")
        (tr / "grid16-kat-iq4xs-160k-L160k.json").write_text(json.dumps(
            {"args": ["--att-mb", "256", "--vram-reserve-mib", "256"],
             "env": {"STRATA_Q36_SUPER_CHUNK": "8"}}), encoding="utf-8")
        (tr / "grid16-kat-iq4xs-160k.json").write_text(json.dumps(
            {"args": ["--att-mb", "256", "--vram-reserve-mib", "1024"],
             "env": {"STRATA_Q36_SUPER_CHUNK": "4"}}), encoding="utf-8")
        checks["след лесенки = 1"] = run(tr, [], ab) == 1
        # 11. саботаж к итоговой строке: счётчики обязаны называться теми же словами, что и
        #     вердикт, иначе «итог» печатает нули рядом с реальными находками (ловлено 16.11).
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            run(tr, [], ab)
        checks["итог считает найденное"] = (
            "грязный:след лесенки - 1" in buf.getvalue()
            and "грязный:рабочий - 0" in buf.getvalue())
        checks["ось super читается из env"] = axes_of_profile(
            write_profile(d, "reader", "128", "4")) == ("128", "4", "?")
    checks["carrier тот же, что у переносчика"] = g16 is ab.carrier()
    ok = all(checks.values())
    print("\nbest_provenance:", "ok" if ok else "FAIL",
          "|", " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0 if ok else 1


def show_profiles(prof_dir: pathlib.Path, mask: str) -> int:
    """Оси каждого профиля маски - чтобы отличить перенесённые оси от совпадения по таблице."""
    files = sorted(prof_dir.glob(mask))
    if not files:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: под маску {mask} в {prof_dir} ничего не попало")
        return 2
    for p in files:
        try:
            att, sup, res = axes_of_profile(p)
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            print(f"{p.name:44} НЕ РАЗОБРАН: {exc}")
            continue
        print(f"{p.name:44} att={att:5} super={sup:4} reserve={res:6}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(PROF_DIR), metavar="КАТАЛОГ")
    ap.add_argument("--profiles", metavar="МАСКА",
                    help="только распечатать оси профилей по маске (например 'grid16-heretic-q4km-*')")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if a.selftest:
        return selftest()
    if a.profiles:
        return show_profiles(pathlib.Path(a.dir), a.profiles)
    try:
        ab = load_module("ab", "apply_best_2026-11-16.py")
    except RuntimeError as exc:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {exc}", file=sys.stderr)
        return 2
    rows = ab.artifact_rows(ART)
    if not rows:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакт пуст или не читается - {ART}", file=sys.stderr)
        return 2
    return run(pathlib.Path(a.dir), rows, ab)


if __name__ == "__main__":
    sys.exit(main())
