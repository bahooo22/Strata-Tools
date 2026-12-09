"""Гейты r42: красный контроль на пине, зелёный на слое и живые числа `--preflight` в обоих деревьях.

Что меряет:
1. `carrier` - размер/sha/CR файлов кандидата (носитель собирается `plan94_patch_kit.py`).
2. `build` - два дерева поверх пина `6567ada` через `git archive` + junction `engine`/`harness`:
   `tree-r42-red` (только новый тест, правки `cmd_preflight` НЕТ) и `tree-r42-green` (слой целиком).
3. `red` - pytest нового файла в красном дереве: обязан покраснеть по классу (нет третьего числа),
   а uuid-каталог и канарейка 37 обязаны остаться зелёными (они закрепляют существующее поведение).
4. `green` - pytest нового файла, трёх файлов раунда и всего набора в зелёном дереве.
5. `live` - одна и та же синтетика: строки секций, снятые СВОЕЙ регуляркой по живому корпусу, плюс
   39 строк канона; `LEDGER` подменяется, `cmd_preflight` запускается кодом проверяемого дерева.
   Ожидание: пин даёт «без файлов: 30», слой - «без файлов: 0 | строк леджера с секцией: 30».
6. `gates` - `--selftest`, `--check-budget`, `tag_migrate.py --check` и `--selftest` в зелёном дереве.
7. `baseline` - полный `pytest tests` в дереве пина БЕЗ слоя: тот же TEMP, чтобы отделить слой от среды.

Прогоны `pytest` идут с `TEMP`/`TMP` на `C:/tmp/r42` и своим `--basetemp`: в первом съёме четыре теста
(r35/r32/r38) упали с `OSError: [Errno 28] No space left on device`, потому что `tempfile.gettempdir()`
здесь возвращает `E:\\Temp`, где свободно 3,4 ГБ.

Канон только читается; запись вне дерева не производится.
Вызов: python -X utf8 plan94_r42_gates.py MODE [MODE ...], MODE = carrier|build|red|green|live|gates|all
"""
import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import _winapi

ROOT = pathlib.Path("C:/Projects/Strata-3060Ti")
DOCS = ROOT / "docs"
BASE = pathlib.Path(__file__).resolve().parent
CAND = BASE / "cand-r42"
PIN = "6567ada"
LOGS = BASE / "logs"
PY = sys.executable
NEW_TEST = "tests/test_r42_preflight_sections.py"
FILES = ["distill_jsonl.py", NEW_TEST]
LOGS_DEFAULT = os.path.join(os.path.expanduser("~"), ".qoder", "projects")
RE_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
RE_MISSING = re.compile(r"строк леджера без файлов: (\d+)")
RE_SECTION = re.compile(r"строк леджера с секцией: (\d+)")
RE_OUTSIDE = re.compile(r"каталогов с \.jsonl вне леджера: (\d+)")


def describe(p):
    b = pathlib.Path(p).read_bytes()
    return "%d Б, sha256 %s, CR %d, строк %d" % (
        len(b), hashlib.sha256(b).hexdigest()[:12], b.count(b"\r"), b.count(b"\n"))


def _wipe(func, path, _exc):
    os.chmod(path, 0o600)
    func(path)


def fresh_tree(tag):
    dst = BASE / tag
    if dst.exists():
        for name in ("engine", "harness"):
            if (dst / name).is_dir():
                os.rmdir(str(dst / name))
        shutil.rmtree(str(dst), onexc=_wipe)
    d = dst / "docs"
    r = subprocess.run(["git", "-C", str(DOCS), "archive", "--format=tar", PIN], capture_output=True)
    if r.returncode:
        raise SystemExit("git archive %s rc=%d" % (PIN, r.returncode))
    d.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        try:
            tf.extractall(str(d), filter="data")
        except TypeError:
            tf.extractall(str(d))
    for name in ("engine", "harness"):
        _winapi.CreateJunction(str(ROOT / name), str(dst / name))
    return d


def place(d, rel):
    src = CAND / rel
    if not src.is_file():
        raise SystemExit("НЕТ ФАЙЛА КАНДИДАТА: %s" % src)
    dst = d / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes().replace(b"\r\n", b"\n")
    dst.write_bytes(raw)
    return dst


def run(d, name, args, logs, timeout=1800):
    scratch = pathlib.Path("C:/tmp/r42")
    scratch.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TEMP=str(scratch), TMP=str(scratch))
    if "-m" in args and args[args.index("-m") + 1] == "pytest":
        args = args + ["--basetemp", str(scratch / ("bt-" + name))]
    out = subprocess.run([PY, "-X", "utf8"] + args, cwd=str(d), capture_output=True,
                         timeout=timeout, env=env)
    text = out.stdout.decode("utf-8", "replace") + out.stderr.decode("utf-8", "replace")
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / ("%s.log" % name)).write_text(text, encoding="utf-8", newline="\n")
    tail = [l for l in text.splitlines() if l.strip()][-2:]
    print("%-22s rc=%-3d | %s" % (name, out.returncode, " / ".join(tail)[:190]), flush=True)
    return out.returncode, text


def mode_carrier():
    for rel in FILES:
        print("%-34s %s" % (rel, describe(CAND / rel)))
    return 0


def mode_build():
    red = fresh_tree("tree-r42-red")
    place(red, NEW_TEST)
    green = fresh_tree("tree-r42-green")
    for rel in FILES:
        place(green, rel)
    same = all((red / r).read_bytes() == (green / r).read_bytes() for r in [NEW_TEST])
    print("красное %s\nзелёное %s\nновый тест в обоих побайтово равен: %s" % (describe(red / NEW_TEST),
          describe(green / NEW_TEST), same))
    print("distill в зелёном отличается от красного: %s"
          % ((red / "distill_jsonl.py").read_bytes() != (green / "distill_jsonl.py").read_bytes()))
    return 0 if same else 1


def mode_red():
    d = BASE / "tree-r42-red" / "docs"
    rc, text = run(d, "red-new-test", ["-m", "pytest", NEW_TEST, "-q", "-s", "--no-header"], LOGS)
    fails = re.findall(r"^FAILED \S*::(test_[a-z0-9_]+)", text, re.M)
    print("красный контроль: rc=%d | строка итога: %s | упавшие тесты: %s"
          % (rc, next((l for l in text.splitlines() if " failed" in l or " passed" in l
                       and "failed" not in l), "?"), ",".join(sorted(set(fails)))))
    for t in ("test_uuid_named_catalog_at_depth_one", "test_rows_with_a_section_keep"):
        print("  закреп %s красным НЕ заявлен: %s" % (t, not any(t in f for f in fails)))
    return 0 if rc else 1


def mode_green():
    d = BASE / "tree-r42-green" / "docs"
    run(d, "green-new-test", ["-m", "pytest", NEW_TEST, "-q", "-s", "--no-header"], LOGS)
    run(d, "green-round-tests", ["-m", "pytest", "tests/test_r39_adopt_disksha.py",
                                 "tests/test_r41_nested_scope.py", NEW_TEST, "-q", "-s",
                                 "--no-header"], LOGS)
    run(d, "green-pytest-all", ["-m", "pytest", "tests", "-q", "-s", "--no-header"], LOGS, timeout=2400)
    return 0


def section_rows(root):
    """Секционные области живого корпуса по СВОЕМУ правилу: каталог сеанса и путь от него до цели."""
    out = set()
    for name in sorted(os.listdir(root)):
        cat = os.path.join(root, name)
        if not os.path.isdir(cat):
            continue
        for dp, dn, fn in os.walk(cat):
            dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
            rel = os.path.relpath(dp, cat).replace(os.sep, "/")
            segs = rel.split("/")
            if len(segs) != 2 or segs[1] != "subagents" or not RE_UUID.match(segs[0]):
                continue
            if not any(f.lower().endswith(".jsonl") for f in fn):
                continue
            out.add("%s/%s" % (name, rel))
    return sorted(out)


LIVE_SNIPPET = r"""
import sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + "/tests")
import distill_jsonl as dj
dj.LEDGER = sys.argv[2]
a = type("A", (), {"logs": sys.argv[3]})()
print("RC=%d" % dj.cmd_preflight(a))
"""


def mode_live():
    sections = section_rows(LOGS_DEFAULT)
    canon = json.load(open(DOCS / "meta" / "distill-ledger-2026-12-03.files.json", encoding="utf-8"))
    rows = list(canon["rows"]) + [{"objectId": "logcat-" + s.lower(), "catalog": s} for s in sections]
    mixed = {"counts": canon.get("counts", {}), "rowTemplate": canon.get("rowTemplate", {}), "rows": rows}
    tag = BASE / "live"
    tag.mkdir(parents=True, exist_ok=True)
    led = tag / "ledger-mixed.json"
    led.write_text(json.dumps(mixed, ensure_ascii=False), encoding="utf-8", newline="\n")
    print("синтетика: строк канона %d + секционных %d = %d | файл %s"
          % (len(canon["rows"]), len(sections), len(rows), describe(led)))
    snip = tag / "preflight_probe.py"
    snip.write_text(LIVE_SNIPPET, encoding="utf-8", newline="\n")
    for mode in ("red", "green"):
        d = BASE / ("tree-r42-%s" % mode) / "docs"
        rc, text = run(d, "live-preflight-%s" % mode, [str(snip), str(d), str(led), LOGS_DEFAULT], LOGS)
        m, s, o = RE_MISSING.search(text), RE_SECTION.search(text), RE_OUTSIDE.search(text)
        print("  %-5s | вне леджера %s | без файлов %s | с секцией %s"
              % (mode, o.group(1) if o else "?", m.group(1) if m else "?",
                 s.group(1) if s else "МЕТКИ НЕТ"))
    return 0


def mode_gates():
    d = BASE / "tree-r42-green" / "docs"
    for name, args in (("green-selftest", ["distill_jsonl.py", "--selftest"]),
                       ("green-preflight-canonical", ["distill_jsonl.py", "--preflight"]),
                       ("green-check-budget", ["build_manifest.py", "--check-budget"]),
                       ("green-tag-check", ["tag_migrate.py", "--check"]),
                       ("green-tag-selftest", ["tag_migrate.py", "--selftest"])):
        run(d, name, args, LOGS, timeout=1800)
    return 0


def mode_baseline():
    """Контроль без слоя: чистое дерево пина в тех же условиях (TEMP на C:), ожидание зелёного набора."""
    d = fresh_tree("tree-r42-base")
    run(d, "base-pytest-all", ["-m", "pytest", "tests", "-q", "-s", "--no-header"], LOGS, timeout=2400)
    return 0


MODES = {"carrier": mode_carrier, "build": mode_build, "red": mode_red, "green": mode_green,
         "live": mode_live, "gates": mode_gates, "baseline": mode_baseline}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modes", nargs="*", default=["all"])
    args = ap.parse_args()
    want = list(MODES) if args.modes in ([], ["all"]) else args.modes
    for m in want:
        print("\n=== %s ===" % m, flush=True)
        rc = MODES[m]()
        print("--- %s: rc=%d" % (m, rc), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
