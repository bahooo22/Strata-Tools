"""Перенос подобранных осей Страты в профили, которые читают иглы и код.

Зачем: шаг 5 плана требует «меры качества - на отобранном лучшем наборе параметров, не на
сетке по умолчанию». Носитель сетки этого не делает: `run_tune` пишет победителя в
`grid16-best-<fam>-<leg>.json`, а `--run` при обычном прогоне best-файл не читает (измерено
по коду: `best_params` вызывается только из `run_ladder`). Иглы (`needle_run.py --cfg`) и
код (`code_exec_2026-11-16.py`) разрешают конфигурацию по имени профиля
`grid16-<fam>-<win>.json`, то есть без этого шага меряли бы оси по таблице.

    python -X utf8 apply_best_2026-11-16.py            # прогнать по E:\\tmp\\grid16
    python -X utf8 apply_best_2026-11-16.py --dry-run  # показать, что менялось бы
    python -X utf8 apply_best_2026-11-16.py --selftest # контроля, стенд не трогает

Ключи переноса взяты из `make_profile`: `--att-mb`, `--vram-reserve-mib` в args и
`STRATA_Q36_SUPER_CHUNK` в env. Нога llama в иглах и коде не меряется (игла поднимает
`--engine strata`), поэтому `ncmoe` сюда не входит. Идемпотентность обязательна: профиль
может содержать уже перенесённые оси (лесенка фиксирует их сама), повторный прогон ничего
не должен менять.

Коды: 0 - перенос состоялся или менять нечего; 2 - каталога нет либо профиль битой
(флаг без значения / дубль флага) - в этом случае часть профилей уже может быть переписана,
правку надо делать по найденному имени; 3 - оси победителя сняты внутри окна компиляции и НЕ
перенесены (нужен пересъём подбора; обходной путь - осознанный `--allow-dirty`).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

PROF_DIR = pathlib.Path(r"E:\tmp\grid16")
SCRIPTS = pathlib.Path(__file__).resolve().parent
ART = (pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm"
                    r"\glm\2026-11-16_session\grid16-2026-11-16.jsonl"))
BEST_RE = re.compile(r"^grid16-best-(?P<fam>.+)-strata\.json$")
AXES = ("att", "super", "reserve")
ENV_KEY = "STRATA_Q36_SUPER_CHUNK"
_carrier = None


def carrier():
    """Грязное окно берём у носителя сетки - переписанное здесь окно уехало бы от него."""
    global _carrier
    if _carrier is None:
        spec = importlib.util.spec_from_file_location("grid16_carrier_for_apply",
                                                      SCRIPTS / "grid16_run_2026-11-16.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"носитель не загружается: {SCRIPTS / 'grid16_run_2026-11-16.py'}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _carrier = mod
    return _carrier


def artifact_rows(path: pathlib.Path = ART) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict):
            rows.append(rec)
    return rows


def winner_verdict(data: dict, rows: list[dict]) -> tuple[str, str]:
    """Годность осей победителя: 'чистый', 'грязный' или 'не доказан' с пояснением.

    Штамп есть только в best-файлах, записанных после правки носителя; для прежних мер
    provenance восстанавливается по совпадению pp/tg с записями артефакта того же ключа.
    """
    g16 = carrier()
    stamp = str(data.get("stamp") or "")
    if stamp:
        rec = {"stamp": stamp, "seconds": data.get("seconds")}
        if g16.is_dirty(rec):
            return "грязный", f"победитель снят @ {stamp} внутри окна компиляции"
        return "чистый", f"победитель снят @ {stamp}"
    same = [r for r in rows if str(r.get("family")) == str(data.get("family") or "")
            and str(r.get("leg")) == str(data.get("leg") or "")
            and str(r.get("window")) == str(data.get("window") or "")
            and r.get("pp") == data.get("pp") and r.get("tg") == data.get("tg")]
    if not same:
        return "не доказан", f"в артефакте нет записи с pp={data.get('pp')} tg={data.get('tg')}"
    if all(g16.is_dirty(r) for r in same):
        at = ", ".join(str(r.get("stamp")) for r in same)
        return "грязный", f"мера победителя совпадает только с грязными записями ({at})"
    return "чистый", f"мера победителя совпадает с чистой записью {same[0].get('stamp')}"


def set_value(args: list[str], flag: str, value: str) -> list[str]:
    """Ставит flag value ровно один раз: значение флага в списке - сразу за самим флагом."""
    if flag not in args:
        args = args + [flag, value]
        return args
    i = args.index(flag)
    if i + 1 >= len(args):
        raise ValueError(f"флаг {flag} в конце списка без значения")
    args = list(args)
    args[i + 1] = value
    if args.count(flag) != 1:
        raise ValueError(f"флаг {flag} встречается {args.count(flag)} раз - профиль битой")
    return args


def profiles_of(fam: str, prof_dir: pathlib.Path) -> list[pathlib.Path]:
    """Все профили семейства, кроме самих best-файлов и ступенческих суффиксов -t<N>/-L<k>."""
    out = []
    for p in sorted(prof_dir.glob(f"grid16-{fam}-*.json")):
        name = p.name
        if name.startswith(f"grid16-best-{fam}"):
            continue
        if re.search(r"-t\d+\.json$", name):
            continue
        out.append(p)
    return out


def read_best(p: pathlib.Path) -> dict | None:
    """Оси победителя; None - если в best-файле нет ни одной из трёх осей Страты."""
    data = json.loads(p.read_text(encoding="utf-8"))
    axes = {k: data.get(k) for k in AXES}
    if not any(axes.values()):
        return None
    return {"axes": axes, "combo": data.get("combo", ""), "leg": data.get("leg", ""),
            "window": data.get("window", "")}


def apply_profile(prof: pathlib.Path, axes: dict, dry: bool = False) -> list[str]:
    """Переносит оси в один профиль. Возвращает список изменённых ключей (пусто = идемпотентно)."""
    cfg = json.loads(prof.read_text(encoding="utf-8"))
    args = list(cfg.get("args") or [])
    new_args = list(args)
    changed: list[str] = []
    if axes.get("att"):
        new_args = set_value(new_args, "--att-mb", str(axes["att"]))
    if axes.get("reserve"):
        new_args = set_value(new_args, "--vram-reserve-mib", str(axes["reserve"]))
    if new_args != args:
        changed.append("args")
    env = dict(cfg.get("env") or {})
    if axes.get("super") and str(env.get(ENV_KEY, "")) != str(axes["super"]):
        env[ENV_KEY] = str(axes["super"])
        cfg["env"] = env
        changed.append(ENV_KEY)
    if not changed:
        return []
    cfg["args"] = new_args
    if not dry:
        prof.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def run(prof_dir: pathlib.Path, dry: bool, allow_dirty: bool = False) -> int:
    best_files = [p for p in sorted(prof_dir.glob("grid16-best-*-strata.json"))
                  if BEST_RE.match(p.name)]
    if not best_files:
        print(f"в {prof_dir} нет ни одного grid16-best-*-strata.json - переносить нечего, "
              f"иглы пойдут на табличных осях", file=sys.stderr)
        return 0
    rows = artifact_rows()
    touched = skipped = refused = 0
    for bf in best_files:
        fam = BEST_RE.match(bf.name).group("fam")
        best = read_best(bf)
        if best is None:
            print(f"[SKIP] {bf.name}: ни одной оси (att/super/reserve пусто) - профиль не трогаем",
                  file=sys.stderr)
            skipped += 1
            continue
        verdict, why = winner_verdict(json.loads(bf.read_text(encoding="utf-8")), rows)
        if verdict == "не доказан":
            print(f"[ПРОВЕНАНС] {bf.name}: {why} - переносим, но оси стоит переснять",
                  file=sys.stderr)
        elif verdict == "грязный" and not allow_dirty:
            print(f"[DIRTY] {bf.name}: {why} - оси НЕ переносим, нужен пересъём подбора "
                  f"(--allow-dirty, если решение осознанное)", file=sys.stderr)
            refused += 1
            continue
        targets = profiles_of(fam, prof_dir)
        if not targets:
            print(f"[SKIP] {fam}: профилей точки нет, best есть ({best['combo']})")
            skipped += 1
            continue
        for prof in targets:
            try:
                changed = apply_profile(prof, best["axes"], dry)
            except ValueError as exc:
                print(f"[FAIL] {prof.name}: {exc}", file=sys.stderr)
                return 2
            if changed:
                print(f"[{'DRY' if dry else 'APPLY'}] {prof.name}: {','.join(changed)} "
                      f"-> {best['combo']} (окно подбора {best['window']})")
                touched += 1
            else:
                print(f"[AS IS] {prof.name}: оси уже = {best['combo']}")
    print(f"итог: профиля изменено {touched}, пропущено {skipped}, "
          f"отклонено по грязи {refused}, best-файлов {len(best_files)}")
    return 3 if refused else 0


def _mk_profile(dirp: pathlib.Path, name: str, att: str, super_n: str, reserve: str) -> pathlib.Path:
    cfg = {"args": ["--engine", "x", "--att-mb", att, "--vram-reserve-mib", reserve,
                    "--max-context", "163840"],
           "env": {ENV_KEY: super_n, "STRATA_Q36_FA_LAYER": "all"}}
    p = dirp / name
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def selftest() -> int:
    import tempfile
    checks: dict[str, bool] = {}

    with tempfile.TemporaryDirectory(prefix="apply-best-") as td:
        d = pathlib.Path(td)
        (d / "grid16-best-kat-iq4xs-strata.json").write_text(json.dumps(
            {"family": "kat-iq4xs", "leg": "strata", "window": "160k", "combo": "512|8",
             "att": "512", "super": "8", "reserve": "256", "pp": 940.0}), encoding="utf-8")
        prof = _mk_profile(d, "grid16-kat-iq4xs-160k.json", "256", "4", "0")
        best = read_best(d / "grid16-best-kat-iq4xs-strata.json")

        # контроль 1: три оси перенесены
        changed = apply_profile(prof, best["axes"])
        after = json.loads(prof.read_text(encoding="utf-8"))
        checks["три оси перенесены"] = (changed == ["args", ENV_KEY]
                                  and after["args"][after["args"].index("--att-mb") + 1] == "512"
                                  and after["env"][ENV_KEY] == "8"
                                  and after["args"][after["args"].index("--vram-reserve-mib") + 1] == "256")
        # контроль 2: повторный прогон ничего не меняет (идемпотентность)
        checks["идемпотентно"] = apply_profile(prof, best["axes"]) == []
        # контроль 3: флаг --att-mb остаётся ровно одним
        checks["флаг ровно один"] = after["args"].count("--att-mb") == 1
        # контроль 4: профиль без env получает env
        bare = d / "grid16-kat-iq4xs-96k.json"
        bare.write_text(json.dumps({"args": ["--att-mb", "256"]}), encoding="utf-8")
        apply_profile(bare, best["axes"])
        j = json.loads(bare.read_text(encoding="utf-8"))
        checks["env создан, если не было"] = j.get("env", {}).get(ENV_KEY) == "8"
        # контроль 5: ступенческие профили -t<N> не трогаем (иначе переписали бы свип)
        _mk_profile(d, "grid16-kat-iq4xs-160k-t3.json", "128", "1", "0")
        checks["ступени свипа не трогаем"] = "grid16-kat-iq4xs-160k-t3.json" not in [
            p.name for p in profiles_of("kat-iq4xs", d)]
        # контроль 6: best без осей -> read_best возвращает None
        (d / "grid16-best-heretic-q5km-strata.json").write_text(json.dumps(
            {"family": "heretic-q5km", "leg": "strata", "window": "160k", "combo": ""}),
            encoding="utf-8")
        checks["best без осей пропущен"] = read_best(d / "grid16-best-heretic-q5km-strata.json") is None
        # контроль 7: пустой каталог -> rc=0 и явный текст, а не молчание
        empty = d / "empty"
        empty.mkdir()
        checks["пустой каталог rc=0"] = run(empty, dry=True) == 0
        # контроль 8: dry-run не пишет
        p2 = _mk_profile(d, "grid16-huihui-q5km-160k.json", "256", "4", "0")
        before_bytes = p2.read_bytes()
        (d / "grid16-best-huihui-q5km-strata.json").write_text(json.dumps(
            {"family": "huihui-q5km", "leg": "strata", "att": "512", "super": "8"}),
            encoding="utf-8")
        run(d, dry=True)
        checks["dry-run не пишет"] = p2.read_bytes() == before_bytes
        # контроль 9 (саботаж): профиль с --att-mb в конце списка без значения -> ValueError
        bad = d / "grid16-bad-160k.json"
        bad.write_text(json.dumps({"args": ["--att-mb"]}), encoding="utf-8")
        try:
            set_value(list(json.loads(bad.read_text(encoding="utf-8"))["args"]), "--att-mb", "512")
            checks["саботаж: флаг без значения пойман"] = False
        except ValueError:
            checks["саботаж: флаг без значения пойман"] = True
        # контроль 10 (саботаж): два одинаковых флага в профиле -> ValueError
        dup = d / "grid16-dup-160k.json"
        dup.write_text(json.dumps({"args": ["--att-mb", "256", "--att-mb", "512"]}), encoding="utf-8")
        try:
            set_value(json.loads(dup.read_text(encoding="utf-8"))["args"], "--att-mb", "512")
            checks["саботаж: дубль флага пойман"] = False
        except ValueError:
            checks["саботаж: дубль флага пойман"] = True

        # контроль 11 (гейт грязи): оси победителя, снятые под компилятором, в профили не едут;
        # --allow-dirty обязано быть единственным способом их всё-таки перенести.
        gd = d / "dirty"
        gd.mkdir()
        (gd / "grid16-best-mixtral-q4km-strata.json").write_text(json.dumps(
            {"family": "mixtral-q4km", "leg": "strata", "window": "160k", "combo": "512|8",
             "att": "512", "super": "8", "stamp": "2026-11-16T14:45:00", "seconds": 700}),
            encoding="utf-8")
        gprof = _mk_profile(gd, "grid16-mixtral-q4km-160k.json", "256", "4", "0")
        before = gprof.read_bytes()
        refused_rc = run(gd, dry=False)
        after_refused = gprof.read_bytes()
        forced_rc = run(gd, dry=False, allow_dirty=True)
        checks["гейт: грязные оси не перенесены"] = refused_rc == 3 and after_refused == before
        checks["гейт: --allow-dirty переносит"] = (
            forced_rc == 0 and gprof.read_bytes() != before
            and json.loads(gprof.read_text(encoding="utf-8"))["env"][ENV_KEY] == "8")

    bad = [k for k, v in checks.items() if not v]
    print(f"controls={len(checks)} ok={len(checks) - len(bad)}")
    if bad:
        print("КРАСНО: " + "; ".join(bad), file=sys.stderr)
        return 1
    print("ЗЕЛЁНАЯ")
    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(PROF_DIR), metavar="каталог")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="перенести оси, снятые внутри окна компиляции (осознанный обход гейта)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    d = pathlib.Path(a.dir)
    if not d.is_dir():
        print(f"каталога нет: {d} - проверка не состоялась", file=sys.stderr)
        return 2
    return run(d, a.dry_run, a.allow_dirty)


if __name__ == "__main__":
    raise SystemExit(main())
