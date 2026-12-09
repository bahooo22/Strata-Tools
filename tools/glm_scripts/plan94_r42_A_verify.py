"""Проверка A по раунду r41+r42: носитель, изолированные деревья, синтетический `--preflight`.

Свои съёмки, не пересказ H: снимок пина `6567ada` через `git archive` с
`-c core.autocrlf=false`, наложение носителя r42, побайтова сверка с файлами кандидата,
затем быстрый прогон тестов раунда и `--selftest`, и отдельная проба `cmd_preflight`
на синтетическом леджере с секционной строкой на двух деревьях (база / слой).

Запуск: python -X utf8 plan94_r42_A_verify.py [--with-tests]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = r"C:/Projects/Strata-3060Ti/docs"
CARRIER = r"C:/Projects/Strata-3060Ti/tmp/r42w0/PATCH-r42-preflight-sections.diff"
CAND = r"C:/Projects/Strata-3060Ti/tmp/r42w0/cand-r42"
PIN = "6567ada"
TARGETS = ["distill_jsonl.py", "tests/test_r42_preflight_sections.py"]
EXPECT = {
    "distill_jsonl.py": (195152, "45ac9257c124", 3279),
    "tests/test_r42_preflight_sections.py": (7646, "cd41d4e36559", 133),
}


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def snap(dst):
    if os.path.exists(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    p = subprocess.run(["git", "-C", REPO, "-c", "core.autocrlf=false", "archive",
                        "--format=zip", PIN], capture_output=True)
    assert p.returncode == 0, p.stderr[:300]
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        z.extractall(dst)
    for link, real in (("engine", r"C:/Projects/Strata-3060Ti/engine"),
                       ("harness", r"C:/Projects/Strata-3060Ti/harness")):
        j = os.path.join(os.path.dirname(dst), link)
        if not os.path.exists(j):
            subprocess.run(["cmd", "/c", "mklink", "/J", j, real], capture_output=True)


def report(label, tree):
    for t in TARGETS:
        fp = os.path.join(tree, t)
        if not os.path.exists(fp):
            print("  %-38s НЕТ ФАЙЛА" % t)
            continue
        b = open(fp, "rb").read()
        size, want, lines = EXPECT[t]
        cr = b.count(b"\r")
        ok = "РАВЕН" if (len(b) == size and sha12(b) == want and cr == 0) else "РАСХОЖДЕНИЕ"
        print("  %-38s %s %d Б sha %s строк %d CR %d (ожидалось %d/%s/%d)"
              % (t, ok, len(b), sha12(b), b.count(b"\n"), cr, size, want, lines))
        c = os.path.join(CAND, t)
        if os.path.exists(c):
            same = open(c, "rb").read() == b
            print("      побайтова с кандидатом H: %s" % same)


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=dict(os.environ, TEMP=r"C:/tmp/r42a",
                                                 TMP=r"C:/tmp/r42a"))
    out = ((p.stdout or "").strip() + "\n" + (p.stderr or "").strip()).strip()
    tail = [l for l in out.splitlines() if l.strip()][-1:] or ["нет вывода"]
    return p.returncode, tail[0][:150]


def synthetic(tree, tag):
    """Проба `cmd_preflight` на синтетике с одной секционной строкой леджера."""
    root = os.path.join(tree, "..", "probe-" + tag)
    root = os.path.abspath(root)
    if os.path.exists(root):
        shutil.rmtree(root, ignore_errors=True)
    uuid = "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d"
    os.makedirs(os.path.join(root, "E--alpha"))
    os.makedirs(os.path.join(root, "projects", uuid, "subagents"))
    for fp in (os.path.join(root, "E--alpha", "session.jsonl"),
               os.path.join(root, "projects", uuid, "subagents", "agent-a.jsonl")):
        open(fp, "w", encoding="utf-8").write('{"role":"user","content":"probe"}\n')
    ledger = os.path.join(root, "ledger.json")
    json.dump({"counts": {"catalogsTotal": 2, "catalogsWithJsonl": 2,
                          "catalogsWithoutJsonl": 0, "jsonlFiles": 2, "jsonlBytes": 66},
               "rows": [{"objectId": "logcat-e--alpha", "catalog": "E--alpha"},
                        {"objectId": "logcat-projects/%s/subagents" % uuid,
                         "catalog": "projects/%s/subagents" % uuid}]},
              open(ledger, "w", encoding="utf-8"))
    sys.path.insert(0, tree)
    for m in [k for k in list(sys.modules) if k == "distill_jsonl"]:
        del sys.modules[m]
    import distill_jsonl as dj
    dj.LEDGER = ledger
    buf = []
    real_print = print

    class NS:
        logs = root

    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dj.cmd_preflight(NS())
    sys.path.remove(tree)
    line = [l for l in buf.getvalue().splitlines() if "вне леджера" in l]
    real_print("  проба %s: rc=%s | %s" % (tag, rc, line[0] if line else "СТРОКА МЕРЫ НЕ НАПЕЧАТАНА"))
    return line[0] if line else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-tests", action="store_true")
    a = ap.parse_args()
    os.makedirs(r"C:/tmp/r42a", exist_ok=True)
    base = os.path.abspath(os.path.join(HERE, "tree-A-base", "docs"))
    green = os.path.abspath(os.path.join(HERE, "tree-A-green", "docs"))
    snap(base)
    print("база: снимок пина %s" % PIN)
    report("база", base)
    synthetic(base, "base")
    g = os.path.join(HERE, "tree-A-green")
    if os.path.isdir(g):
        shutil.rmtree(g, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "tree-A-base"), g, symlinks=True)
    p = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-p1", CARRIER],
                       cwd=green, capture_output=True, text=True)
    print("наложение носителя в копии: rc=%s %s" % (p.returncode, (p.stderr or "")[:120]))
    report("слой", green)
    synthetic(green, "green")
    cr = open(CARRIER, "rb").read()
    print("носитель: %d Б sha %s CR %d строк %d" % (len(cr), sha12(cr), cr.count(b"\r"),
                                                     cr.count(b"\n")))
    if a.with_tests:
        os.makedirs(r"C:/tmp/r42a/pt", exist_ok=True)
        for label, args in (("новый тест", ["-q", "-s", "--basetemp", "C:/tmp/r42a/pt/r42",
                                            "tests/test_r42_preflight_sections.py"]),
                            ("тесты трёх раундов", ["-q", "-s", "--basetemp", "C:/tmp/r42a/pt/rounds",
                                                    "tests/test_r39_adopt_disksha.py",
                                                    "tests/test_r41_nested_scope.py",
                                                    "tests/test_r42_preflight_sections.py"])):
            rc, tail = run([sys.executable, "-X", "utf8", "-m", "pytest"] + args, cwd=green)
            print("%-20s rc=%s | %s" % (label, rc, tail))
        rc, tail = run([sys.executable, "-X", "utf8", "distill_jsonl.py", "--selftest"], cwd=green)
        print("%-20s rc=%s | %s" % ("selftest", rc, tail))


if __name__ == "__main__":
    main()
