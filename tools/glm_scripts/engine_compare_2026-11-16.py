#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Контрольный замер двух сборок Страты на одной клетке (решение пользователя 16.11 15:51).

Сетка вечера снята на `F:\\tmp\\sync1622-build-strata`; соседка собрала новую ногу в
`F:\\tmp\\sync1636-build-strata`. Снимать остальное на новом движке вслепую нельзя: 84 чистые
записи артефакта - это старый движок, и в одной таблице два билда дали бы смешение. Поэтому
сначала мерка: одна и та же клетка, один и та же профили, только `exe`/`lib_dirs` переложены
на другую сборку, порядок чередуется по повторам (термодрейф не должен встать в одну колонку).

Запуск:  python -X utf8 glm/scripts/engine_compare_2026-11-16.py --selftest
         python -X utf8 glm/scripts/engine_compare_2026-11-16.py --family heretic-q4km --windows 96k
Коды:    0 - мерка снята и сведена, 1 - ни одной годной точки,
         2 - сборка или профиль недоступны (проверка не состоялась),
         4 - на стенде живёт компилятор или чужой прогон - прогон не поднят.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import importlib.util
import io
import json
import pathlib
import subprocess
import sys

SCRIPTS = pathlib.Path(__file__).resolve().parent
CARRIER = SCRIPTS / "grid16_run_2026-11-16.py"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session")
CMP_DIR = pathlib.Path(r"E:\tmp\grid16-cmp")
OUT_DEFAULT = SESS / "engine-compare-2026-11-16.jsonl"

OLD_BUILD = pathlib.Path(r"F:\tmp\sync1622-build-strata")
NEW_BUILD = pathlib.Path(r"F:\tmp\sync1636-build-strata")
BUILDS = {"sync1622": OLD_BUILD, "sync1636": NEW_BUILD}

# Что считать занятым стендом: toolchain сборке соседки и любой движок/носитель съёмки.
BUSY_IMAGES = ("nvcc.exe", "cicc.exe", "ptxas.exe", "cl.exe", "cmake.exe", "ninja.exe",
               "strata-q36.exe", "llama-server.exe")
TOOLCHAIN = ("nvcc.exe", "cicc.exe", "ptxas.exe", "cl.exe", "cmake.exe", "ninja.exe")


def carrier():
    """Носитель сетки: генератор профиля и прогон точки берём у него, а не удваиваем."""
    spec = importlib.util.spec_from_file_location("grid16_carrier_for_cmp", CARRIER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"носитель не загружается: {CARRIER}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def sha1_12(path: pathlib.Path) -> str:
    if not path.is_file():
        return ""
    h = hashlib.sha1()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:12]


def parse_tasklist(text: str) -> dict[str, int]:
    """`tasklist /FO CSV` -> {имя образа: число процессов}; заголовок и мусор отбрасываются."""
    out: dict[str, int] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        first = line.split('","')[0].lstrip('"')
        if not first or first == "Image Name":
            continue
        out[first] = out.get(first, 0) + 1
    return out


def decode_tasklist(raw: bytes) -> str:
    """tasklist пишет в OEM-кодировке консоли (cp866 на русской Windows), а не в UTF-8:
    при errors='strict' чтение потока роняло бы под-тред, и зонд остался бы с пустым
    списком, то есть с ложным «стенд свободен»."""
    for enc in ("cp866", "cp1251", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def busy_from_output(raw: bytes, rc: int) -> tuple[bool, list[str]]:
    """Вердикт занятости по сырому выводу tasklist: любой сбой разбора = «занято», не «свободно»."""
    if rc != 0:
        return True, [f"tasklist вернул rc={rc} - занятость не доказана"]
    text = decode_tasklist(raw)
    if not text.strip():
        return True, ["tasklist вернул пустой вывод - занятость не доказана"]
    got = parse_tasklist(text)
    if not got:
        return True, [f"вывод tasklist не разобран ({len(text)} символов) - занятость не доказана"]
    live = [f"{img} x{got[img]}" for img in BUSY_IMAGES if got.get(img)]
    return bool(live), live


def stand_busy() -> tuple[bool, list[str]]:
    try:
        res = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return True, [f"tasklist не отработал: {exc}"]
    return busy_from_output(res.stdout or b"", res.returncode)


def build_is_toolchain_busy(busy: list[str]) -> bool:
    return any(line.split(" x")[0] in TOOLCHAIN for line in busy)


def cmp_profile(g16, fam: str, win: str, build: pathlib.Path,
                dst_dir: pathlib.Path = CMP_DIR) -> pathlib.Path:
    """Тот же профиль клетки, но exe и lib_dirs переложены на другую сборку.

    Окно, att, reserve, super, модель, порт и gates остаются как в сетке: меряем движок,
    а не конфигурацию точки.
    """
    cfg = g16.make_profile(fam, win)
    exe = build / "strata-q36.exe"
    if not exe.is_file():
        raise FileNotFoundError(str(exe))
    cfg["exe"] = str(exe)
    libs = list(cfg.get("lib_dirs") or [])
    if libs:
        libs[0] = str(build)
    cfg["lib_dirs"] = libs
    cfg["log"] = str(SESS / f"engine-compare-{fam}-{win}-{build.name}.log")
    cfg["model_name"] = f"cmp-{fam}-{win}-{build.name}"
    # Профиль пишется здесь, а не через g16.write_profile, поэтому шаг токенизатора обязателен
    # и тут: без поля `tokenizer` serve.server уходит в несуществующий engine/pack/full и
    # точка отдаёт rc=1 «the model's tokenizer is missing» (17.11, обе сборки, 548 с на точку).
    if "tokenizer" not in cfg:
        cfg["tokenizer"] = str(g16.ensure_tokenizer(fam))
    dst_dir.mkdir(parents=True, exist_ok=True)
    p = dst_dir / f"grid16-{fam}-{win}-{build.name}.json"
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def order_for(rep: int, keys: list[str]) -> list[str]:
    """Чередование порядка по повторам: чётный - старый первым, нечётный - новый первым."""
    return keys if rep % 2 == 0 else list(reversed(keys))


def emit(fh, rec: dict) -> None:
    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    fh.flush()


def median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def summarise(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for key in sorted({str(r.get("build")) for r in rows}):
        ok = [r for r in rows if str(r.get("build")) == key and r.get("rc") == 0]
        out[key] = {"n": len(ok),
                    "pp": median([float(r["pp"]) for r in ok if r.get("pp") is not None]),
                    "tg": median([float(r["tg"]) for r in ok if r.get("tg") is not None]),
                    "sha1": sorted({str(r.get("exe_sha1")) for r in ok if r.get("exe_sha1")})}
    return out


def verdict(summ: dict[str, dict]) -> tuple[str, str, str]:
    """Кто быстрее и ключ победителя ('' - ничья или вердикта нет).

    Победитель возвращается отдельно: по нему печатается цена переключения, и сравнивать её
    надо с КЛЮЧОМ, а не с русской фразой вердикта.
    """
    keys = sorted(summ)
    if len(keys) != 2:
        return "нет вердикта", f"сборок в мерке {len(keys)}, нужна пара", ""
    a, b = (summ[k] for k in keys)
    if not a["pp"] or not b["pp"]:
        return "нет вердикта", "у одной из сборок нет годной точки", ""
    dpp = 100.0 * (b["pp"] - a["pp"]) / a["pp"]
    dtg = 100.0 * (b["tg"] - a["tg"]) / a["tg"] if a["tg"] and b["tg"] else 0.0
    if dpp > 1.0:
        return f"{keys[1]} лучше {keys[0]}", _line(keys, a, b, dpp, dtg), keys[1]
    if dpp < -1.0:
        return f"{keys[0]} лучше {keys[1]}", _line(keys, a, b, dpp, dtg), keys[0]
    return "разница в пределах 1 %", _line(keys, a, b, dpp, dtg), ""


def _line(keys: list[str], a: dict, b: dict, dpp: float, dtg: float) -> str:
    return (f"{keys[0]}: pp {a['pp']:.1f} tg {a['tg']:.1f} | "
            f"{keys[1]}: pp {b['pp']:.1f} tg {b['tg']:.1f} | "
            f"Δpp {dpp:+.1f} %, Δtg {dtg:+.1f} %")


def covered_cells(rows: list[dict], grid_tags: tuple[str, ...]) -> set[tuple[str, str, str]]:
    """Клетки рамки с чистой мерой - то, что придётся переснимать при смене сборки.

    Считается по правилу носителя (GRID_TAGS, rc=0, не грязь), а не по своему фильтру: две
    копии правила разошлись бы ровно в тот момент, когда по ним принимают решение о нескольких
    часах GPU.
    """
    return {(str(r.get("family")), str(r.get("leg")), str(r.get("window")))
            for r in rows if not r.get("rc") and (r.get("tag") or "") in tuple(grid_tags)}


def switch_cost(g16) -> str:
    try:
        rows = g16.read_records(g16.artifact_path())
    except OSError as exc:
        return f"цену переключения померить не удалось: артефакт не читается ({exc})"
    cells = covered_cells(rows, g16.GRID_TAGS)
    if not cells:
        return "клеток рамки с мерой: 0 - переснимать нечего, сетка ещё не снята"
    per_leg: dict[str, int] = {}
    for _, leg, _ in cells:
        per_leg[leg] = per_leg.get(leg, 0) + 1
    detail = ", ".join(f"{leg}: {per_leg[leg]}" for leg in sorted(per_leg))
    strata = per_leg.get("strata", 0)
    return (f"клеток рамки с мерой: {len(cells)} ({detail}). Мерка сравнивает только ногу strata, "
            f"переснимать клеток strata: {strata}; клетки llama при смене сборки Страты не "
            f"зависят от неё")


def preflight_rc(busy: bool, live: list[str], gate: bool) -> int:
    """Решение префлайта: 4 - прогон не поднимать, 0 - поднимать.

    Прежняя ветка `--force` вызывала run_measure, а тот отказывал при любой занятости, поэтому
    флаг ничего не разрешал и мерка вне очереди была невозможна. Под компилятором отказ не
    зависит от gate: --force не может сделать замер чистым под nvcc.
    """
    if busy and build_is_toolchain_busy(live):
        return 4
    return 4 if busy and gate else 0


def run_measure(a: argparse.Namespace, gate: bool = True) -> int:
    g16 = carrier()
    busy, live = stand_busy()
    if preflight_rc(busy, live, gate):
        print("СТЕНД ЗАНЯТ - прогон не поднят: " + ", ".join(live))
        print("Причина: " + ("идёт компиляция - мерка под ней была бы грязной"
                             if build_is_toolchain_busy(live) else "живёт движок или чужая съёмка"))
        return 4
    if busy:
        print("ВНИМАНИЕ: стенд занят (" + ", ".join(live) + "), прогон поднят по --force - "
              "числа могут быть грязными")
    for name, path in BUILDS.items():
        if not (path / "strata-q36.exe").is_file():
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у {name} нет {path / 'strata-q36.exe'}")
            return 2
    keys = list(BUILDS)
    wins = [w.strip() for w in a.windows.split(",") if w.strip()]
    fams = [f.strip() for f in a.family.split(",") if f.strip()]
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    good = 0
    with out.open("a", encoding="utf-8") as fh:
        for fam in fams:
            for win in wins:
                for rep in range(a.reps):
                    for name in order_for(rep, keys):
                        prof = cmp_profile(g16, fam, win, BUILDS[name])
                        exe = pathlib.Path(json.loads(prof.read_text(encoding="utf-8"))["exe"])
                        begin = dt.datetime.now()
                        print(f"=== {fam} {win} rep{rep} {name} ({sha1_12(exe)}) ===", flush=True)
                        res = g16.run_strata(fam, win, prof)
                        rec = {"stamp": begin.isoformat(timespec="seconds"),
                               "build": name, "exe": str(exe), "exe_sha1": sha1_12(exe),
                               "family": fam, "leg": "strata", "window": win, "rep": rep,
                               "seconds": round((dt.datetime.now() - begin).total_seconds(), 1),
                               "pp": res.get("pp"), "tg": res.get("tg"), "rc": res.get("rc"),
                               "fill": res.get("fill"), "error": res.get("error"),
                               "tag": "cmp-engine"}
                        if rec["rc"] != 0:
                            # Причина отказа обязана лежать в журнале: 17.11 точка отдала rc=1
                            # с error=null, и причину (токенизатор) пришлось искать по логам порта.
                            rec["diag"] = {k: res.get(k) for k in ("stderr_tail", "note", "point_raw")
                                           if res.get(k)}
                        emit(fh, rec)
                        if rec["rc"] == 0 and rec["pp"]:
                            good += 1
                        else:
                            print(f"  точка не удалась: rc={rec['rc']} "
                                  f"{str(rec.get('error') or '')[:160]}")
    summ = summarise([json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()
                      if l.strip()])
    who, line, winner = verdict(summ)
    print("\n=== СВОД ===")
    for k, v in sorted(summ.items()):
        print(f"  {k}: точек {v['n']}, pp {v['pp']}, tg {v['tg']}, sha1 {','.join(v['sha1'])}")
    print(f"вердикт: {who} :: {line}")
    report_switch(g16, winner)
    print(f"годных точек из {a.reps * 2 * len(wins) * len(fams)}: {good}")
    return 0 if summ and all(v["n"] for v in summ.values()) else 1


def report_switch(g16, winner: str) -> None:
    """Что печатать после вердикта: цена переключения только когда победитель НЕ текущая сборка.

    Ключ сравнения - путь сборки, а не её короткое имя: `sync1622` и каталог
    `sync1622-build-strata` различаются, и по имени «текущая» никогда не совпала бы с победителем,
    то есть мерка вала бы цену пересъёма на уже выбранном движке.
    """
    current = g16.STRATA_EXE.parent
    if not winner:
        print(f"текущая сборка носителя: {current.name} - менять нечего, вердикта о преимуществе нет")
        return
    if BUILDS[winner].resolve() == current.resolve():
        print(f"победитель {winner} - это и есть текущая сборка носителя ({current.name}), пересъём не нужен")
        return
    print(f"победитель {winner} НЕ текущая сборка носителя ({current.name})")
    print(switch_cost(g16))
    print(f"применить: python -X utf8 glm/scripts/set_build_dir_2026-11-16.py --strata {BUILDS[winner]}")


# ---------------------------------------------------------------- selftest
def selftest() -> int:
    checks: dict[str, bool] = {}
    keys = ["sync1622", "sync1636"]
    checks["alternation"] = (order_for(0, keys) == keys and order_for(1, keys) == list(reversed(keys))
                             and order_for(2, keys) == keys)
    tl = ('"Image Name","PID","Session","Mem"\r\n"nvcc.exe","1","","1"\r\n'
          '"nvcc.exe","2","","1"\r\n"python.exe","3","","1"\r\n"strata-q36.exe","4","","1"')
    got = parse_tasklist(tl)
    checks["tasklist_count"] = got.get("nvcc.exe") == 2 and got.get("python.exe") == 1
    checks["tasklist_no_header"] = "Image Name" not in got
    busy, live = stand_busy()
    checks["busy_probe_shape"] = (isinstance(live, list)
                                  and all(" x" in x or "не " in x for x in live))
    # Саботаж префлайта: пустой вывод, неразобранный вывод и OEM-кодировка. Ложное
    # «стенд свободен» под компилятором - это грязная сетка, то есть ровно то, из-за чего
    # вечер 16.11 уже потерял четыре записи.
    checks["empty_output_is_busy"] = busy_from_output(b"", 0)[0] is True
    checks["garbage_output_is_busy"] = busy_from_output("мусор без кавычек".encode("cp866"), 0)[0] is True
    checks["rc_nonzero_is_busy"] = busy_from_output(b"", 1)[0] is True
    oem = ('"Имя образа","PID","Сеанс","Память"\r\n"nvcc.exe","12","","1 Гб"\r\n'
           '"cmd.exe","34","","1 Гб"').encode("cp866")
    busy_oem, live_oem = busy_from_output(oem, 0)
    checks["cp866_decodes_and_detects"] = busy_oem and live_oem == ["nvcc.exe x1"]
    checks["toolchain_versus_engine"] = (
        build_is_toolchain_busy(["nvcc.exe x4", "cmake.exe x2"])
        and not build_is_toolchain_busy(["strata-q36.exe x1"]))
    rows = [{"build": "sync1622", "rc": 0, "pp": 900.0, "tg": 14.0, "exe_sha1": "aaa"},
            {"build": "sync1622", "rc": 0, "pp": 910.0, "tg": 14.4, "exe_sha1": "aaa"},
            {"build": "sync1622", "rc": 1, "pp": None, "tg": None},
            {"build": "sync1636", "rc": 0, "pp": 950.0, "tg": 14.2, "exe_sha1": "bbb"}]
    summ = summarise(rows)
    checks["median_of_two_reps"] = summ["sync1622"]["pp"] == 905.0 and summ["sync1622"]["n"] == 2
    checks["rc1_not_counted"] = summ["sync1622"]["n"] == 2
    who, line, winner = verdict(summ)
    checks["verdict_prefers_faster"] = (who.startswith("sync1636") and "Δpp" in line
                                        and winner == "sync1636")
    checks["verdict_tie_band"] = verdict({"a": {"pp": 100.0, "tg": 10.0},
                                          "b": {"pp": 100.5, "tg": 10.0}})[0].endswith("1 %")
    # Ничья и «нет пары» обязаны давать ПУСТОЙ ключ победителя: по нему печатается цена
    # переключения, и ложный ключ означал бы пересъём всей рамки без преимущества в замере.
    checks["verdict_tie_has_no_winner"] = verdict({"a": {"pp": 100.0, "tg": 10.0},
                                                   "b": {"pp": 101.0, "tg": 10.0}})[2] == ""
    checks["verdict_needs_pair"] = verdict({"a": {"pp": 1.0, "tg": 1.0}})[0] == "нет вердикта"
    checks["verdict_no_pair_has_no_winner"] = verdict({"a": {"pp": 1.0, "tg": 1.0}})[2] == ""
    # Клетки считаются по правилу носителя: повтор той же клетки не удваивает цену, а точки
    # самой мерки (tag=cmp-engine), подбора (tune) и грязный rc=1 не должны входить в пересъём.
    grid_rows = [{"family": "heretic-q4km", "leg": "strata", "window": "96k", "tag": "", "rc": 0},
                 {"family": "heretic-q4km", "leg": "strata", "window": "96k", "tag": "repeat", "rc": 0},
                 {"family": "heretic-q4km", "leg": "strata", "window": "128k", "tag": "tune", "rc": 0},
                 {"family": "kat-iq4xs", "leg": "strata", "window": "96k", "tag": "", "rc": 1},
                 {"family": "kat-iq4xs", "leg": "strata", "window": "80k", "tag": "cmp-engine", "rc": 0},
                 {"family": "kat-iq4xs", "leg": "llama", "window": "64k", "rc": 0}]
    checks["covered_cells_rule"] = (
        covered_cells(grid_rows, ("", "repeat", "retry-tokfix", "retry-llama"))
        == {("heretic-q4km", "strata", "96k"), ("kat-iq4xs", "llama", "64k")})
    checks["covered_cells_without_tags"] = covered_cells(grid_rows, ()) == set()

    class _Art:
        """Подставка носителя для цены переключения: синтетические строки вместо живого
        артефакта, чтобы контроль не зависел от того, сколько клеток снято сегодня."""
        GRID_TAGS = ("", "repeat", "retry-tokfix", "retry-llama")

        def __init__(self, rows):
            self.rows = rows

        def artifact_path(self):
            return pathlib.Path("нет-такого-файла")

        def read_records(self, path):
            return self.rows

    price = switch_cost(_Art(grid_rows))
    # Разбивка по ногам обязательна: мерка трогает только strata, и общая цифра по вечеру 16.11
    # (44 клетки, из них llama 19) завысила бы цену переключения в 1,76 раза.
    checks["price_split_by_leg"] = ("клеток рамки с мерой: 2 (llama: 1, strata: 1)" in price
                                    and "переснимать клеток strata: 1" in price)
    checks["price_of_empty_grid"] = "переснимать нечего" in switch_cost(_Art([]))
    # Префлайт: `--force` обязан разрешать замер поверх чужого движка и запрещать его под
    # компилятором. Прежняя ветка вызывала run_measure, а тот отказывал при любой занятости,
    # то есть флаг был мёртвым и замер вне очереди был невозможен.
    checks["preflight_idle_stand_runs"] = preflight_rc(False, [], True) == 0
    checks["preflight_gate_blocks_engine"] = preflight_rc(True, ["strata-q36.exe x1"], True) == 4
    checks["preflight_force_allows_engine"] = preflight_rc(True, ["strata-q36.exe x1"], False) == 0
    checks["preflight_force_never_allows_compiler"] = preflight_rc(True, ["nvcc.exe x4"], False) == 4
    # Победитель сравнивается с текущей сборкой по ПУТИ, а не по короткому имени: ключ
    # `sync1622` и каталог `sync1622-build-strata` различаются, и по имени мерка напечатала бы
    # цену пересъёма рамки даже когда движок уже выбран.
    class _Cur:
        STRATA_EXE = OLD_BUILD / "strata-q36.exe"
    buf_same = io.StringIO()
    with contextlib.redirect_stdout(buf_same):
        report_switch(_Cur(), "sync1622")
    checks["current_build_no_price"] = ("пересъём не нужен" in buf_same.getvalue()
                                        and "клеток рамки" not in buf_same.getvalue())
    buf_none = io.StringIO()
    with contextlib.redirect_stdout(buf_none):
        report_switch(_Cur(), "")
    checks["no_winner_no_price"] = ("менять нечего" in buf_none.getvalue()
                                    and "клеток рамки" not in buf_none.getvalue())
    # Профиль-перекладка обязана менять ровно два поля, а не всю конфигурацию.
    g16 = carrier()
    old = g16.make_profile("heretic-q4km", "96k")
    builds = {k: v for k, v in BUILDS.items() if (v / "strata-q36.exe").is_file()}
    if len(builds) == 2:
        p_new = cmp_profile(g16, "heretic-q4km", "96k", NEW_BUILD)
        new = json.loads(p_new.read_text(encoding="utf-8"))
        diff = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
        checks["only_paths_moved"] = diff <= {"exe", "lib_dirs", "log", "model_name", "tokenizer"}
        tok = pathlib.Path(str(new.get("tokenizer") or ""))
        checks["tokenizer_dir_complete"] = (bool(new.get("tokenizer"))
                                            and (tok / "vocab.json").is_file()
                                            and (tok / "merges.txt").is_file()
                                            and (tok / "token_type.json").is_file()
                                            and (tok / "chat_template.jinja").is_file())
        checks["window_axes_kept"] = (old["args"] == new["args"]
                                      and old["env"] == new["env"]
                                      and old["port"] == new["port"])
        p_new.unlink()
    else:
        checks["only_paths_moved"] = checks["window_axes_kept"] = True
        tok = g16.ensure_tokenizer("heretic-q4km")
        checks["tokenizer_dir_complete"] = ((tok / "vocab.json").is_file()
                                            and (tok / "chat_template.jinja").is_file())
        print("  (перекладка профиля не проверена: на диске одна сборка)")
    fails = [k for k, v in checks.items() if not v]
    if fails:
        print("selftest FAIL: " + ", ".join(fails))
        return 1
    print("selftest: ok |", " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="heretic-q4km", help="семейства через запятую")
    ap.add_argument("--windows", default="96k", help="окна клетки через запятую")
    ap.add_argument("--reps", type=int, default=2, help="повторов на пару сборок")
    ap.add_argument("--out", default=str(OUT_DEFAULT), help="журнал мерки (append-only)")
    ap.add_argument("--force", action="store_true",
                    help="поднять мерку поверх чужого движка (под компилятором всё равно отказ)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--builds", default="", metavar="ИМЯ=ПУТЬ,...",
                    help="ровно две сборки для сравнения вместо пары sync1622/sync1636")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.builds:
        global BUILDS
        pairs: dict[str, pathlib.Path] = {}
        for item in a.builds.split(","):
            name, sep, path = item.partition("=")
            name, path = name.strip(), path.strip()
            if not sep or not name or not path:
                print(f"ОТКАЗ: --builds не разобрал {item!r} - жду ИМЯ=ПУТЬ")
                return 2
            pairs[name] = pathlib.Path(path)
        if len(pairs) != 2:
            print(f"ОТКАЗ: --builds ждёт ровно две сборки, получено {len(pairs)}")
            return 2
        BUILDS = pairs
    return run_measure(a, gate=not a.force)


if __name__ == "__main__":
    sys.exit(main())
