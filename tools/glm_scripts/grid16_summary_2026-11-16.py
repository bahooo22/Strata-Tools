"""Свод пяти колонок плана ocean-cave-trout: старое окно, новое окно, улучшения,
правильность, точность кода - собранные ИСКЛЮЧИТЕЛЬНО из фактических артефактов вечера.

Три источника, три вида артефактов:
  1. `grid16-2026-11-16.jsonl` - pp/tg/летние поля точек сетки, подбора и лесенки;
  2. `E:\\tmp\\grid16\\grid16-<fam>-maxwin.json` - зафиксированный лесенкой новый максимум
     (критерий приёмки шага 4: окно воспроизводимо прогоном, а не числом из отчёта);
  3. `E:\\tmp\\needle-*.jsonl` и `code-{exec,probe}-*.jsonl` - иглы правильности и кодовые меры.

Ни одного числа, которого нет в источниках: отсутствующая мера печатается словами
(«нет меры», «нет фиксации лесенкой», «не coder»), а не нулём и не оценкой.

Запуск:  python -X utf8 glm/scripts/grid16_summary_2026-11-16.py [--md ФАЙЛ] [--json]
         python -X utf8 glm/scripts/grid16_summary_2026-11-16.py --selftest
Коды:    0 - таблица собрана (часть клеток может не иметь меры - это видно в строках),
         2 - артефакт мер не читается, то есть проверка не состоялась.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import re
import sys

SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
# Носитель пишет артефакт по дате прогона (artifact_path), поэтому свод одного дня был бы
# слеп ко всей съёмке следующего: 17.11 рамка на обновлённом движке легла в grid16-2026-11-17.
ART_GLOB = "*_session/grid16-2026-11-1*.jsonl"
PROF_DIR = pathlib.Path(r"E:\tmp\grid16")
NEEDLE_DIR = pathlib.Path(r"E:\tmp")
NEEDLE_GLOB = "needle-*.jsonl"
FAMS = ["heretic-q4km", "heretic-q5km", "kat-iq4xs", "huihui-q5km", "kat-q5km"]
CODER = {"huihui-q5km", "kat-q5km", "kat-iq4xs"}
LEGS = ["strata", "llama"]
OLD_MAX = "160k"           # решение пользователя: «старое максимальное окно» = верх рамки 16.11
CFG_RE = re.compile(r"grid16-(?P<fam>.+?)-(?P<win>\d+k|maxwin)(?:-L\d+k)?\.json$")

CARRIER = pathlib.Path(__file__).resolve().parent / "grid16_run_2026-11-16.py"
_carrier = None


def carrier():
    """Окно компиляции и набор «сеточных» меток берём у носителя, а не переписываем у себя.

    Две копии одного правила дают два разных свода на один вечер: сводка отдала `-2,3 %` на
    двух лестничных точках 14:58 и 15:04, которые носитель уже отсеял как грязные.
    """
    global _carrier
    if _carrier is None:
        spec = importlib.util.spec_from_file_location("grid16_carrier_for_summary", CARRIER)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"носитель не загружается: {CARRIER}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _carrier = mod
    return _carrier


def split_dirty(rows: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Чистые, грязные (начаты внутри окна компиляции) и «под сомнением» (пересекли границу)."""
    g16 = carrier()
    dirty = [r for r in rows if g16.is_dirty(r)]
    clean = [r for r in rows if not g16.is_dirty(r)]
    return clean, dirty, [r for r in clean if g16.is_suspect(r)]


def median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def read_jsonl(path: pathlib.Path) -> tuple[list[dict], int]:
    """Записи файла построчно; неразобранная строка не роняет меру, но считается и печатается."""
    if not path.is_file():
        return [], 0
    rows, bad = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(rec, dict):
            rows.append(rec)
        else:
            bad += 1
    return rows, bad


def cell(rows: list[dict], fam: str, leg: str, win: str, tag: str = "") -> dict | None:
    """Медиана повторов по всем записям ключа с rc=0 (tag="" - любая метка).

    Грязные точки (снятые под компилятором) отсекаются здесь, а не в вызывающем коде: и
    «старое окно», и «новое окно» идут через эту функцию, поэтому одна граница действует
    одинаково на обе колонки и на ступень лесенки.
    """
    clean, _, _ = split_dirty(rows)
    ok = [r for r in clean
          if str(r.get("family")) == fam and str(r.get("leg")) == leg
          and str(r.get("window")) == win and r.get("rc") == 0
          and (not tag or str(r.get("tag")) == tag)]
    # Правило сборки живёт У НОСИТЕЛЯ: медиана клетки берёт точки последней сборки, иначе
    # перепиннинг на новый движок в середине вечера усреднил бы числа двух сборок молча.
    # Своя копия правила здесь показала бы в своде одно, а в лесенке - другое.
    ok = carrier().keep_current_build(ok)
    # Годность llama-ноги - тоже правило носителя (llama_sane_rows): нога держит веса в RAM,
    # и при нехватке страниц вместо скорости получается диск. Без этого правила свод 12:15
    # показал 65.7 pp у heretic-q5km/llama 160k как скорость модели при 849.6 pp Страты.
    evicted: list[dict] = []
    if leg == "llama" and ok:
        sane = carrier().llama_sane_rows(ok, rows, fam, win)
        kept = {id(r) for r in sane}
        dropped = [r for r in ok if id(r) not in kept]
        if dropped:
            base = carrier().grid_medians(rows, fam, win, "strata") or {}
            evicted = [{"pp": r.get("pp"), "tg": r.get("tg"), "stamp": r.get("stamp"),
                        "build": carrier().build_of(r), "base_pp": base.get("pp")}
                       for r in dropped]
        ok = sane
    if not ok and not evicted:
        return None
    pp = median([float(r["pp"]) for r in ok if r.get("pp") is not None])
    tg = median([float(r["tg"]) for r in ok if r.get("tg") is not None])
    return {"pp": pp, "tg": tg, "n": len(ok),
            "builds": sorted({carrier().build_of(r) for r in ok}),
            "evicted": evicted,
            "tags": sorted({str(r.get("tag") or "без метки") for r in ok})}


def grid_cell(rows: list[dict], fam: str, leg: str, win: str) -> dict | None:
    """Мера рамки: только точки самой сетки, без подбора и лесенки.

    Точки подбора (``tag=tune``) и лесенки (``tag=ladder``) сняты на других осях и в другом окне;
    если они попадают в колонку «старое окно», медиана врёт - замер 14:34, когда два tune-прогона
    heretic-q4km 160k дали 913.5 / 14.1 x4 вместо мер рамки 912.2 / 14.4 x2.
    """
    GRID_TAGS = tuple(carrier().GRID_TAGS)
    return cell([r for r in rows if str(r.get("tag") or "") in GRID_TAGS], fam, leg, win)


def maxwin_verdict(prof: dict, cur: str, name: str) -> tuple[str, str]:
    """Окно из профиля годится, только если профиль снят на текущей сборке.

    Профиль переживает перепиннинг, а ступень лесенки в своде берётся keep_current_build:
    без сверки колонка «новое окно» назвала бы окно, под которым нет ни одной меры текущей
    сборки. Профиль без штампа (снятый до правки носителя) не отбрасывается, но помечается.
    """
    win = prof.get("max_window")
    if not win:
        return OLD_MAX, f"в {name} нет max_window"
    stamp = str(prof.get("build") or "")
    if stamp and stamp != cur:
        return OLD_MAX, f"{name} снят на {stamp}, текущая {cur}"
    return str(win), f"профиль {name}" + ("" if stamp else " (без штампа сборки)")


def maxwin_of(fam: str) -> tuple[str, str]:
    """Новый максимум семейства: из профиля, который зафиксировала лесенка.

    Профиль обязателен: без него «новое окно» было бы числом из отчёта, а не воспроизводимой
    точкой, поэтому возвращаем OLD_MAX с явной пометкой источника.
    """
    p = PROF_DIR / f"grid16-{fam}-maxwin.json"
    if not p.is_file():
        return OLD_MAX, "нет фиксации лесенкой"
    try:
        prof = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return OLD_MAX, f"профиль {p.name} не разобран"
    return maxwin_verdict(prof, carrier().build_tag("strata"), p.name)


def current_engine_rows(rows: list[dict], leg: str = "strata") -> list[dict]:
    """Меры правильности и кода, снятые на ТЕКУЩЕМ движке ноги.

    Клетка сетки берёт «последнюю названную сборку» (keep_current_build): её артефакт
    append-only, порядок записей хронологический. Иглы и код лежат в НЕСКОЛЬКИХ файлах,
    которые читаются по имени, - там последняя названная сборка могла бы оказаться прежней.
    Истина поэтому у носителя путей (build_tag). Записи без штампа принимаются, только если
    штампованных нет: съёмка до правки needle_run иначе исчезла бы из свода молча.
    """
    g16 = carrier()
    stamped = [r for r in rows if g16.build_of(r)]
    if not stamped:
        return rows
    cur = g16.build_tag(leg)
    return [r for r in stamped if g16.build_of(r) == cur]


def needle_cell(r: dict) -> tuple[str, str] | None:
    """Пара (семейство, окно) записи иглы: окно - из поля меры, имя cfg - только запасной путь.

    Очередь игл подставляет профиль maxwin, чьё имя окна не несёт вовсе, а профиль ступени
    несёт два окна сразу. Поэтому первично поле `window` (needle_run пишет его из
    --max-context профиля на момент съёмки); имя профиля разбирается только для старых записей
    без поля. Запись с cfg=maxwin и без поля окна не относится ни к одной клетке - молча
    подставлять ей окно нельзя, это и был дефект потерянных игл (замер 17.11 12:35).
    """
    m = CFG_RE.search(str(r.get("cfg") or ""))
    if not m:
        return None
    win = str(r.get("window") or "") or m.group("win")
    if win == "maxwin":
        return None
    return m.group("fam"), win


def needles_of(fam: str, win: str) -> dict | None:
    """Иглы правильности по записям, чей cfg относится к семейству и окну.

    Валидна запись без `error`; `hit_full` и `hit_number` считаются раздельно - это разные
    утверждения (дословный код против числа в нём).
    """
    hits: dict[str, list[dict]] = {}
    for path in sorted(NEEDLE_DIR.glob(NEEDLE_GLOB)):
        rows, _ = read_jsonl(path)
        clean, _, _ = split_dirty(rows)
        for r in clean:
            if needle_cell(r) != (fam, win):
                continue
            hits.setdefault(str(path.name), []).append(r)
    recs = [r for inner in hits.values() for r in inner]
    # Игла штамдует сборку профиля (needle_run.build_stamp): после перепиннинга игла прежнего
    # движка не имеет права лечь в колонку нового максимума. Правило одно на сетку и на свод.
    recs = current_engine_rows(recs)
    if not recs:
        return None
    valid = [r for r in recs if not r.get("error")]
    return {"full": (sum(1 for r in valid if r.get("hit_full")), len(valid)),
            "number": (sum(1 for r in valid if r.get("hit_number")), len(valid)),
            "files": sorted(hits), "taken": len(recs)}


def code_of(fam: str, win: str, leg: str = "strata") -> dict | None:
    """Кодовые меры трёх coder-моделей: доля пройденных автотестов и близость к fp32.

    Дни все: носитель кода пишет журнал по дате прогона (out_path), и чтение каталога 16.11
    было бы слепо к съёмке 17.11 - файл code-probe-2026-11-17.jsonl уже существует.
    Нога различается: run_mode_llama пишет leg=llama, и без фильтра колонка Страты показала бы
    меру llama-ноги. exec агрегируется по всем задачам текущего движка (одна задача из трёх -
    не точность семейства), близость берётся последней по ts мерой, а не последней по имени файла.
    """
    out = {"exec": None, "probe": None}
    for kind, key in (("exec", "pass_rate"), ("probe", "matcher_ratio")):
        rows: list[dict] = []
        for path in sorted(GLM.glob(f"*_session/code-{kind}-*.jsonl")):
            got, _ = read_jsonl(path)
            clean, _, _ = split_dirty(got)
            rows += clean
        ok = [r for r in rows if str(r.get("family")) == fam and str(r.get("window")) == win
              and str(r.get("leg") or "strata") == leg
              and r.get("rc") == 0 and r.get(key) is not None]
        ok = current_engine_rows(ok, leg)
        if not ok:
            continue
        if kind == "exec":
            passed = sum(int(r.get("passed") or 0) for r in ok)
            tests = sum(int(r.get("tests") or 0) for r in ok)
            out[kind] = {key: (passed / tests) if tests else None, "passed": passed,
                         "tests": tests, "tasks": len(ok), "tag": ok[-1].get("tag")}
        else:
            last = max(enumerate(ok), key=lambda p: (str(p[1].get("ts") or ""), p[0]))[1]
            out[kind] = {key: last[key], "passed": last.get("passed"),
                         "tests": last.get("tests"), "tag": last.get("tag")}
    if out["exec"] is None and out["probe"] is None:
        return None
    return out


def build_rows(art: list[dict]) -> list[dict]:
    rows = []
    for fam in FAMS:
        new_win, src = maxwin_of(fam)
        for leg in LEGS:
            old = grid_cell(art, fam, leg, OLD_MAX)
            step = cell(art, fam, "strata", new_win, tag="ladder") if leg == "strata" else None
            d_pp = d_tg = pct = None
            verdict = "лесенка снимается только на Страта-ноге" if leg == "llama" else src
            if old and step and step["pp"] and step["tg"]:
                d_pp = round(step["pp"] - old["pp"], 1)
                d_tg = round(step["tg"] - old["tg"], 1)
                pct = round(100.0 * (step["pp"] - old["pp"]) / old["pp"], 1) if old["pp"] else None
                if new_win == OLD_MAX:
                    verdict = "прежний максимум"
            elif leg == "strata" and src.startswith(("профиль", "в ")):
                verdict = "нет меры лесенки в артефакте"
            rows.append({
                "family": fam, "leg": leg, "old_window": OLD_MAX,
                "old_pp": old["pp"] if old else None, "old_tg": old["tg"] if old else None,
                "old_n": old["n"] if old else 0,
                "old_evicted": (old or {}).get("evicted") or [],
                "builds": sorted({b for c in (old, step) if c for b in c["builds"]}),
                "new_window": new_win if leg == "strata" else None, "new_src": verdict,
                "new_pp": step["pp"] if step else None, "new_tg": step["tg"] if step else None,
                "d_pp": d_pp, "d_tg": d_tg, "d_pp_pct": pct,
                "needle": needles_of(fam, new_win) if leg == "strata" else None,
                "code": code_of(fam, new_win) if (fam in CODER and leg == "strata") else None,
                "coder": fam in CODER,
            })
    return rows


def fmt(v, nd=1) -> str:
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def render(rows: list[dict], art_records: int, bad: int,
           matrix: dict[tuple[str, str], dict] | None = None) -> str:
    head = ("семейство/нога | старое окно pp/tg | новое окно (источник) | pp/tg нового | "
            "Δpp | Δtg | Δpp % | иглы full/number | код pass/близость | сборка")
    cols = head.count("|") + 1
    out = [f"Сводка собрана из {art_records} чистых записей артефакта"
           + (f", неразобранных строк: {bad}" if bad else "")
           + f". Старое окно - {OLD_MAX} (верх рамки 16.11).", "",
           f"| {head} |", "|" + "|".join([" --- "] * cols) + "|"]
    for r in rows:
        old = f"{fmt(r['old_pp'])} / {fmt(r['old_tg'])} x{r['old_n']}" if r["old_pp"] else "нет меры"
        new = (f"{r['new_window']} ({r['new_src']})" if r["new_window"] else r["new_src"])
        newm = f"{fmt(r['new_pp'])} / {fmt(r['new_tg'])}" if r["new_pp"] else "нет меры"
        nd = r["needle"]
        needle = f"{nd['full'][0]}/{nd['full'][1]} ; {nd['number'][0]}/{nd['number'][1]}" if nd else "нет меры"
        if not r["coder"]:
            code = "не coder (перечень пользователя)"
        elif r["code"]:
            e, p = r["code"]["exec"], r["code"]["probe"]
            code = " ; ".join(x for x in (
                f"pass {e['pass_rate']:.2f} ({e['passed']}/{e['tests']})"
                if e and e.get("pass_rate") is not None else None,
                f"близость {p['matcher_ratio']:.3f}" if p else None) if x)
        else:
            code = "нет меры"
        # Метка сборки - в строке, а не только в шапке: шаг 6 плана требует её рядом с ногой.
        # Пустой штамп называется словами, иначе колонка соврала бы про provenance меры.
        stamps = " / ".join(b or "без штампа" for b in r["builds"]) or "нет меры"
        out.append(f"| {r['family']}/{r['leg']} | {old} | {new} | {newm} | {fmt(r['d_pp'])} | "
                   f"{fmt(r['d_tg'])} | {fmt(r['d_pp_pct'])} | {needle} | {code} | {stamps} |")
    ev = [(r["family"], r["leg"], r["old_window"], e)
          for r in rows for e in (r.get("old_evicted") or [])]
    if ev:
        out += ["", "### Вытеснение страниц: точки llama-ноги ниже правила носителя",
                "", "В медиану не входят (это диск, а не скорость модели); клетка названа замеренной,",
                "а не пустой - причина отсева видна по каждой точке.", ""]
        for fam, leg, win, e in ev:
            ratio = (e["pp"] / e["base_pp"]) if e.get("pp") and e.get("base_pp") else None
            out.append(f"- {fam}/{leg} {win}: pp {fmt(e['pp'])} / tg {fmt(e['tg'])} "
                       f"при Страте {fmt(e['base_pp'])} pp"
                       + (f" (отношение {ratio:.2f})" if ratio is not None else " (без опоры Страты)")
                       + f", штамп {e.get('stamp') or 'нет'}, сборка {e.get('build') or 'без штампа'}")
    if matrix is not None:
        out += ["", render_matrix(matrix)]
    return "\n".join(out)


def needle_matrix(needle_dir: pathlib.Path = NEEDLE_DIR) -> dict[tuple[str, str], dict]:
    """Все снятые иглы по паре (семейство, окно) - независимо от того, какое окно максимум.

    Иглы снимаются на нескольких окнах (шаг 1 берёт 64k/96k/128k/160k), а первая таблица
    показывает только новое максимум-окно; без матрицы снятые меры остались бы вне свода.
    """
    out: dict[tuple[str, str], dict] = {}
    for path in sorted(needle_dir.glob(NEEDLE_GLOB)):
        rows, _ = read_jsonl(path)
        clean, _, _ = split_dirty(rows)
        for r in clean:
            key = needle_cell(r)
            if key is None or key[0] not in FAMS:
                continue
            rec = out.setdefault(key, {"full": [0, 0], "number": [0, 0], "files": set()})
            rec["files"].add(path.name)
            if r.get("error"):
                continue
            rec["full"][1] += 1
            rec["number"][1] += 1
            rec["full"][0] += 1 if r.get("hit_full") else 0
            rec["number"][0] += 1 if r.get("hit_number") else 0
    return out


def render_matrix(matrix: dict[tuple[str, str], dict]) -> str:
    """Окна в матрице: рамка вечера плюс всё, что реально снято (ступени лесенки вне рамки)."""
    have = {w for (_, w), rec in matrix.items() if rec["full"][1]}
    wins = [w for w in ("64k", "96k", "128k", "160k") if w in have] or ["64k", "96k", "128k", "160k"]
    wins += sorted(w for w in have if w not in wins)
    head = "семейство | " + " | ".join(f"иглы full/number {w}" for w in wins)
    out = ["", "### Иглы по всем снятым окнам", "", f"| {head} |",
           "|" + "|".join([" --- "] * (len(wins) + 1)) + "|"]
    for fam in FAMS:
        cells = []
        for w in wins:
            rec = matrix.get((fam, w))
            if not rec or not rec["full"][1]:
                cells.append("нет меры")
            else:
                cells.append(f"{rec['full'][0]}/{rec['full'][1]} ; {rec['number'][0]}/{rec['number'][1]}")
        out.append(f"| {fam} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def selftest() -> int:
    global GLM, SESS, NEEDLE_DIR
    art = [
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0, "pp": 900.0, "tg": 14.0},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0, "pp": 920.0, "tg": 15.0},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 1, "pp": 1.0, "tg": 1.0},
        {"family": "huihui-q5km", "leg": "llama", "window": "160k", "rc": 0, "pp": 400.0, "tg": 12.0},
        {"family": "kat-iq4xs", "leg": "strata", "window": "170k", "rc": 0, "pp": 950.0, "tg": 13.0,
         "tag": "ladder"},
    ]
    checks: dict[str, bool] = {}
    c = cell(art, "heretic-q4km", "strata", "160k")
    checks["median_two_reps"] = c is not None and c["pp"] == 910.0 and c["n"] == 2
    checks["rc1_ignored"] = c is not None and c["pp"] != 1.0
    checks["missing_cell"] = cell(art, "kat-q5km", "llama", "64k") is None
    checks["tag_filter"] = cell(art, "heretic-q4km", "strata", "160k", tag="ladder") is None
    m = CFG_RE.search(r"E:\tmp\grid16\grid16-heretic-q4km-160k.json")
    checks["cfg_parse"] = bool(m) and m.group("fam") == "heretic-q4km" and m.group("win") == "160k"
    m2 = CFG_RE.search(r"E:\tmp\grid16\grid16-kat-iq4xs-170k-L170k.json")
    checks["cfg_parse_ladder_suffix"] = bool(m2) and m2.group("win") == "170k"
    # Без профиля максимум обязан остаться старым и быть помеченным - иначе таблица соврёт
    # про «новое окно» со ссылкой на не существующую воспроизводимую точку.
    fam_probe = "__нет-такого-семейства__"
    win, src = maxwin_of(fam_probe)
    checks["maxwin_without_profile"] = win == OLD_MAX and src == "нет фиксации лесенкой"
    # Профиль максимума с чужой сборки не имеет права называть «новое окно»: ступень лесенки
    # в колонке pp/tg берётся keep_current_build, и под таким окном не было бы ни одной меры.
    cur_build = carrier().build_tag("strata")
    foreign = "__чужая-сборка__"
    w_cur, s_cur = maxwin_verdict({"max_window": "170k", "build": cur_build}, cur_build, "p.json")
    w_old, s_old = maxwin_verdict({"max_window": "170k", "build": foreign}, cur_build, "p.json")
    w_nost, s_nost = maxwin_verdict({"max_window": "170k"}, cur_build, "p.json")
    checks["maxwin_current_build_accepted"] = w_cur == "170k" and s_cur == "профиль p.json"
    checks["maxwin_foreign_build_rejected"] = w_old == OLD_MAX and foreign in s_old
    checks["maxwin_without_stamp_is_marked"] = w_nost == "170k" and "без штампа сборки" in s_nost
    rows = build_rows(art)
    by = {(r["family"], r["leg"]): r for r in rows}
    checks["llama_has_no_ladder"] = by[("huihui-q5km", "llama")]["new_window"] is None
    checks["coder_flag"] = by[("heretic-q4km", "strata")]["coder"] is False \
        and by[("kat-q5km", "strata")]["coder"] is True
    text = render(rows, len(art), 0)
    checks["render_mentions_not_coder"] = "не coder (перечень пользователя)" in text
    checks["render_no_invented_zero"] = "| 0.0 / 0.0" not in text
    # Колонка «старое окно» не вбирает точки подбора и лесенки: к двум мерам рамки добавлены
    # два tune-прогона и одна лесенка - медиана обязана остаться 910.0 и x2, а не уехать на x5.
    art_mix = art + [
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 10.0, "tg": 1.0, "tag": "tune"},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 12.0, "tg": 1.0, "tag": "tune"},
        {"family": "heretic-q4km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 14.0, "tg": 1.0, "tag": "ladder"},
    ]
    g = grid_cell(art_mix, "heretic-q4km", "strata", "160k")
    checks["grid_excludes_tune_ladder"] = g is not None and g["pp"] == 910.0 and g["n"] == 2
    # Не-пустота контроля выше: те же записи проходят остальные фильтры, иначе «исключили»
    # было бы верно и при пустом добавленном списке.
    checks["grid_mix_all_five_valid"] = \
        (cell(art_mix, "heretic-q4km", "strata", "160k") or {"n": 0})["n"] == 5
    checks["grid_tune_still_reachable"] = \
        (cell(art_mix, "heretic-q4km", "strata", "160k", tag="tune") or {"pp": None})["pp"] == 11.0
    # Саботаж: файл с битыми строками не должен притворяться пустым - неразобранные считаются.
    tmp = pathlib.Path(r"E:\tmp\summary_selftest_broken.jsonl")
    tmp.write_text('{"a": 1}\nне json\n{"b": 2}\n', encoding="utf-8")
    rows2, bad2 = read_jsonl(tmp)
    checks["sabotage_bad_lines"] = len(rows2) == 2 and bad2 == 1
    checks["sabotage_missing_file"] = read_jsonl(tmp.parent / "summary-selftest-absent.jsonl") == ([], 0)
    tmp.unlink()
    # Матрица игл: запись с `error` не должна попадать ни в числитель, ни в знаменатель,
    # а окно и семейство берутся из имени cfg, а не из имени журнала.
    ndir = pathlib.Path(r"E:\tmp\summary-selftest")
    ndir.mkdir(exist_ok=True)
    probe = ndir / "needle-selftest.jsonl"
    probe.write_text("\n".join([
        json.dumps({"cfg": r"E:\tmp\grid16\grid16-heretic-q4km-96k.json",
                    "hit_full": 1, "hit_number": 1, "error": None}),
        json.dumps({"cfg": r"E:\tmp\grid16\grid16-heretic-q4km-96k.json",
                    "hit_full": 0, "hit_number": 1, "error": "server did not start"}),
        json.dumps({"cfg": r"E:\tmp\grid16\grid16-foreign-99k.json",
                    "hit_full": 1, "hit_number": 1, "error": None}),
    ]) + "\n", encoding="utf-8")
    mx = needle_matrix(ndir)
    checks["matrix_skips_error_row"] = mx[("heretic-q4km", "96k")]["full"] == [1, 1]
    checks["matrix_number_separate"] = mx[("heretic-q4km", "96k")]["number"] == [1, 1]
    checks["matrix_unknown_family_dropped"] = all(f in FAMS for f, _ in mx) and len(mx) == 1
    checks["matrix_in_render"] = "иглы full/number 96k" in render(rows, len(art), 0, mx)
    probe.unlink()
    # Грязь и метки: правило берём у носителя, поэтому проверка обязана краснеть, если сводка
    # начнёт считать по своей копии окна (а своя копия и была причиной ложных -2,3 %).
    g16 = carrier()
    b0, b1 = g16.DIRTY_SLOTS[0]
    iso = lambda d: d.isoformat(timespec="seconds")  # noqa: E731 - короткая форма для трёх меток
    dirty_rec = {"family": "kat-iq4xs", "leg": "strata", "window": "160k", "rc": 0,
                 "pp": 500.0, "tg": 5.0, "stamp": iso(b0 + dt.timedelta(minutes=5)), "seconds": 60}
    clean_rec = {"family": "kat-iq4xs", "leg": "strata", "window": "160k", "rc": 0,
                 "pp": 900.0, "tg": 14.0, "stamp": iso(b0 - dt.timedelta(hours=1)), "seconds": 60}
    pair = [dirty_rec, clean_rec]
    cl, dr, sp = split_dirty(pair)
    checks["dirty_split_exact"] = dr == [dirty_rec] and cl == [clean_rec] and not sp
    gd = grid_cell(pair, "kat-iq4xs", "strata", "160k")
    checks["dirty_excluded_from_summary"] = gd is not None and gd["pp"] == 900.0 and gd["n"] == 1
    # Под сомнением = начато до границы, закончилось под компилятором: остаётся в своде.
    susp_rec = {"family": "heretic-q5km", "leg": "strata", "window": "160k", "rc": 0,
                "pp": 850.0, "tg": 13.0, "stamp": iso(b0 - dt.timedelta(minutes=5)), "seconds": 400}
    _, dr2, sp2 = split_dirty([susp_rec])
    checks["suspect_kept_not_dropped"] = not dr2 and sp2 == [susp_rec] \
        and (grid_cell([susp_rec], "heretic-q5km", "strata", "160k") or {"n": 0})["n"] == 1
    # Метки рамки: точка добора llama-ноги обязана попадать в клетку, а метка кода - нет.
    retry_rec = {"family": "kat-q5km", "leg": "llama", "window": "64k", "rc": 0,
                 "pp": 684.9, "tg": 16.8, "tag": "retry-llama"}
    checks["retry_llama_counted_in_grid"] = \
        (grid_cell([retry_rec], "kat-q5km", "llama", "64k") or {"n": 0})["n"] == 1
    checks["code_tag_outside_grid"] = \
        grid_cell([{**retry_rec, "tag": "code"}], "kat-q5km", "llama", "64k") is None
    checks["grid_tags_shared_with_carrier"] = "retry-llama" in carrier().GRID_TAGS
    # Граница окна - одна на два файла: окно, дописанное в файл носителя, обязано двигать и этот
    # свод. Иначе сводка печатала бы «исключено 4» по старому списку, а отсев шёл бы по новому.
    g16 = carrier()
    late_rec = {"family": "kat-iq4xs", "leg": "strata", "window": "96k", "rc": 0,
                "pp": 800.0, "tg": 12.0, "stamp": "2026-11-16T18:15:00", "seconds": 60}
    wf = PROF_DIR / "_selftest-summary-windows.txt"
    wf.write_text("2026-11-16T18:00:00..2026-11-16T18:30:00\n", encoding="utf-8")
    saved_wf = g16.BUILD_WINDOWS_FILE
    g16.BUILD_WINDOWS_FILE = wf
    try:
        cl3, dr3, _ = split_dirty([late_rec])
        checks["carrier_window_file_moves_summary"] = (
            dr3 == [late_rec] and not cl3 and "18:00-18:30" in g16.windows_str())
    finally:
        g16.BUILD_WINDOWS_FILE = saved_wf
        wf.unlink(missing_ok=True)
    # Сборка: клетка берёт точки последней сборки. Контроль парный и по порядку, и по значению:
    # медиана [100, 1000] дала бы 550 - то есть молча показала бы число, которого нет в артефакте.
    mix = [{"family": "huihui-q5km", "leg": "strata", "window": "96k", "rc": 0,
            "pp": 100.0, "tg": 8.0, "build": "build-A"},
           {"family": "huihui-q5km", "leg": "strata", "window": "96k", "rc": 0,
            "pp": 1000.0, "tg": 16.0, "build": "build-B"}]
    cb = grid_cell(mix, "huihui-q5km", "strata", "96k") or {}
    checks["newest_build_wins_in_cell"] = (
        cb.get("pp") == 1000.0 and cb.get("n") == 1 and cb.get("builds") == ["build-B"])
    checks["newest_build_by_order_not_value"] = (
        (grid_cell(list(reversed(mix)), "huihui-q5km", "strata", "96k") or {}).get("pp") == 100.0)
    checks["rows_without_build_are_one_build"] = (
        (grid_cell([{k: v for k, v in r.items() if k != "build"} for r in mix],
                   "huihui-q5km", "strata", "96k") or {}).get("n") == 2)
    # llama-нога: вытеснение страниц - это диск, а не скорость модели. Правило носителя
    # (LLAMA_RATIO_MIN), опора - мера Страты той же клетки; без опоры точка не выбрасывается.
    ev_art = [
        {"family": "heretic-q5km", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 850.0, "tg": 13.0},
        {"family": "heretic-q5km", "leg": "llama", "window": "160k", "rc": 0,
         "pp": 65.7, "tg": 16.6},
        {"family": "kat-iq4xs", "leg": "strata", "window": "160k", "rc": 0,
         "pp": 900.0, "tg": 14.0},
        {"family": "kat-iq4xs", "leg": "llama", "window": "160k", "rc": 0,
         "pp": 700.0, "tg": 18.0},
        {"family": "huihui-q5km", "leg": "llama", "window": "160k", "rc": 0,
         "pp": 70.0, "tg": 16.0},
    ]
    ev_bad = grid_cell(ev_art, "heretic-q5km", "llama", "160k") or {}
    checks["llama_eviction_excluded"] = \
        ev_bad.get("pp") is None and len(ev_bad.get("evicted") or []) == 1
    checks["llama_eviction_names_cause"] = \
        (ev_bad.get("evicted") or [{}])[0].get("base_pp") == 850.0
    ev_ok = grid_cell(ev_art, "kat-iq4xs", "llama", "160k") or {}
    checks["llama_healthy_kept"] = ev_ok.get("pp") == 700.0 and not ev_ok.get("evicted")
    ev_nobase = grid_cell(ev_art, "huihui-q5km", "llama", "160k") or {}
    checks["llama_without_strata_base_kept"] = ev_nobase.get("pp") == 70.0
    ev_text = render(build_rows(ev_art), len(ev_art), 0)
    checks["render_mentions_eviction"] = "Вытеснение страниц" in ev_text and "65.7" in ev_text
    checks["render_eviction_not_in_table"] = "| 65.7 /" not in ev_text
    # Свод обязан видеть ОБА съёмочных дня: носитель пишет артефакт по дате прогона, и чтение
    # одного дня дало бы таблицу без всей съёмки обновлённого движка (замер 17.11 10:11).
    droot = pathlib.Path(r"E:\tmp\summary-selftest-days")
    for day in ("2026-11-16", "2026-11-17"):
        d = droot / f"{day}_session"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"grid16-{day}.jsonl").write_text(
            json.dumps({"family": "heretic-q5km", "leg": "strata", "window": "160k",
                        "rc": 0, "pp": 900.0, "tg": 14.0, "stamp": f"{day}T10:00:00"}) + "\n",
            encoding="utf-8")
    drows, dbad, darts = load_days(droot)
    checks["summary_reads_both_days"] = len(darts) == 2 and len(drows) == 2 and dbad == 0
    dempty = droot / "empty"
    dempty.mkdir(exist_ok=True)
    checks["summary_no_days_is_not_zero"] = load_days(dempty) == ([], 0, [])
    for p in droot.rglob("*.jsonl"):
        p.unlink()
    # Шаг 6 плана: метка сборки обязана быть В СТРОКЕ рядом с ногой, а кодовая колонка -
    # называть и pass, и близость (заголовок «код pass_rate» прятал вторую меру).
    head_line = next(ln for ln in text.splitlines() if ln.startswith("| семейство"))
    checks["render_build_column_in_head"] = "сборка" in head_line
    checks["render_code_head_names_closeness"] = "близость" in head_line
    checks["render_unstamped_is_named"] = "без штампа" in text
    checks["render_names_current_build"] = cur_build in render(
        build_rows([{**art[0], "build": cur_build}]), 1, 0)
    # Кодовые меры: дни все и сборка текущая. Каталог одного дня слепнет на переходе через
    # полночь, а чужая сборка последней записью подменила бы колонку точности прежним движком.
    croot = pathlib.Path(r"E:\tmp\summary-selftest-code")
    c_old, c_new, c_nd = (croot / "2026-11-16_session", croot / "2026-11-17_session",
                          croot / "needles")
    for d in (c_old, c_new, c_nd):
        d.mkdir(parents=True, exist_ok=True)
    code_row = {"family": "kat-q5km", "window": "160k", "rc": 0, "tag": "code"}
    (c_old / "code-probe-2026-11-16.jsonl").write_text(
        json.dumps({**code_row, "matcher_ratio": 0.991, "build": cur_build}) + "\n",
        encoding="utf-8")
    (c_new / "code-probe-2026-11-17.jsonl").write_text("", encoding="utf-8")
    (c_nd / "needle-selftest-code.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"cfg": r"E:\tmp\grid16\grid16-kat-q5km-160k.json", "hit_full": 1, "hit_number": 1,
         "build": cur_build},
        {"cfg": r"E:\tmp\grid16\grid16-kat-q5km-160k.json", "hit_full": 0, "hit_number": 0,
         "build": foreign},
    ]) + "\n", encoding="utf-8")
    saved_dirs = (GLM, SESS, NEEDLE_DIR)
    GLM, SESS, NEEDLE_DIR = croot, c_new, c_nd
    try:
        cp = code_of("kat-q5km", "160k") or {}
        checks["code_reads_previous_day"] = (cp.get("probe") or {}).get("matcher_ratio") == 0.991
        nd = needles_of("kat-q5km", "160k") or {}
        checks["needle_foreign_build_rejected"] = nd.get("full") == (1, 1)
        checks["needle_current_build_reachable"] = nd.get("number") == (1, 1)
        (c_new / "code-probe-2026-11-17.jsonl").write_text(
            json.dumps({**code_row, "matcher_ratio": 0.123, "build": foreign}) + "\n",
            encoding="utf-8")
        cp2 = code_of("kat-q5km", "160k") or {}
        checks["code_foreign_build_rejected"] = \
            (cp2.get("probe") or {}).get("matcher_ratio") == 0.991
        checks["code_sabotage_row_is_readable"] = \
            len(read_jsonl(c_new / "code-probe-2026-11-17.jsonl")[0]) == 1
        # Близость берётся по времени меры, а не по порядку файла: поздняя по ts запись стоит
        # ПЕРЕД ранней, и ok[-1] выбрал бы устаревшую.
        (c_new / "code-probe-2026-11-17.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {**code_row, "matcher_ratio": 0.123, "build": foreign},
            {**code_row, "matcher_ratio": 0.900, "build": cur_build, "ts": "2026-11-17T12:00:00"},
            {**code_row, "matcher_ratio": 0.800, "build": cur_build, "ts": "2026-11-17T11:00:00"},
        ]) + "\n", encoding="utf-8")
        cp3 = (code_of("kat-q5km", "160k") or {}).get("probe") or {}
        checks["code_probe_latest_by_ts"] = cp3.get("matcher_ratio") == 0.900
        # exec: три задачи - точность семейства, а не последней задачи; нога llama не смешивается.
        exec_row = {"family": "kat-q5km", "window": "160k", "rc": 0, "tag": "code",
                    "build": cur_build}
        (c_old / "code-exec-2026-11-16.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {**exec_row, "task": "a", "passed": 1, "tests": 2, "pass_rate": 0.5},
            {**exec_row, "task": "b", "passed": 0, "tests": 1, "pass_rate": 0.0},
            {**exec_row, "leg": "llama", "task": "c", "passed": 3, "tests": 3, "pass_rate": 1.0,
             "build": carrier().build_tag("llama")},
        ]) + "\n", encoding="utf-8")
        ce = (code_of("kat-q5km", "160k") or {}).get("exec") or {}
        checks["code_exec_aggregates_tasks"] = \
            (ce.get("passed"), ce.get("tests"), ce.get("tasks")) == (1, 3, 2)
        checks["code_exec_rate_from_sums"] = abs((ce.get("pass_rate") or 0.0) - 1 / 3) < 1e-9
        cl = (code_of("kat-q5km", "160k", leg="llama") or {}).get("exec") or {}
        checks["code_llama_leg_reachable"] = (cl.get("passed"), cl.get("tests")) == (3, 3)
        # Нога различается и БЕЗ штампов: code_exec до правки штампа сборку не пишет, и там
        # фильтр ноги - единственный разделитель. На штампованных записях его работу закрывает
        # current_engine_rows, поэтому контроль обязан стоять на клетке без штампов.
        (c_new / "code-exec-2026-11-17.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {"family": "huihui-q5km", "window": "160k", "rc": 0, "tag": "code",
             "task": "d", "passed": 1, "tests": 1, "pass_rate": 1.0},
            {"family": "huihui-q5km", "window": "160k", "rc": 0, "tag": "code", "leg": "llama",
             "task": "e", "passed": 0, "tests": 5, "pass_rate": 0.0},
        ]) + "\n", encoding="utf-8")
        he = (code_of("huihui-q5km", "160k") or {}).get("exec") or {}
        hl = (code_of("huihui-q5km", "160k", leg="llama") or {}).get("exec") or {}
        checks["code_unstamped_leg_separated"] = \
            (he.get("passed"), he.get("tests"), he.get("tasks")) == (1, 1, 1)
        checks["code_unstamped_llama_reachable"] = (hl.get("passed"), hl.get("tests")) == (0, 5)
        # Иглы без штампа - вся съёмка до правки needle_run: исчезать из свода они не должны,
        # но и смешиваться со штампованной мерой текущего движка тоже.
        ncfg = r"E:\tmp\grid16\grid16-heretic-q4km-160k.json"
        (c_nd / "needle-unstamped.jsonl").write_text(
            json.dumps({"cfg": ncfg, "hit_full": 1, "hit_number": 1}) + "\n", encoding="utf-8")
        nu = needles_of("heretic-q4km", "160k") or {}
        checks["needle_unstamped_survives"] = nu.get("full") == (1, 1)
        (c_nd / "needle-unstamped.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {"cfg": ncfg, "hit_full": 1, "hit_number": 1},
            {"cfg": ncfg, "hit_full": 0, "hit_number": 1, "build": cur_build},
        ]) + "\n", encoding="utf-8")
        nm = needles_of("heretic-q4km", "160k") or {}
        checks["needle_unstamped_not_mixed_with_stamped"] = nm.get("full") == (0, 1)
        # Окно иглы - поле меры, а не имя профиля: профиль maxwin имени окна не несёт вовсе,
        # и до правки игла нового максимума не попадала ни в одну клетку (дефект 21).
        mcfg = r"E:\tmp\grid16\grid16-heretic-q4km-maxwin.json"
        checks["needle_window_from_field"] = needle_cell(
            {"cfg": mcfg, "window": "170k"}) == ("heretic-q4km", "170k")
        checks["needle_window_field_wins_over_name"] = needle_cell(
            {"cfg": ncfg, "window": "170k"}) == ("heretic-q4km", "170k")
        checks["needle_legacy_name_fallback"] = needle_cell(
            {"cfg": ncfg}) == ("heretic-q4km", "160k")
        checks["needle_maxwin_without_field_dropped"] = needle_cell({"cfg": mcfg}) is None
        (c_nd / "needle-maxwin.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {"cfg": mcfg, "window": "170k", "hit_full": 1, "hit_number": 1, "build": cur_build},
            {"cfg": mcfg, "hit_full": 1, "hit_number": 1, "build": cur_build},
        ]) + "\n", encoding="utf-8")
        nw = needles_of("heretic-q4km", "170k") or {}
        checks["needle_maxwin_field_reaches_summary"] = nw.get("full") == (1, 1)
        checks["needle_maxwin_without_field_not_counted"] = nw.get("taken") == 1
        mx = needle_matrix(c_nd)
        checks["needle_matrix_uses_window_field"] = \
            (mx.get(("heretic-q4km", "170k")) or {}).get("full") == [1, 1]
        checks["needle_matrix_has_no_maxwin_key"] = ("heretic-q4km", "maxwin") not in mx
    finally:
        GLM, SESS, NEEDLE_DIR = saved_dirs
    for p in croot.rglob("*.jsonl"):
        p.unlink()
    ok = all(checks.values())
    print("сводчик:", "ok" if ok else "FAIL",
          "|", " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0 if ok else 1


def load_days(root: pathlib.Path) -> tuple[list[dict], int, list[pathlib.Path]]:
    """Записи всех съёмочных дней и число неразобранных строк по всем файлам."""
    arts = sorted(p for p in root.glob(ART_GLOB) if p.is_file())
    rows: list[dict] = []
    bad = 0
    for p in arts:
        r, b = read_jsonl(p)
        rows += r
        bad += b
    return rows, bad, arts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--md", default="", help="дописать таблицу в markdown-файл")
    ap.add_argument("--json", action="store_true", help="печатать строки сводки машиночитаемо")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    rows, bad, arts = load_days(GLM)
    if not arts:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного артефакта съёмочного дня - {GLM / ART_GLOB}")
        return 2
    if not rows:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакты пусты или не читаются - "
              f"{', '.join(str(p) for p in arts)}")
        return 2
    print(f"артефакты съёмочных дней: {len(arts)} ({', '.join(p.name for p in arts)}), "
          f"записей {len(rows)}, неразобранных строк {bad}")
    clean, dirty, susp = split_dirty(rows)
    if dirty:
        # Строка печатается словом носителя: окно дописывается файлом, и своя копия границ
        # показала бы в своде одно, а исключала бы другое.
        print(f"ГРЯЗЬ: из свода исключено {len(dirty)} записей"
              f", начатых в окне компиляции {carrier().windows_str()}")
    if susp:
        print(f"ПОД СОМНЕНИЕМ (в своде, не отсеяно): {len(susp)} записей закончились под компилятором")
    g16 = carrier()
    builds = sorted({g16.build_of(r) for r in clean if g16.build_of(r)})
    if len(builds) > 1:
        print(f"СБОРКА: в артефакте {', '.join(builds)} - каждая клетка берёт точки последней, "
              f"точки прежней сборки в медиану не входят")
    elif builds:
        print(f"СБОРКА: {builds[0]}")
    elif clean:
        print(f"СБОРКА: поле build не заполнено ни в одной из {len(clean)} чистых записей - "
              f"это снимок до правки носителя, все точки считаются одной сборкой")
    built = build_rows(clean)
    matrix = needle_matrix()
    if a.json:
        print(json.dumps(built, ensure_ascii=False, indent=1))
    else:
        print(render(built, len(clean), bad, matrix))
    if a.md:
        pathlib.Path(a.md).write_text(render(built, len(clean), bad, matrix) + "\n", encoding="utf-8")
        print(f"таблица записана: {a.md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
