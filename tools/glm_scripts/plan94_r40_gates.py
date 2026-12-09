"""Приёмка раунда 40: изолированное дерево пина, наложение носителя, гейты «до» и «после».

Канон читается, но не меняется: дерево пина раскрывается через `git archive` в
`tmp/r38w0/tree-<set>-<mode>`, `engine` и `harness` подвешиваются junction-ами. Копия рабочего
дерева для контроля непригодна: оно несёт незакоммиченную пересъёмку слоя аудита, отчего краснеют
`pytest` и `--check` независимо от раунда. `git archive` даёт рабочие формы (CRLF для незапиненных
text-целей, LF для запиненных `eol=lf`), то есть эквивалент checkout пина.

Контроль обязателен: красные `--privacy` и `--check-links` должны совпасть с контролем, иначе
красный приписывается раунду. Строка `carrier` мерит инвариант носителя: число строк «БИТАЯ ЦЕЛЬ»
до и после правки равное, а классы в сумме дают общий счётчик.

Запуск: python plan94_r38_gates.py --set links|uuid [--only control|patched]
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
PIN = os.environ.get("R40_PIN", "e57d028")
CR = bytes([13])
# Цели раунда лежат в каноне в форме LF, конвертация checkout для них не нужна.
CRLF_FORMS = set()
SETS = {
    "objectid": ("PATCH-r40-ledger-object-id.diff",
                 ["distill_jsonl.py", "tests/test_r40_objectid_mtime.py"]),
}


def work_form(rel):
    """Байты цели так, как их видит рабочее дерево канона: CRLF только для CRLF_FORMS."""
    r = subprocess.run(["git", "-C", str(DOCS), "show", "%s:%s" % (PIN, rel)], capture_output=True)
    if r.returncode:
        raise SystemExit("НЕТ БЛОБА БАЗЫ: %s:%s" % (PIN, rel))
    raw = r.stdout
    if rel in CRLF_FORMS and not raw.count(CR):
        raw = raw.replace(b"\n", b"\r\n")
    return raw


def align_target(d, rel):
    """Приводит цель изолированного дерева к форме, против которой собран носитель.

    Носитель пишется по рабочей форме канона, потому что именно к ней применяется `git apply`, а
    `git archive` даёт для незапиненных целей CRLF независимо от того, в какой форме файл лежит в
    рабочем дереве. Расхождение печатается числами, чтобы приёмка видела подмену формы.
    """
    p = d / rel
    if not p.is_file():
        return
    got, want = p.read_bytes(), work_form(rel)
    if got != want:
        print("  форма %s: дерево %d Б CR %d -> база носителя %d Б CR %d"
              % (rel, len(got), got.count(CR), len(want), want.count(CR)))
        p.write_bytes(want)


def _wipe(func, path, _exc):
    os.chmod(path, 0o600)
    func(path)


def pin_tree(dst_docs):
    r = subprocess.run(["git", "-C", str(DOCS), "archive", "--format=tar", PIN],
                       capture_output=True)
    if r.returncode:
        raise SystemExit("git archive rc=%d: %s" % (
            r.returncode, r.stderr.decode("utf-8", "replace")[:300]))
    dst_docs.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        try:
            tf.extractall(str(dst_docs), filter="data")
        except TypeError:
            tf.extractall(str(dst_docs))


def show_base(d, rel):
    b = (d / rel).read_bytes()
    print("  база %s %d Б CR %d sha12 %s" % (rel, len(b), b.count(CR),
                                             hashlib.sha256(b).hexdigest()[:12]))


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


def summary_of(text):
    return next((l for l in text.splitlines() if l.startswith("цели ссылок")), "НЕТ СТРОКИ")


def carrier_of(text):
    return sum(1 for l in text.splitlines() if l.startswith("БИТАЯ ЦЕЛЬ"))


def stale_probe(logs, d, py, out):
    """Живая приёмка пункта: отставшая строка реестра в изолированном дереве.

    Правка форма-исправна (ключ из словаря, кап не превышен), поэтому структурный `--check --no-fp`
    на ней зелёный, а полный `--check` краснеет и обязан назвать путь. Канон не трогается: правка
    делается в дереве, снятом с пина через `git archive`.
    """
    reg_p, cat_p = d / "article-tags.json", d / "tag-catalog.json"
    reg = json.loads(reg_p.read_bytes().decode("utf-8"))
    keys = sorted((json.loads(cat_p.read_bytes().decode("utf-8")).get("tags") or {}).keys())
    victim = next((p for p, row in sorted(reg.get("tags", {}).items()) if row), None)
    if not victim or not keys:
        out["stale"] = "ОТКАЗ: нет пути или ключа словаря для правки"
        print("  " + out["stale"])
        return
    pick = next((k for k in keys if k not in reg["tags"][victim]), keys[0])
    before = list(reg["tags"][victim])
    reg["tags"][victim] = [pick]
    reg_p.write_bytes((json.dumps(reg, ensure_ascii=False, indent=1, sort_keys=True)
                       + "\n").encode("utf-8"))
    rc_nofp = run(logs, "tag-nofp-stale", [py, "-X", "utf8", "tag_migrate.py", "--check", "--no-fp"], d)
    rc_fp = run(logs, "tag-fp-stale", [py, "-X", "utf8", "tag_migrate.py", "--check"], d)
    text = read(logs, "tag-fp-stale")
    out["stale"] = ("путь %s: %s -> %s | структурно rc=%d | с пересъёмкой rc=%d | имя пути в "
                    "выводе: %s" % (victim, before, [pick], rc_nofp, rc_fp,
                                    "да" if victim in text else "НЕТ"))
    print("  " + out["stale"])
    tail(text, 4)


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
        align_target(d, files[0])
        show_base(d, files[0])
        if mode == "patched":
            rc = run(logs, "apply", ["git", "-c", "core.autocrlf=false", "apply", "-p1",
                                     "--", str(BASE / patch_name)], d)
            if rc:
                print(read(logs, "apply")[:400])
                return 1
            for rel in files:
                want = (BASE / ("cand-%s" % args.set) / rel).read_bytes()
                got = (d / rel).read_bytes()
                print("   | %-26s %s (%d Б sha %s)" % (rel, "РАВЕН КАНДИДАТУ" if got == want
                                                       else "РАЗОШЁЛСЯ", len(got),
                                                       hashlib.sha256(got).hexdigest()[:12]))
        py = sys.executable
        rcs = {}
        rcs["pytest"] = run(logs, "pytest", [py, "-X", "utf8", "-m", "pytest", "tests", "-q"], d)
        rcs["check-links"] = run(logs, "check-links",
                                 [py, "-X", "utf8", "build_manifest.py", "--check-links"], d)
        rcs["check"] = run(logs, "check", [py, "-X", "utf8", "build_manifest.py", "--check"], d)
        rcs["check-budget"] = run(logs, "check-budget",
                                  [py, "-X", "utf8", "build_manifest.py", "--check-budget"], d)
        rcs["selftest"] = run(logs, "selftest", [py, "-X", "utf8", "distill_jsonl.py", "--selftest"], d)
        rcs["privacy"] = run(logs, "privacy", [py, "-X", "utf8", "build_manifest.py", "--privacy"], d)
        rcs["tag-check"] = run(logs, "tag-check", [py, "-X", "utf8", "tag_migrate.py", "--check"], d)
        rcs["tag-selftest"] = run(logs, "tag-selftest",
                                  [py, "-X", "utf8", "tag_migrate.py", "--selftest"], d)
        if args.set == "uuid":
            rcs["driver"] = run(logs, "driver", [py, "-X", "utf8", str(BASE / "r38_uuid_driver.py")], d)
        if args.set == "objectid":
            rcs["adopt"] = run(logs, "adopt", [py, "-X", "utf8", str(BASE / "plan94_r40_adopt_probe.py"),
                                               "--tree", str(d), "--tmp", str(dst / "probe")], d)
        out[mode] = {"rc": " ".join("%s=%d" % (k, v) for k, v in rcs.items())}
        out[mode]["pytest"] = (read(logs, "pytest").strip().splitlines() or ["ПУСТО"])[-1]
        text = read(logs, "check-links")
        out[mode]["links"] = "строк-носителей %d | %s" % (carrier_of(text), summary_of(text))
        out[mode]["selftest"] = (read(logs, "selftest").strip().splitlines() or ["ПУСТО"])[-1]
        out[mode]["tag"] = " | ".join((read(logs, "tag-check").strip().splitlines() or ["ПУСТО"])[-2:])
        if args.set == "uuid":
            out[mode]["driver"] = (read(logs, "driver").strip().splitlines() or ["НЕТ ПРОГОНА"])[-1]
        if args.set == "objectid":
            out[mode]["adopt"] = " ;; ".join((read(logs, "adopt").strip().splitlines() or ["ПУСТО"])[:6])
        if args.set == "fixed" and mode == "patched":
            stale_probe(logs, d, py, out[mode])
        for name in ("check-links", "privacy", "selftest", "driver", "tag-check", "tag-selftest",
                     "adopt"):
            tail(read(logs, name), 3)
        print("итог %s:" % mode)
        for k, v in out.get(mode, {}).items():
            print("   %-9s %s" % (k, v))
    if len(modes) == 2:
        print("=== сравнение контролей ===")
        for k in ("rc", "pytest", "links", "selftest", "driver", "tag", "stale", "adopt"):
            a = out.get("control", {}).get(k, "-")
            b = out.get("patched", {}).get(k, "-")
            print("%-9s | контроль: %s" % (k, a))
            print("%-9s | после : %s" % ("", b))
            print("%-9s | %s" % ("", "СОВПАЛО" if a == b else "РАЗЛИЧИЕ"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
