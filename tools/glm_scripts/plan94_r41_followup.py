"""Добор чисел r41: красные контроли по классам и пересъёмка пробы после правки мерки.

Три вещи, которых нет в основном гейт-прогоне:
1. `pin-tests` - дерево пина `038526f` БЕЗ правки, но с тестовыми файлами раунда: краснота обязана
   встать по классу вложенной цели (идентификатор `logcat-subagents`), а не по отсутствию носителя.
2. `pre39-tests` и `pre40-tests` - деревья баз до r39 (`1978944`) и до r40 (`e57d028`) с четырьмя
   перенесёнными срезами: атрибуция каждого среза своей базе.
3. `probe` - пересъёмка пробы в обоих деревьях (мерка исправлена: секция включает каталог-uuid) и
   `pytest`/`selftest` на дереве со слоем после правки четвёртого теста.

Деревья изолированные: `git archive` пина + junction `engine`/`harness`, канон только читается.
Вызов: python -X utf8 plan94_r41_followup.py
"""
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import _winapi

ROOT = pathlib.Path("C:/Projects/Strata-3060Ti")
DOCS = ROOT / "docs"
BASE = pathlib.Path(__file__).resolve().parent
CAND = BASE / "cand-nested"
TARGETS = ["distill_jsonl.py", "tests/test_r39_adopt_disksha.py", "tests/test_r41_nested_scope.py"]
SLICES = "count_of_the_base or sixty_four_signs or markdown_only or beyond_one_mebibyte"
CR = bytes([13])


def _wipe(func, path, _exc):
    os.chmod(path, 0o600)
    func(path)


def fresh_tree(tag, pin, docs_only=True):
    dst = BASE / tag
    if dst.exists():
        for name in ("engine", "harness"):
            if (dst / name).is_dir():
                os.rmdir(str(dst / name))
        shutil.rmtree(str(dst), onexc=_wipe)
    d = dst / "docs"
    r = subprocess.run(["git", "-C", str(DOCS), "archive", "--format=tar", pin], capture_output=True)
    if r.returncode:
        raise SystemExit("git archive %s rc=%d" % (pin, r.returncode))
    d.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        try:
            tf.extractall(str(d), filter="data")
        except TypeError:
            tf.extractall(str(d))
    for name in ("engine", "harness"):
        _winapi.CreateJunction(str(ROOT / name), str(dst / name))
    return d


def place(rel, d):
    src = (CAND / rel).read_bytes()
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(src)
    return "%s %d Б CR %d sha12 %s" % (rel, len(src), src.count(CR), hashlib.sha256(src).hexdigest()[:12])


def run(d, name, args, logs):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    logs.mkdir(parents=True, exist_ok=True)
    with open(str(logs / (name + ".log")), "wb") as fh:
        fh.write(("$ " + subprocess.list2cmdline(args) + "\n").encode("utf-8"))
        fh.flush()
        p = subprocess.run(args, cwd=str(d), stdout=fh, stderr=subprocess.STDOUT, env=env)
    text = (logs / (name + ".log")).read_bytes().decode("utf-8", "replace")
    lines = text.strip().splitlines() or ["ПУСТО"]
    failed = [l for l in lines if l.startswith("FAILED") or l.startswith("ERROR")]
    print("%-14s rc=%d | %s" % (name, p.returncode, lines[-1]), flush=True)
    for l in failed[:10]:
        print("     ! " + l, flush=True)
    return p.returncode, lines[-1], failed


def main():
    py = sys.executable
    out = {}
    d = fresh_tree("tree-nested-pin-tests", "038526f")
    print("=== pin-tests: пин 038526f без правки, тесты раунда ===")
    for rel in TARGETS[1:]:
        print("   " + place(rel, d))
    rc, last, failed = run(d, "pin-tests", [py, "-X", "utf8", "-m", "pytest",
                                            "tests/test_r41_nested_scope.py",
                                            "tests/test_r39_adopt_disksha.py", "-q"],
                           BASE / "logs" / "red" / "pin-tests")
    out["pin-tests"] = last
    d = fresh_tree("tree-nested-pre39", "1978944")
    print("=== pre39-tests: база до r39 (1978944), четыре перенесённых среза ===")
    print("   " + place(TARGETS[1], d))
    rc, last, failed = run(d, "pre39-slices", [py, "-X", "utf8", "-m", "pytest",
                                               "tests/test_r39_adopt_disksha.py", "-q", "-k", SLICES],
                           BASE / "logs" / "red" / "pre39")
    out["pre39-slices"] = last
    d = fresh_tree("tree-nested-pre40", "e57d028")
    print("=== pre40-tests: база до r40 (e57d028), срез числа строк ===")
    print("   " + place(TARGETS[1], d))
    rc, last, failed = run(d, "pre40-slice1", [py, "-X", "utf8", "-m", "pytest",
                                               "tests/test_r39_adopt_disksha.py", "-q", "-k",
                                               "count_of_the_base"],
                           BASE / "logs" / "red" / "pre40")
    out["pre40-slice1"] = last
    print("=== probe и гейты на обновлённых деревьях ===")
    for mode in ("control", "patched"):
        d = (BASE / ("tree-nested-%s" % mode)) / "docs"
        if mode == "patched":
            for rel in TARGETS:
                got, want = (d / rel).read_bytes(), (CAND / rel).read_bytes()
                print("   | %-34s %s" % (rel, "РАВЕН КАНДИДАТУ" if got == want else "РАЗОШЁЛСЯ"))
                if got != want:
                    (d / rel).write_bytes(want)
        logs = BASE / "logs" / "nested" / mode
        run(d, "probe2", [py, "-X", "utf8", str(BASE / "plan94_r41_nested_probe.py"), "--tree",
                          str(d), "--tmp", str(BASE / ("probe2-%s" % mode))], logs)
        run(d, "round-tests2", [py, "-X", "utf8", "-m", "pytest", "tests/test_r39_adopt_disksha.py",
                                "tests/test_r41_nested_scope.py", "-q"], logs)
        run(d, "selftest2", [py, "-X", "utf8", "distill_jsonl.py", "--selftest"], logs)
        if mode == "patched":
            run(d, "pytest2", [py, "-X", "utf8", "-m", "pytest", "tests", "-q"], logs)
    print("=== итог добора ===")
    for k, v in out.items():
        print("   %-14s %s" % (k, v))
    for mode in ("control", "patched"):
        lines = (BASE / "logs" / "nested" / mode / "probe2.log").read_bytes().decode("utf-8", "replace")
        print("--- probe %s ---" % mode)
        for l in lines.strip().splitlines()[1:]:
            print("   " + l)
    return 0


if __name__ == "__main__":
    sys.exit(main())
