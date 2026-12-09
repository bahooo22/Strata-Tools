"""Поток `run_ladder` носителя grid16 без GPU: подставной прогон ступеней и разбор вердиктов.

    python ladder_flow_test_2026-11-16.py            # тест; rc=0 - поток годен, rc=1 - находка

Зачем: очередь 2 доходит до стадии лесенки через несколько часов GPU, и NameError или перепутанный
аргумент внутри `run_ladder` стоили бы вечером этих часов. Живой прогон здесь заменить нечем, но
сам код цикла (базовая ступень, плотность промпта, относительный порог заполнения, фиксация
максимума) проверяется с заглушками на `run_strata`/`preflight_point`/`fix_max_profile`.

Семь случаев: годная серия (останов на первой непригодной ступени, максимум = предыдущая),
обрезка промпта (санитарный порог), негодная базовая ступень (отдельная сигнатура в выводе),
разреженная ступень при годном pp, пустая опора порога (в артефакте нет меры рамки), готовая
базовая ступень из артефакта (не переснимается) и отмена переиспользования `--rerun-basis`.
Восьмой случай - базовая ступень из грязного окна компиляции: она не имеет права стать опорой
сравнения.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import pathlib
import sys

CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
                       r"\grid16_run_2026-11-16.py")
spec = importlib.util.spec_from_file_location("grid16", CARRIER)
g = importlib.util.module_from_spec(spec)
sys.modules["grid16"] = g
spec.loader.exec_module(g)

CALLS: list[dict] = []
FIXED: list[tuple[str, str]] = []
EMITS: list[dict] = []
SCRATCH = pathlib.Path(r"E:\tmp\ladder_flow_test")


def make_namespace(limit: int, rerun_basis: bool = False) -> argparse.Namespace:
    return argparse.Namespace(families="kat-iq4xs", ladder_start="160k", ladder_step=10240,
                              ladder_limit=limit, reps=1, min_pp=200.0, min_tg=10.0,
                              max_hot_minutes=15.0, max_minutes=0.0, keep_going=False, tag="",
                              rerun_basis=rerun_basis)


def install_stubs(points: dict[str, dict],
                  baseline: tuple[float, float] | None = (927.0, 14.8),
                  extra_rows: list[dict] | None = None) -> None:
    """Заглушки носителя: `points` - чем ответить на каждое окно (win -> поля записи).

    `emit` и `SESSION` подменяются обязательно: иначе тестовые записи попали бы в настоящий
    артефакт мер grid16-2026-11-16.jsonl, а он append-only и по нему считается покрытие.

    `baseline` пишется в артефакт ПЕСОЧНИЦЫ: относительный порог годности носитель берёт из
    `frame_baseline`, а тот читает артефакт текущей сессии. Без точки рамки `run_ladder`
    отвечал «относительный порог годности неоткуда взять» на всех случаях - тест краснел из-за
    пустого фикстура, а не из-за потока (замер 16.11, 16:49).
    """
    CALLS.clear()
    FIXED.clear()
    EMITS.clear()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    g.SESSION = SCRATCH
    lines = [] if baseline is None else [
        {"leg": "strata", "family": "kat-iq4xs", "window": "160k", "rc": 0,
         "pp": baseline[0], "tg": baseline[1], "tag": "", "stamp": "2026-11-16T12:00:00"}]
    lines += extra_rows or []
    g.artifact_path().write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in lines), encoding="utf-8")
    g.emit = lambda fh, rec, tag, rep=0: EMITS.append(
        {"win": rec.get("window"), "tag": tag, "chars": rec.get("chars"),
         "rung": rec.get("rung")})
    g.preflight_point = lambda fam, win, leg: ""
    g.write_profile = lambda fam, win, att, sup, res, suffix="": pathlib.Path(r"E:\tmp\_stub.json")
    g.best_params = lambda fam, leg: {}
    g.extend_master = lambda need, *a, **k: (need, "extended")
    g.master_len = lambda *a, **k: 0
    g.restore_master = lambda *a, **k: True
    g.fix_max_profile = lambda fam, win, params: FIXED.append((fam, win)) or pathlib.Path(
        rf"E:\tmp\_max-{win}.json")

    def fake_run_strata(fam, win, profile, fuse_s=0.0, chars=None):
        CALLS.append({"fam": fam, "win": win, "fuse_s": fuse_s, "chars": chars})
        rec = {"leg": "strata", "family": fam, "window": win, "rc": 0,
               "prefill_ms": 60000.0, "gen_ms": 60000.0}
        rec.update(points[win])
        return rec

    g.run_strata = fake_run_strata


def run_case(points: dict[str, dict], limit: int = 3,
             baseline: tuple[float, float] | None = (927.0, 14.8),
             extra_rows: list[dict] | None = None, rerun_basis: bool = False) -> tuple[int, str]:
    install_stubs(points, baseline, extra_rows)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = g.run_ladder(make_namespace(limit, rerun_basis))
    return rc, buf.getvalue()


def selftest() -> int:
    fails: list[str] = []
    dens = g.CHARS["64k"] / g.CTX["64k"]

    # Случай 1: серия годна до ступени, где pp падает ниже порога. Проверям, что базовая ступень
    # реально снимается (её раньше не было), что все ступени идут одной плотностью и что максимум
    # фиксируется предыдущей годной ступенью.
    rc, out = run_case({"160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90},
                        "170k": {"pp": 800.0, "tg": 13.0, "fill": 0.88},
                        "180k": {"pp": 700.0, "tg": 12.0, "fill": 0.87},
                        "190k": {"pp": 150.0, "tg": 11.0, "fill": 0.86}})
    if [c["win"] for c in CALLS] != ["160k", "170k", "180k", "190k"]:
        fails.append(f"ступени сняты не так: {[c['win'] for c in CALLS]}")
    if any(c["chars"] != g.ladder_chars(c["win"]) for c in CALLS):
        fails.append("ступени мерились не своей плотностью промпта")
    if CALLS and abs(CALLS[0]["chars"] / g.ctx_of("160k") - dens) > 0.01:
        fails.append(f"базовая ступень не на плотности рамки: {CALLS[0]['chars']}")
    if not ("160k" in out and "базовая ступень" in out.splitlines()[0]):
        fails.append("заголовок серии не называет базовую ступень")
    if FIXED != [("kat-iq4xs", "180k")]:
        fails.append(f"максимум зафиксирован не тем: {FIXED}")
    if "новый максимум 180k" not in out:
        fails.append("годная ступень не названа новым максимумом: "
                     + out.replace("\n", " | ")[-200:])
    if rc != 2:
        fails.append(f"rc серии с непригодной ступенью = {rc}, ждали 2")
    # Смысл правки: заполнение базы 0.90 ниже прежнего абсолютного порога 0.95, и всё же серия
    # дошла до четвёртой ступени. Если базовая ступень снова обрывает серию - калибровка не работает.
    if len(CALLS) != 4 or g.FILL_TOL * 0.90 > 0.95:
        fails.append(f"базовое заполнение 0.90 снова обрывает серию: снято {len(CALLS)} ступеней")
    if [e["rung"] for e in EMITS] != ["basis", "step", "step", "step"]:
        fails.append(f"базовая ступень не помечена в записях: {[e['rung'] for e in EMITS]}")
    if {e["tag"] for e in EMITS} != {"ladder"}:
        fails.append(f"записи серии без метки ladder: {sorted({e['tag'] for e in EMITS})}")

    # Случай 2: заполнение ступени упало ниже санитарного - серия встаёт, а максимумом остаётся
    # базовая ступень: она сама годна, и зафиксировать её профилем честно, но подписывать
    # «новый максимум» нельзя.
    rc, out = run_case({"160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90},
                        "170k": {"pp": 850.0, "tg": 13.0, "fill": 0.50}})
    if "санитарного" not in out:
        fails.append("обрезка промпта не названа причиной: " + out.replace("\n", " | ")[:200])
    if FIXED != [("kat-iq4xs", "160k")]:
        fails.append(f"при обрезке промпта зафиксирован не базовый максимум: {FIXED}")
    if "прежний максимум" not in out or "новый максимум" in out:
        fails.append("базовый максимум подписан как новый: " + out.replace("\n", " | ")[-200:])
    if rc != 2:
        fails.append(f"rc серии с обрезкой = {rc}, ждали 2")

    # Случай 3: негодна сама базовая ступень - вывод обязан сказать именно это, а не «ступень
    # над 160k не прошла - максимум остаётся 160k».
    rc, out = run_case({"160k": {"pp": 120.0, "tg": 14.0, "fill": 0.90}})
    if len(CALLS) != 1:
        fails.append(f"после негодной базы снято {len(CALLS)} ступеней, ждали 0")
    if "сама не годна" not in out:
        fails.append("негодная база не отличиема в выводе: " + out.replace("\n", " | ")[:200])
    if FIXED:
        fails.append(f"при негодной базе максимум зафиксирован: {FIXED}")
    if rc != 2:
        fails.append(f"rc серии с негодной базой = {rc}, ждали 2")

    # Случай 4 (саботаж относительного гейта): ступень на 3 % разреженнее базы - не годна,
    # хотя pp остаётся высоким.
    rc, out = run_case({"160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90},
                        "170k": {"pp": 890.0, "tg": 14.0, "fill": 0.85}})
    if "базовой ступени" not in out:
        fails.append("разреженная ступень прошла гейт: " + out.replace("\n", " | ")[:200])

    # Случай 5 (саботаж опоры): меры рамки в артефакте нет - лесенка обязана встать с честной
    # причиной и rc=2, а не снять ступень на пороге «из воздуха» (тот же класс отказа, что
    # ловит ladder_baseline_check_2026-11-16.py на боевом артефакте).
    rc, out = run_case({"160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90}}, baseline=None)
    if "неоткуда взять" not in out:
        fails.append("пустая опора порога не названа причиной: " + out.replace("\n", " | ")[:200])
    if CALLS:
        fails.append(f"лесенка без опоры сняла {len(CALLS)} ступеней, ждали 0")
    if rc != 2:
        fails.append(f"rc серии без опоры = {rc}, ждали 2")

    # Случай 6: базовая ступень уже снята этой же лесенкой при той же плотности - переснимать её
    # значит потратить ~12 мин GPU на то же самое (прямой запрет плана). Случай 7: флаг
    # `--rerun-basis` обязан эту экономику отменять.
    basis_row = {"leg": "strata", "family": "kat-iq4xs", "window": "160k", "rc": 0,
                 "tag": "ladder", "chars": g.ladder_chars("160k"), "pp": 900.0, "tg": 14.0,
                 "fill": 0.90, "prefill_ms": 60000.0, "gen_ms": 60000.0,
                 "stamp": "2026-11-16T12:00:00"}
    steps = {"170k": {"pp": 800.0, "tg": 13.0, "fill": 0.88},
             "180k": {"pp": 700.0, "tg": 12.0, "fill": 0.87},
             "190k": {"pp": 150.0, "tg": 11.0, "fill": 0.86}}
    rc, out = run_case(steps, extra_rows=[basis_row])
    if "НЕ переснимается" not in out:
        fails.append("готовая базовая ступень переснимается: " + out.replace("\n", " | ")[:240])
    if [c["win"] for c in CALLS] != ["170k", "180k", "190k"]:
        fails.append(f"после готовой базы сняты не те ступени: {[c['win'] for c in CALLS]}")
    if FIXED != [("kat-iq4xs", "180k")]:
        fails.append(f"на готовой базе максимум зафиксирован не тем: {FIXED}")
    rc, out = run_case({**steps, "160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90}},
                       extra_rows=[basis_row], rerun_basis=True)
    if "НЕ переснимается" in out:
        fails.append("--rerun-basis не отменил переиспользование базы")
    if not CALLS or CALLS[0]["win"] != "160k":
        fails.append(f"--rerun-basis не снял базу заново: {[c['win'] for c in CALLS]}")

    # Случай 8: базовая ступень лежит в артефакте, но начата внутри окна компиляции. Переиспользовать
    # её нельзя: замер 16.11 на heretic-q4km 160k дал 879,8 pp / 9,2 tg под компилятором против
    # 916,8 / 14,3 чистыми, то есть база сравнения была бы занижена на 37 pp (4 %) и 5,1 tg, и
    # лесенка объявила бы годными ступени, которые годными не были.
    dirty_basis = dict(basis_row, stamp="2026-11-16T14:58:00", pp=879.8, tg=9.2, fill=0.86)
    install_stubs({**steps, "160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90}},
                  extra_rows=[dirty_basis])
    if g.ladder_basis_from_artifact("kat-iq4xs", "160k", g.ladder_chars("160k")) is not None:
        fails.append("грязная базовая ступень вернулась из артефакта как годная база")
    rc, out = run_case({**steps, "160k": {"pp": 900.0, "tg": 14.0, "fill": 0.90}},
                       extra_rows=[dirty_basis])
    if "НЕ переснимается" in out:
        fails.append("лесенка переиспользовала базовую ступень из грязного окна: "
                     + out.replace("\n", " | ")[:240])
    if [c["win"] for c in CALLS] != ["160k", "170k", "180k", "190k"]:
        fails.append(f"при грязной базе сняты не все ступени: {[c['win'] for c in CALLS]}")
    if FIXED != [("kat-iq4xs", "180k")]:
        fails.append(f"при грязной базе максимум зафиксирован не тем: {FIXED}")

    print("поток лесенки:", "ok" if not fails else "FAIL",
          f"| случаев 8, вызовов run_strata {len(CALLS)}, фиксаций {len(FIXED)}")
    for f in fails:
        print("  -", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    # Флаг - ради гейта носителя (gate_carrier_...ps1 -Target <этот файл> гоняет py_compile и
    # --selftest одним прогоном); без флага поведение то же.
    raise SystemExit(selftest())
