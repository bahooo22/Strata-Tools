#!/usr/bin/env python3
"""Починка битых ссылок на модели в harness-дереве (задача №6 плана 16.11).

Карта замен задана списком MAP: каждая пара обязана вести в файл, который существует
В МОМЕНТ ПРАВКИ - на это стоит гейт, поэтому ссылка на нескачанный UD-IQ3_S или на
синтетику, которую генерирует не harness, не «чинится» выдуманным путём, а остаётся
в отчёте как принятый остаток.

Правятся только тексты из той же области, что и мерка-сканер: `config/*.json`,
`gateway/config.json`, `kit/models.json`, `kit/run/*.json`, `scripts/*.bat`, `README*.md`.
В JSON путь носит `\\\\`, в батнике и README - одинарный слэш, поэтому каждая замена
пробует обе формы. Каждый изменённый файл перед записью копируется в бэкап-каталог
(существующий бэкап не перезаписывается: оригинал важнее второго прогона).

    python -X utf8 harness_path_fix_2026-11-16.py -SelfTest
    python -X utf8 harness_path_fix_2026-11-16.py -DryRun  [-Tree КОРЕНЬ]
    python -X utf8 harness_path_fix_2026-11-16.py -Apply   [-Tree КОРЕНЬ] [-Backup КАТАЛОГ]

rc: 0 - замен нет или выполнены; 1 - ReplacementError (цель не существует, замена
ведёт в себя или остаток случайно закрыт чужой заменой); 2 - PrecheckError (дерево
не читается, режим не выбран - проверка не состоялась).
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import shutil
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent


def load_scan():
    """Скан-мерка грузится по файлу: в её имени дефисы, обычный import не проходит."""
    path = SCRIPT_DIR / "harness_path_scan_2026-11-16.py"
    if not path.is_file():
        raise PrecheckError(f"нет мерки-сканера: {path}")
    spec = importlib.util.spec_from_file_location("hps", str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hps"] = mod
    spec.loader.exec_module(mod)
    return mod


HERETIC_OLD = r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf"
HERETIC_NEW = r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
KAT_Q8_OLD_D = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf"
KAT_Q8_OLD_G = r"G:\Strata+Llama\Models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf"
KAT_F32_NEW = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M-ssm-f32.gguf"
HAUHAU_OLD = r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
HAUHAU_NEW = r"G:\Strata+Llama\Models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
CODER30_OLD = r"D:\Strata\models\coder30b\Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated.i1-Q4_K_M.gguf"
IQ4XS_FULL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
ELLIPSIS_OLD = r"D:\Strata\models\katcoder\...i1-IQ4_XS.gguf"

# (старый путь, новый путь) - новый обязан существовать в момент правки
MAP = [
    (HERETIC_OLD, HERETIC_NEW),
    (KAT_Q8_OLD_D, KAT_F32_NEW),
    (KAT_Q8_OLD_G, KAT_F32_NEW),
    (HAUHAU_OLD, HAUHAU_NEW),
    (CODER30_OLD, IQ4XS_FULL),
    (ELLIPSIS_OLD, IQ4XS_FULL),
]

# сознательно не чиним: цели нет на дисках, решение (качать/генерировать) за пользователем
NO_FIX = [
    r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
    r"D:\Strata\Models\Test\synthetic-qwen35moe-q4_0.gguf",
    r"D:\Strata\Models\Test\synthetic-qwen35moe-q5_1.gguf",
]


class ReplacementError(RuntimeError):
    pass


class PrecheckError(RuntimeError):
    pass


def forms(old: str, new: str) -> list[tuple[str, str]]:
    esc = lambda s: s.replace("\\", "\\\\")  # noqa: E731
    return [(esc(old), esc(new)), (old, new)]


def apply_map(text: str) -> tuple[str, int]:
    n = 0
    for old, new in MAP:
        for o, w in forms(old, new):
            if o in text:
                n += text.count(o)
                text = text.replace(o, w)
    return text, n


def guard() -> None:
    for old, new in MAP:
        if not pathlib.Path(new).is_file():
            raise ReplacementError(f"новая цель не существует: {new} (для {old})")
        if pathlib.Path(old) == pathlib.Path(new):
            raise ReplacementError(f"замена ведёт в себя: {old}")
    for nf in NO_FIX:
        for old, new in MAP:
            if pathlib.Path(nf) == pathlib.Path(new):
                raise ReplacementError(f"остаток {nf} случайно закрыт заменой {old}")


def leftovers(hps, files) -> list[str]:
    out = []
    for rel, f in files:
        found, _, _ = hps.scan_text(f.read_text(encoding="utf-8", errors="replace"), [".gguf"])
        out += [f"{rel}:{ln} -> {p}" for ln, p in found]
    return out


def run(hps, tree: pathlib.Path, backup: pathlib.Path, apply_changes: bool) -> int:
    if not tree.is_dir():
        raise PrecheckError(f"нет дерева {tree}")
    files = list(hps.walk(tree, hps.DEFAULT_INCLUDE))
    if not files:
        raise PrecheckError(f"под узор {hps.DEFAULT_INCLUDE} в {tree} файлов нет")
    before = leftovers(hps, files) if apply_changes else []
    if apply_changes:
        backup.mkdir(parents=True, exist_ok=True)
    touched = total = 0
    for rel, f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            raise PrecheckError(f"не читается {f}: {e}") from e
        new_text, n = apply_map(text)
        if not n:
            continue
        touched += 1
        total += n
        print(f"{'правка' if apply_changes else 'сухой прогон'}: {rel} замен={n}")
        if apply_changes:
            dest = backup / (rel.replace("/", "__") + ".orig")
            if not dest.exists():
                shutil.copy2(f, dest)
            f.write_text(new_text, encoding="utf-8", newline="")
    print(f"\nфайлов затронуто: {touched}  замен: {total}  режим: "
          f"{'ПРАВКА' if apply_changes else 'СУХОЙ ПРОГОН'}")
    if apply_changes:
        after = leftovers(hps, files)
        print(f"битых ссылок было: {len(before)}  стало: {len(after)}  "
              f"закрыто заменами: {len(before) - len(after)}")
        for x in after:
            print(f"   остаток: {x}")
    return 0


def selftest() -> int:
    import tempfile
    hps = load_scan()
    with tempfile.TemporaryDirectory(prefix="hpf-") as td:
        root = pathlib.Path(td)
        tree = root / "harness"
        (tree / "config").mkdir(parents=True)
        (tree / "scripts").mkdir(parents=True)
        models = root / "models"
        models.mkdir()
        target = models / "target.gguf"
        target.write_bytes(b"x")
        (tree / "config" / "a.json").write_text(
            '{\n  "model": "' + str(models / "old.gguf").replace("\\", "\\\\") + '"\n}\n',
            encoding="utf-8")
        (tree / "scripts" / "b.bat").write_text(
            f'@echo off\r\nset MODEL="{models / "old.gguf"}"\r\n', encoding="utf-8")

        saved = list(MAP)
        try:
            # контроль 1: цели нет на диске - правки не будет
            MAP[:] = [(str(models / "old.gguf"), str(models / "gone.gguf"))]
            try:
                guard()
                print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - отсутствующая цель не отбракована")
                return 1
            except ReplacementError as e:
                print(f"самотест: цель без файла отбракована, как надо ({e})")

            # контроль 2: живая цель - обе формы (JSON `\\\\` и батник `\`) заменены
            MAP[:] = [(str(models / "old.gguf"), str(target))]
            files = list(hps.walk(tree, hps.DEFAULT_INCLUDE))
            n_total = 0
            for rel, f in files:
                new_text, n = apply_map(f.read_text(encoding="utf-8", errors="replace"))
                if n:
                    n_total += n
                    f.write_text(new_text, encoding="utf-8", newline="")
            if n_total != 2:
                print(f"САМОТЕСТ: НЕ СОСТОЯЛСЯ - замен {n_total}, ждали 2 (json + bat)")
                return 1
            for f in (tree / "config" / "a.json", tree / "scripts" / "b.bat"):
                if "old.gguf" in f.read_text(encoding="utf-8"):
                    print(f"САМОТЕСТ: НЕ СОСТОЯЛСЯ - в {f.name} старый путь остался")
                    return 1
            if leftovers(hps, files):
                print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - живая цель после замены помечена битой")
                return 1

            # контроль 3: замена, ведущая в себя, отбраковывается
            MAP[:] = [(str(target), str(target))]
            try:
                guard()
                print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - само-замена прошла гейт")
                return 1
            except ReplacementError:
                print("самотест: само-замена отбракована, как надо")
        finally:
            MAP[:] = saved
        print("САМОТЕСТ: OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-DryRun", dest="dry", action="store_true")
    ap.add_argument("-Apply", dest="apply", action="store_true")
    ap.add_argument("-SelfTest", dest="selftest", action="store_true")
    ap.add_argument("-Tree", dest="tree", default=str(pathlib.Path(
        r"C:\Projects\Strata-3060Ti\harness")))
    ap.add_argument("-Backup", dest="backup", default=str(pathlib.Path(
        r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\harness-backup")))
    a = ap.parse_args()
    try:
        if a.selftest:
            return selftest()
        if a.dry and a.apply:
            raise PrecheckError("-DryRun и -Apply вместе нельзя")
        if not (a.dry or a.apply):
            raise PrecheckError("нужен -DryRun, -Apply или -SelfTest")
        guard()
        hps = load_scan()
        return run(hps, pathlib.Path(a.tree), pathlib.Path(a.backup), a.apply)
    except ReplacementError as e:
        print(f"ReplacementError: {e}")
        return 1
    except PrecheckError as e:
        print(f"PrecheckError: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
