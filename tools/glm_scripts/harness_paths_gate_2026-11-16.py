#!/usr/bin/env python3
"""Приёмочный гейт путей harness (шаг 4 плана 16.11): чужих битых ссылок быть не должно.

Проверяет два свойства по дереву C:\\Projects\\Strata-3060Ti\\harness:

1. каждая ссылка на `.gguf` из области скана либо существует, либо входит в список
   принятых остатков (файла нет на дисках - решение о закачке/генерации за пользователем);
2. каждый JSON дерева парсится - правщик не должен был оставить битую кавычку.

    python -X utf8 harness_paths_gate_2026-11-16.py -SelfTest
    python -X utf8 harness_paths_gate_2026-11-16.py -Check [-Tree КОРЕНЬ]

rc: 0 - гейт пройден; 1 - находки (битая ссылка вне остатков или непарсящийся JSON);
2 - проверка не состоялась (нет дерева, нет мерки-сканера).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
DEFAULT_TREE = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")

# ссылки, которые правщик не закрывает: цели нет на D:/G:, качает или генерит человек
ACCEPTED = [
    r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
    r"D:\Strata\Models\Test\synthetic-qwen35moe-q4_0.gguf",
    r"D:\Strata\Models\Test\synthetic-qwen35moe-q5_1.gguf",
]
ACCEPTED_SET = {pathlib.Path(p) for p in ACCEPTED}


class PrecheckError(RuntimeError):
    pass


def load_scan():
    path = SCRIPT_DIR / "harness_path_scan_2026-11-16.py"
    if not path.is_file():
        raise PrecheckError(f"нет мерки-сканера: {path}")
    spec = importlib.util.spec_from_file_location("hps", str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hps"] = mod
    spec.loader.exec_module(mod)
    return mod


def check(hps, tree: pathlib.Path) -> int:
    if not tree.is_dir():
        raise PrecheckError(f"нет дерева {tree}")
    findings = []
    files = list(hps.walk(tree, hps.DEFAULT_INCLUDE))
    if not files:
        raise PrecheckError(f"под узор {hps.DEFAULT_INCLUDE} в {tree} файлов нет")
    for rel, f in files:
        found, _, _ = hps.scan_text(f.read_text(encoding="utf-8", errors="replace"), [".gguf"])
        for ln, p in found:
            if pathlib.Path(p) not in ACCEPTED_SET:
                findings.append(f"{rel}:{ln} -> {p}")
    broken_json = []
    for j in sorted(tree.rglob("*.json")):
        if any(part.lower() in {"node_modules", ".git", "__pycache__", "bin", "obj"}
               for part in j.parts):
            continue
        try:
            json.loads(j.read_text(encoding="utf-8-sig"))
        except Exception as e:  # noqa: BLE001 - причина нужна в отчёте целиком
            broken_json.append(f"{j.relative_to(tree)}: {e}")
    print(f"файлов по узору: {len(files)}  битых ссылок вне остатков: {len(findings)}  "
          f"битых json: {len(broken_json)}")
    for x in findings:
        print(f"   вне остатков: {x}")
    for x in broken_json:
        print(f"   битый json: {x}")
    print(f"\nИТОГ: {'ЧИСТО' if not findings and not broken_json else 'НАХОДКИ'} "
          f"(принятых остатков: {len(ACCEPTED)})")
    return 0 if not findings and not broken_json else 1


def selftest() -> int:
    import tempfile
    hps = load_scan()
    with tempfile.TemporaryDirectory(prefix="hpg-") as td:
        root = pathlib.Path(td)
        tree = root / "harness"
        (tree / "config").mkdir(parents=True)
        (tree / "scripts").mkdir(parents=True)
        ok_target = root / "live.gguf"
        ok_target.write_bytes(b"x")

        def probe(model_path: str, extra_json: str = "") -> int:
            (tree / "config" / "a.json").write_text(
                '{\n  "model": "' + model_path.replace("\\", "\\\\") + '"' + extra_json + '}\n',
                encoding="utf-8")
            (tree / "scripts" / "b.bat").write_text(
                f'@echo off\r\nset MODEL="{model_path}"\r\n', encoding="utf-8")
            return check(hps, tree)

        # контроль 1: живая ссылка + валидный JSON - гейт молчит
        if probe(str(ok_target)) != 0:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - здоровое дерево не прошло гейт")
            return 1
        # контроль 2: принятый остаток сам по себе гейт не валит
        if probe(ACCEPTED[0]) != 0:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - принятый остаток помечен находкой")
            return 1
        # контроль 3: битая ссылка вне списка - находка
        if probe(r"Z:\Nope\ghost.gguf") != 1:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - чужая битая ссылка не поймана")
            return 1
        # контроль 4: сломанный JSON - находка, даже когда все пути живые
        if probe(str(ok_target), ',\n  "x": ') != 1:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - непарсящийся JSON не пойман")
            return 1
        print("САМОТЕСТ: OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-Check", dest="check", action="store_true")
    ap.add_argument("-SelfTest", dest="selftest", action="store_true")
    ap.add_argument("-Tree", dest="tree", default=str(DEFAULT_TREE))
    a = ap.parse_args()
    try:
        hps = load_scan()
        if a.selftest:
            return selftest()
        if not a.check:
            raise PrecheckError("нужен -Check или -SelfTest")
        return check(hps, pathlib.Path(a.tree))
    except PrecheckError as e:
        print(f"PrecheckError: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
