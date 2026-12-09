"""Приёмка раунда 41: изолированное дерево пина, наложение носителя, гейты «до» и «после».

Канон читается, но не меняется: дерево пина раскрывается через `git archive` в `tmp/r41w0/tree-<set>-<mode>`,
`engine` и `harness` подвешиваются junction-ами. Копия рабочего дерева для контроля непригодна: живое дерево
занято приёмкой A и несёт незакоммиченные изменения слоя аудита, отчего краснеют `pytest` и `--check`
независимо от раунда. `git archive` даёт рабочие формы (CRLF для незапиненных text-целей, LF для запиненных
`eol=lf`), то есть эквивалент checkout пина.

Контроль обязателен и краснота мерится по своему классу: `pytest` двух файлов раунда на дереве без правки
обязан упасть (слепые срезы r39 и вложенная цель), а красные `--privacy`, `--check-links`, `--check` обязаны
совпасть с контролем, иначе красный приписывается раунду. Проба `plan94_r41_nested_probe.py` запускается в
обоих режимах: на контроле она обязана показать `logcat-subagents`.

Запуск: python -X utf8 plan94_r41_gates.py --set nested [--only control|patched]
"""
import argparse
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
PIN = os.environ.get("R41_PIN", "038526f")
CR = bytes([13])
# Цели раунда лежат в каноне в форме LF, конвертация checkout для них не нужна.
CRLF_FORMS = set()
SETS = {
    "nested": ("PATCH-r41-nested-scope.diff",
               ["distill_jsonl.py", "tests/test_r39_adopt_disksha.py",
                "tests/test_r41_nested_scope.py"]),
}
ROUND_TESTS = ["tests/test_r39_adopt_disksha.py", "tests/test_r41_nested_scope.py"]


def work_form(rel):
    r = subprocess.run(["git", "-C", str(DOCS), "show", "%s:%s" % (PIN, rel)], capture_output=True)
    if r.returncode:
        return None
    raw = r.stdout
    if rel in CRLF_FORMS and not raw.count(CR):
        raw = raw.replace(b"\n", b"\r\n")
    return raw


def align_target(d, rel):
    """Приводит цель изолированного дерева к форме, против которой собран носитель."""
    p = d / rel
    if not p.is_file():
        return
    want = work_form(rel)
    if want is None:
        print("  форма %s: нет блоба в пине %s (новый файл раунда)" % (rel, PIN))
        return
    got = p.read_bytes()
    if got != want:
        print("  форма %s: дерево %d Б CR %d -> база носителя %d Б CR %d"
              % (rel, len(got), got.count(CR), len(want), want.count(CR)))
        p.write_bytes(want)


def _wipe(func, path, _exc):
    os.chmod(path, 0o600)
    func(path)


def pin_tree(dst_docs):
    r = subprocess.run(["git", "-C", str(DOCS), "archive", "--format=tar", PIN], capture_output=True)
    if r.returncode:
        raise SystemExit("git archive rc=%d: %s"
                         % (r.returncode, r.stderr.decode("utf-8", "replace")[:300]))
    dst_docs.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        try:
            tf.extractall(str(dst_docs), filter="data")
        except TypeError:
            tf.extractall(str(dst_docs))


def show_base(d, rel):
    if not (d / rel).is_file():
        print("  база %s: файла нет в пине (новый)" % rel)
        return
    b = (d / rel).read_bytes()
    print("  база %s %d Б CR %d sha12 %s" % (rel, len(b), b.count(CR), hashlib.sha256(b).hexdigest()[:12]))


def run(logs, name, args, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    with open(str(logs / (name + ".log")), "wb") as fh:
        fh.write(("$ " + subprocess.list2cmdline(args) + "\n").encode("utf-8"))
        fh.flush()
        p = subprocess.run(args, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT, env=env)
    print("  %-14s rc=%d" % (name, p.returncode))
    return p.returncode


def read(logs, name):
    p = logs / (name + ".log")
    return p.read_bytes().decode("utf-8", "replace") if p.is_file() else ""


def tail(text, n=3):
    for line in (text.strip().splitlines() or ["ПУСТО"])[-n:]:
        print("   | " + line)


def carrier_of(text):
    return sum(1 for l in text.splitlines() if l.startswith("БИТАЯ ЦЕЛЬ"))


def summary_of(text):
    return next((l for l in text.splitlines() if l.startswith("цели ссылок")), "НЕТ СТРОКИ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=list(SETS))
    ap.add_argument("--only", default="", choices=["", "control", "patched"])
    args = ap.parse_args()
    patch_name, files = SETS[args.set]
    out = {}
    modes = [args.only] if args.only else ["control", "patched"]
    for mode in modes:
        dst = BASE / ("tree-%s-%s" % (args.set, mode))
        logs = BASE / "logs" / args.set / mode
        if dst.exists():
            for name in ("engine", "harness"):
                if (dst / name).is_dir():
                    os.rmdir(str(dst / name))
            shutil.rmtree(str(dst), onexc=_wipe)
        logs.mkdir(parents=True, exist_ok=True)
        pin_tree(dst / "docs")
        for name in ("engine", "harness"):
            _winapi.CreateJunction(str(ROOT / name), str(dst / name))
        d = dst / "docs"
        print("режим %s | набор %s | пин %s | носитель %s" % (mode, args.set, PIN, patch_name))
        for rel in files:
            align_target(d, rel)
            show_base(d, rel)
        if mode == "patched":
            rc = run(logs, "apply", ["git", "-c", "core.autocrlf=false", "apply", "-p1", "--",
                                     str(BASE / patch_name)], d)
            if rc:
                print(read(logs, "apply")[:600])
                return 1
            for rel in files:
                want = (BASE / ("cand-%s" % args.set) / rel).read_bytes()
                got = (d / rel).read_bytes()
                print("   | %-34s %s (%d Б sha %s)" % (rel, "РАВЕН КАНДИДАТУ" if got == want else "РАЗОШЁЛСЯ",
                                                       len(got), hashlib.sha256(got).hexdigest()[:12]))
        py = sys.executable
        rcs = {}
        rcs["pytest"] = run(logs, "pytest", [py, "-X", "utf8", "-m", "pytest", "tests", "-q"], d)
        rcs["round-tests"] = run(logs, "round-tests",
                                 [py, "-X", "utf8", "-m", "pytest"] + ROUND_TESTS + ["-q"], d)
        rcs["selftest"] = run(logs, "selftest", [py, "-X", "utf8", "distill_jsonl.py", "--selftest"], d)
        rcs["preflight"] = run(logs, "preflight", [py, "-X", "utf8", "distill_jsonl.py", "--preflight"], d)
        rcs["check-links"] = run(logs, "check-links",
                                 [py, "-X", "utf8", "build_manifest.py", "--check-links"], d)
        rcs["check"] = run(logs, "check", [py, "-X", "utf8", "build_manifest.py", "--check"], d)
        rcs["check-budget"] = run(logs, "check-budget",
                                  [py, "-X", "utf8", "build_manifest.py", "--check-budget"], d)
        rcs["privacy"] = run(logs, "privacy", [py, "-X", "utf8", "build_manifest.py", "--privacy"], d)
        rcs["tag-check"] = run(logs, "tag-check", [py, "-X", "utf8", "tag_migrate.py", "--check"], d)
        rcs["tag-selftest"] = run(logs, "tag-selftest", [py, "-X", "utf8", "tag_migrate.py", "--selftest"], d)
        rcs["probe"] = run(logs, "probe", [py, "-X", "utf8", str(BASE / "plan94_r41_nested_probe.py"),
                                           "--tree", str(d), "--tmp", str(dst / "probe")], d)
        out[mode] = {"rc": " ".join("%s=%d" % (k, v) for k, v in rcs.items())}
        out[mode]["pytest"] = (read(logs, "pytest").strip().splitlines() or ["ПУСТО"])[-1]
        out[mode]["round-tests"] = (read(logs, "round-tests").strip().splitlines() or ["ПУСТО"])[-1]
        text = read(logs, "check-links")
        out[mode]["links"] = "строк-носителей %d | %s" % (carrier_of(text), summary_of(text))
        out[mode]["selftest"] = " ;; ".join(
            (read(logs, "selftest").strip().splitlines() or ["ПУСТО"])[-2:])
        out[mode]["preflight"] = " | ".join(
            (read(logs, "preflight").strip().splitlines() or ["ПУСТО"])[-3:])
        out[mode]["tag"] = " | ".join((read(logs, "tag-check").strip().splitlines() or ["ПУСТО"])[-2:])
        out[mode]["probe"] = " ;; ".join((read(logs, "probe").strip().splitlines() or ["ПУСТО"])[:3])
        out[mode]["probe-tail"] = (read(logs, "probe").strip().splitlines() or ["ПУСТО"])[-1]
        for name in ("check-links", "privacy", "selftest", "tag-check", "tag-selftest", "preflight",
                     "check", "check-budget", "round-tests", "probe"):
            tail(read(logs, name), 3)
        print("итог %s:" % mode)
        for k, v in out.get(mode, {}).items():
            print("   %-11s %s" % (k, v))
    if len(modes) == 2:
        print("=== сравнение контролей ===")
        for k in ("rc", "pytest", "round-tests", "links", "selftest", "preflight", "tag", "probe",
                  "probe-tail"):
            a = out.get("control", {}).get(k, "-")
            b = out.get("patched", {}).get(k, "-")
            print("%-12s | контроль: %s" % (k, a))
            print("%-12s | после   : %s" % ("", b))
            print("%-12s | %s" % ("", "СОВПАЛО" if a == b else "РАЗЛИЧИЕ"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
