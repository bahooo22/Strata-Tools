# -*- coding: utf-8 -*-
"""Гейты канона e57d028 + цена двойного чтения (условие 3).

Всё читается из живого корпуса через junction `engine`; запись идёт только в tmp/n94r39/price.
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TREE = r"C:\Projects\Strata-3060Ti\tmp\n94r39\wt"
OUT = r"C:\Projects\Strata-3060Ti\tmp\n94r39"
PRICE = os.path.join(OUT, "price")
PY = sys.executable
log = []


def say(s):
    print(s, flush=True)
    log.append(s)


def run(args, timeout=1200):
    t0 = time.time()
    r = subprocess.run(args, cwd=TREE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace"), time.time() - t0


shutil.rmtree(PRICE, ignore_errors=True)
os.makedirs(PRICE, exist_ok=True)
say("дерево %s | engine виден: %s" % (TREE, os.path.isdir(os.path.join(TREE, "..", "engine"))))

say("")
say("=== гейты ===")
for label, args in (
        ("distill --selftest", [PY, "-X", "utf8", "distill_jsonl.py", "--selftest"]),
        ("pytest", [PY, "-X", "utf8", "-m", "pytest", "tests", "-q", "-s"]),
        ("tag --selftest", [PY, "-X", "utf8", "tag_migrate.py", "--selftest"]),
        ("tag --check", [PY, "-X", "utf8", "tag_migrate.py", "--check"]),
        ("manifest --check-budget", [PY, "-X", "utf8", "build_manifest.py", "--check-budget"]),
        ("manifest --preflight", [PY, "-X", "utf8", "build_manifest.py", "--preflight"]),
        ("manifest --privacy", [PY, "-X", "utf8", "build_manifest.py", "--privacy"]),
        ("manifest --check-links", [PY, "-X", "utf8", "build_manifest.py", "--check-links"]),
        ("manifest --check", [PY, "-X", "utf8", "build_manifest.py", "--check"]),
):
    try:
        rc, out, dt = run(args)
    except subprocess.TimeoutExpired:
        say("%-24s | ТАЙМАУТ" % label)
        continue
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    say("%-24s | rc=%d | %.1f c | строк %d" % (label, rc, dt, len(lines)))
    for l in lines[-9:]:
        say("      . %s" % l[:165])

say("")
say("=== цена двойного чтения ===")
root = os.path.join(os.path.expanduser("~"), ".qoder", "projects")
cand = []
for dp, dn, fn in os.walk(root):
    dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
    for f in fn:
        if f.lower().endswith(".jsonl"):
            p = os.path.join(dp, f)
            try:
                cand.append((os.path.getsize(p), p))
            except OSError:
                pass
cand.sort(reverse=True)
say("живой корпус .jsonl: файлов %d | байт %d | наибольшие %s"
    % (len(cand), sum(s for s, _ in cand), [(s, os.path.basename(p)) for s, p in cand[:3]]))
big = cand[0][1] if cand else None
if big:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    hashes = os.path.join(PRICE, "h.txt")
    cards = os.path.join(PRICE, "cards")
    common = [PY, "-X", "utf8", "distill_jsonl.py", "--adopt", "--path", big,
              "--out-root", cards, "--hashes-out", hashes]
    t0 = time.time()
    d = subprocess.run(common + ["--dump-cards", cards], cwd=TREE, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    t_dump = time.time() - t0
    open(hashes, "a", encoding="utf-8").close()
    t1 = time.time()
    p = subprocess.run(common + ["--sidecar", os.path.join(PRICE, "pidx.js"), "--scanned", hashes,
                                 "--ledger-out", os.path.join(PRICE, "ledger.json")],
                       cwd=TREE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    t_adopt = time.time() - t1
    say("файл %d Б: дамп (finalize) %.2f c | запись строки (finalize + disk_sha) %.2f c | дельта %.2f c"
        % (os.path.getsize(big), t_dump, t_adopt, t_adopt - t_dump))
    code = ("import hashlib,sys,time;"
            "sys.path.insert(0,r'%s');import distill_jsonl as dj;"
            "f=dj.catalog_files(r'%s');"
            "t=time.time();r=dj.disk_sha(f);dt=time.time()-t;"
            "print('%%s|%%d|%%d'%%(r[0],r[1],int(dt*1000)))" % (TREE, big))
    r = subprocess.run([PY, "-X", "utf8", "-c", code], cwd=TREE, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    sha, nbytes, ms = r.stdout.decode("utf-8", "replace").strip().split("|")
    say("disk_sha сама: %d Б за %d мс = %.1f МиБ/с | длина %d | rc модуля %d"
        % (int(nbytes), int(ms), int(nbytes) / 1048576.0 / (int(ms) / 1000.0), len(sha), r.returncode))
    for tag in ("10024447264",):
        gb = int(tag)
        say("экстраполяция на counts.jsonlBytes = %d Б: disk_sha ~ %.1f с (при %.1f МиБ/с); "
            "второе чтение того же объёма в штатном прогоне ~ %.1f с (по дельте прогона)"
            % (gb, gb / 1048576.0 / max(int(nbytes) / 1048576.0 / (int(ms) / 1000.0), 0.001),
               gb / 1048576.0 / max(int(nbytes) / 1048576.0 / (int(ms) / 1000.0), 0.001) * 1.0))
    say("ОЦЕНКА, не замер на полном корпусе: файл %.1f МиБ; знаменатель counts.jsonlBytes A не мерил"
        % (os.path.getsize(big) / 1048576.0))
    led = json.load(open(os.path.join(TREE, "meta", "distill-ledger-2026-12-03.files.json"), encoding="utf-8"))
    say("канон, леджер: строк %d | diskSha null %d | не-null %d | минимальная длина не-null %s"
        % (len(led["rows"]), sum(1 for r_ in led["rows"] if r_.get("diskSha") is None),
           sum(1 for r_ in led["rows"] if r_.get("diskSha")),
           sorted({len(str(r_["diskSha"])) for r_ in led["rows"] if r_.get("diskSha")})))
    say("канон, counts: %s" % json.dumps({k: v for k, v in led.get("counts", {}).items()
        if k in ("jsonlBytes", "jsonlFiles", "rows", "objects")}, ensure_ascii=False)[:220])

open(os.path.join(OUT, "gatesR39.txt"), "w", encoding="utf-8").write("\n".join(log) + "\n")
say("\nжурнал: %s" % os.path.join(OUT, "gatesR39.txt"))
