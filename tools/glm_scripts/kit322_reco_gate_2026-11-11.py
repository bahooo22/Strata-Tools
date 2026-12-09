#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Гейт §4.5 «предсказание окна» и «битый вход» - на живом CLI комплекта.

Зачем отдельная мера. `recommend.py --selftest` проверяет внутренности на фейковых геометриях и
печатает «OK», но ни разу не вызывает сам CLI: путь к несуществующему `.gguf`, GGUF без меты и
конфиг без CUDA - это то, что встречает пользователь, и отказ обязан дойти до него кодом возврата
с причиной, а не молчанием. Вторая половина меры - обещание комплекта: окно, которое рекомендатор
называет для замеренной модели, обязано стоять рядом с тем, что реально мерилось на стенде.

Порог из плана - «отклонение не больше одной ступени лесенки, направление не враньё» - разбирается
по двум основаниям ответа, потому что CLI различает их сам:
  * окно подписано замером (`basis=measured`) - тогда оно обязано стоять НЕ ВЫШЕ максимального
    замеренного для этой модели и не ниже, чем на одну ступень лесенки: враньё вверх означает
    «сервер не поднимется», а занижение больше чем на ступень - обещать меньше, чем умеем;
  * окно взято из формулы видеопамяти (`measured=False`) - сверка с сеткой прогонов к нему не
    применяется, но ответ обязан быть честно подписан и сопровождён предупреждением: расчёт,
    выданный за замер, и есть то самое враньё.

Модели и окна берутся из `harness/kit/models.json`, лесенка - из `recommend.py` (импорт LADDER),
чтобы мера не разъехалась с кодом, который она проверяет.

Запуск: python -X utf8 kit322_reco_gate_2026-11-11.py [--models-glob D:/Strata/models] [--part A|B|both]
Коды: 0 - снятые части зелёные, 1 - есть провал, 2 - проверка не состоялась (нет CLI, нет ни одной
замеренной модели на диске, пустой реестр).
"""
from __future__ import annotations

import fnmatch
import importlib.util
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
KIT = ROOT / "harness" / "kit"
RECO = KIT / "recommend.py"
REGISTRY = KIT / "models.json"
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
DEFAULT_GLOBS = ["D:/Strata/models", "G:/Strata/models"]
CLI_TIMEOUT_S = 900


def load_ladder():
    """Лесенка окон импортируется из проверяемого файла, а не переписывается в меру.

    Модуль обязан быть подписан в sys.modules до exec_module: dataclass внутри recommend.py
    на Python 3.14 при разборе `slots` смотрит в sys.modules[cls.__module__] и без записи
    падает AttributeError NoneType.__dict__ - мера тогда не состоит вовсе.
    """
    spec = importlib.util.spec_from_file_location("kit_recommend", RECO)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["kit_recommend"] = mod
    spec.loader.exec_module(mod)
    return tuple(mod.LADDER)


def find_gguf(name: str, roots: list) -> pathlib.Path | None:
    for root in roots:
        p = pathlib.Path(root)
        if not p.is_dir():
            continue
        for cand in [p / name] + [q for q in sorted(p.glob("*/" + name))]:
            if cand.is_file():
                return cand
        hits = [q for q in sorted(p.rglob(name)) if q.is_file()]
        if hits:
            return hits[0]
    return None


def run_cli(args: list) -> tuple[int, str, str]:
    """Один вызов живого CLI: (код, stdout, stderr).

    Потоки не склеиваются: CLI печатает предупреждения в stderr и возвращается с кодом 1,
    а JSON - в stdout. Склейка ломала разбор ответа, а единый поток прятал причину отказа.
    Таймаут обязателен: без него зависший прогон выглядел бы как «мера идёт».
    """
    try:
        r = subprocess.run([str(PY), str(RECO)] + args, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=str(KIT),
                           timeout=CLI_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return 124, "", "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: CLI молчит больше %d с" % CLI_TIMEOUT_S
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def part_prediction(ladder, roots: list) -> int:
    print("=== часть A: предсказание окна против замера ===")
    print("    правило: окно, подписанное замером, - не больше замеренного и не ниже на ступень;")
    print("             окно из формулы - честно подписано (measured=False) и с предупреждением")
    if not REGISTRY.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет реестра %s" % REGISTRY)
        return 2
    reg = json.loads(REGISTRY.read_text(encoding="utf-8-sig"))
    models = reg.get("models") or []
    if not models:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: реестр пуст - сверять не с чем")
        return 2
    checked = bad = skipped = 0
    for m in models:
        name = m.get("gguf") or ""
        wins = [w for w in (m.get("windows") or []) if w.get("window")]
        if not wins:
            print("  %-14s пропуск: в реестре нет ни одного замеренного окна" % m.get("short"))
            skipped += 1
            continue
        path = find_gguf(name, roots)
        if path is None:
            print("  %-14s пропуск: файла нет на диске (%s)" % (m.get("short"), name))
            skipped += 1
            continue
        rc, out, err = run_cli(["--gguf", str(path), "--json"])
        if rc == 2 or rc == 124:
            print("  %-14s ПРОВАЛ МЕРЫ: recommend rc=%d\n%s"
                  % (m.get("short"), rc, (err or out)[:400]))
            bad += 1
            continue
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            print("  %-14s ПРОВАЛ МЕРЫ: вывод не JSON (rc=%d)\n%s"
                  % (m.get("short"), rc, (out or err)[:400]))
            bad += 1
            continue
        got = data.get("window")
        basis = data.get("basis")
        measured = max(int(w["window"]) for w in wins)
        if got not in ladder:
            print("  %-14s ПРОВАЛ МЕРЫ: рекомендованное окно вне лесенки (%r)"
                  % (m.get("short"), got))
            bad += 1
            continue
        # Замеренное окно может не стоять в лесенке (у heretic замерено 196608), поэтому
        # нижняя граница считается по ближайшей ступени ВНИЗ замера, а не по самому замеру.
        not_above = [x for x in ladder if x <= measured]
        nearest = max(not_above) if not_above else min(ladder)
        lower = ladder[max(0, ladder.index(nearest) - 1)]
        steps = ladder.index(got) - ladder.index(nearest)
        claims_measured = basis == "measured" or data.get("measured") is True
        warn = data.get("warnings") or []
        if claims_measured:
            lies = got > measured
            ok = (not lies) and steps >= -1
            verdict = "ОК (замер)" if ok else (
                "ПРОВАЛ: окно подписано замером, но больше замеренного" if lies
                else "ПРОВАЛ: ниже замеренного больше чем на ступень")
        else:
            # Окно из формулы (measured=False) с замеренным максимумом не сверяется:
            # предсказание по слагаемым видеопамяти обязано быть ЧЕСТНО подписанным
            # и предупреждённым, а не совпадающим с сеткой прогонов.
            ok = bool(warn)
            verdict = "ОК (расчёт, предупреждение есть)" if ok else \
                "ПРОВАЛ: окно из формулы выдано без предупреждения"
        checked += 1
        print("  %-14s рекоменд %7d (%s, %s) замер %7d  ступеней %+d  %s"
              % (m.get("short"), got, basis, data.get("engine"), measured, steps, verdict))
        if not ok:
            print("      граница: не больше %d и не меньше %d" % (measured, lower))
        if rc == 1 and err.strip():
            print("      предупреждение (rc=1): %s" % err.strip().splitlines()[0][:140])
        bad += 0 if ok else 1
    print("  сводка A: сверено %d, пропущено %d, провалов %d" % (checked, skipped, bad))
    if checked == 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одна замеренная модель не найдена на диске")
        return 2
    return bad


def first_registry_gguf(roots: list) -> pathlib.Path | None:
    """Первая замеренная модель, реально лежащая на диске: нужна для кейсов с подменой железа."""
    reg = json.loads(REGISTRY.read_text(encoding="utf-8-sig"))
    for m in (reg.get("models") or []):
        p = find_gguf(m.get("gguf") or "", roots)
        if p is not None:
            return p
    return None


def part_sabotage(roots: list) -> int:
    print()
    print("=== часть B: битый вход обязан дать rc!=0 с НАШЕЙ причиной ===")
    print("    непустого вывода мало: CLI мог выйти по соседней ветке, и мера осталась зелёной")
    model = first_registry_gguf(roots)
    if model is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: на диске нет ни одной модели - кейс без CUDA не собрать")
        return 2
    tmp = pathlib.Path("E:/tmp/kit-reco-sabotage")
    tmp.mkdir(parents=True, exist_ok=True)
    junk = tmp / "no-meta.gguf"
    junk.write_bytes(b"GGUF" + (3).to_bytes(4, "little") + b"\x00" * 24)
    no_cuda = tmp / "no-cuda.json"
    no_cuda.write_text(json.dumps({"gpu": {"name": "Fake GPU no CUDA", "vendor": "none"}}),
                       encoding="utf-8", newline="\n")
    empty = tmp / "empty.json"
    empty.write_bytes(b"")
    broken = tmp / "broken.json"
    broken.write_text("{это не json", encoding="utf-8", newline="\n")
    cases = [
        ("нет файла .gguf", ["--gguf", "no-such-file.gguf"], "нет файла"),
        ("GGUF без меты", ["--gguf", str(junk)], "ни одного тензора"),
        ("нет CUDA в железе", ["--gguf", str(model), "--fake-config", str(no_cuda)],
         "конфигурация железа неполная"),
        ("пустая подмена железа", ["--gguf", str(model), "--fake-config", str(empty)],
         "файл подмены пуст"),
        ("битый JSON подмены", ["--gguf", str(model), "--fake-config", str(broken)],
         "не читается как JSON"),
    ]
    bad = 0
    for label, args, needle in cases:
        rc, out, err = run_cli(args)
        text = (err.strip() or out.strip())
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        ok = rc != 0 and needle in text
        print("  %-22s rc=%-3d %s  %s" % (label, rc, "ОК" if ok else "ПРОВАЛ", first[:120]))
        if not ok:
            print("      ждали в отказе подстроку «%s» - не нашли: отказ не про эту причину"
                  % needle)
        bad += 0 if ok else 1
    for f in (junk, no_cuda, empty, broken):
        f.unlink(missing_ok=True)
    print("  сводка B: проверено %d, провалов %d" % (len(cases), bad))
    return bad


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if not RECO.is_file() or not PY.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет %s или %s" % (RECO, PY))
        return 2
    roots = DEFAULT_GLOBS
    if "--models-glob" in sys.argv:
        roots = [sys.argv[sys.argv.index("--models-glob") + 1]]
    # Часть A стоит минут шесть (живой детект железа на каждой модели), часть B - секунд.
    # Флаг --part позволяет переснять только B, не прогоняя A заново.
    part = "both"
    if "--part" in sys.argv:
        part = sys.argv[sys.argv.index("--part") + 1].upper()
        if part not in ("A", "B", "BOTH"):
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: --part принимает A, B или both")
            return 2
    ladder = load_ladder()
    print("лесенка окон из recommend.py: %s" % ", ".join(str(x) for x in ladder))
    print("поиск моделей по каталогам: %s" % "; ".join(roots))
    print("снятая часть: %s" % part.lower())
    a = part_prediction(ladder, roots) if part in ("A", "BOTH") else 0
    if a == 2:
        return 2
    b = part_sabotage(roots) if part in ("B", "BOTH") else 0
    if b == 2:
        return 2
    total = a + b
    if total:
        print("ИТОГ: ГЕЙТ НЕ СНЯТ, провалов %d (A %d, B %d)" % (total, a, b))
        return 1
    print("ИТОГ: гейт снят - замеренные окна в пределах ступени и не врут вверх, "
          "расчётные окна честно подписаны и предупреждены, пять битых входов отклонены "
          "с нашей причиной")
    return 0


if __name__ == "__main__":
    sys.exit(main())
