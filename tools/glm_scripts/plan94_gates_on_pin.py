"""Съём N по раундам 36/37: штатные гейты плюс независимые красные контроли предполёта.

Красные контроли снимаются импортом модуля и подменой ledger_control в памяти (боевой леджер
и исходники не трогаются): отсутствующий счётчик обязан дать rc=2, а уменьшенный - rc=1 со
словом РАСХОЖДЕНИЕ, то есть потеря носителей отличима от совпадения.
"""
import io
import os
import subprocess
import sys
import time

DOCS = "C:/Projects/Strata-3060Ti/docs"
PY = [sys.executable, "-X", "utf8"]
OUT = []


def say(s):
    OUT.append(s)
    print(s)


def run(label, args, keep=6):
    t0 = time.time()
    p = subprocess.run(PY + args, cwd=DOCS, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    dt = time.time() - t0
    lines = [l for l in text.splitlines() if l.strip()]
    say("\n### %s :: %s" % (label, " ".join(args)))
    say("rc=%d | строк вывода %d | %.1f с" % (p.returncode, len(lines), dt))
    for l in lines[-keep:]:
        say("   " + l[:150])
    return p.returncode, text


say("пин: " + subprocess.run(["git", "-C", DOCS, "rev-parse", "--short", "HEAD"],
                             stdout=subprocess.PIPE).stdout.decode().strip())
say("время: " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " (UTC)")

run("tag_migrate --selftest", ["tag_migrate.py", "--selftest"], 4)
rc, text = run("tag_migrate --check", ["tag_migrate.py", "--check"], 8)
say("   строки с числами: " + " || ".join(
    l.strip()[:90] for l in text.splitlines() if "1004" in l or "45" in l)[:400])
run("build_manifest --check", ["build_manifest.py", "--check"], 6)
run("build_manifest --check-budget", ["build_manifest.py", "--check-budget"], 6)
run("distill --selftest", ["distill_jsonl.py", "--selftest"], 5)
run("privacy", ["build_manifest.py", "--privacy"], 5)
run("check-links", ["build_manifest.py", "--check-links"], 8)

sys.path.insert(0, DOCS)
os.chdir(DOCS)
import distill_jsonl as dj  # noqa: E402


class Args:
    logs = dj.DEFAULT_LOGS


def probe(name, patch):
    orig = dj.ledger_control
    dj.ledger_control = patch
    try:
        buf = io.StringIO()
        old, sys.stdout = sys.stdout, buf
        try:
            rc = dj.cmd_preflight(Args())
        finally:
            sys.stdout = old
        rows = [l for l in buf.getvalue().splitlines() if l.strip()]
        print("\n### красный контроль: %s" % name)
        print("rc=%d" % rc)
        for l in rows[-7:]:
            print("   " + l[:150])
    finally:
        dj.ledger_control = orig


print("\n=== боевой предполёт (живой леджер) ===")
rc, text = run("distill --preflight", ["distill_jsonl.py", "--preflight"], 10)

real = dj.ledger_control()
say("\nсчётчики живого леджера: " + ", ".join("%s=%s" % (k, real[1].get(k)) for k in dj.LEDGER_COUNT_KEYS.values()))


def make(mut):
    def f(path=None):
        data, counts = real
        counts = dict(counts)
        mut(counts)
        return data, counts
    return f


probe("нет одного счётчика (jsonlBytes)", make(lambda c: c.pop("jsonlBytes")))
probe("bytes уменьшен на 1 (теряем носитель)", make(lambda c: c.update({"jsonlBytes": int(c["jsonlBytes"]) - 1})))
probe("counts пуст", lambda path=None: (real[0], {}))

open("E:/tmp/n94r38/gates.out", "w", encoding="utf-8").write("\n".join(OUT) + "\n")
