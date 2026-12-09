# -*- coding: utf-8 -*-
"""Цена двойного чтения:Self-contained прогон с экстраполяцией на знаменатель леджера.

Ноги: `finalize` (дамп карточек) и `disk_sha` (второе чтение носителя). Оценка, а не замер полного
корпуса: знаменатель берётся из `counts.jsonlBytes`, скорость - с наибольшего живого файла.
"""
import json
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TREE = r"C:\Projects\Strata-3060Ti\tmp\n94r39\wt"
OUT = r"C:\Projects\Strata-3060Ti\tmp\n94r39\price3"
PY = sys.executable
MIB = 1024 * 1024
os.makedirs(OUT, exist_ok=True)
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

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
big = cand[0][1]
big_bytes = cand[0][0]
live_bytes = sum(s for s, _ in cand)
led = json.load(open(os.path.join(TREE, "meta", "distill-ledger-2026-12-03.files.json"), encoding="utf-8"))
DEN = led["counts"]["jsonlBytes"]
print("наибольший файл %d Б (%.1f МиБ) | корпус %d файлов %d Б | знаменатель counts %d Б"
      % (big_bytes, big_bytes / MIB, len(cand), live_bytes, DEN))


def run(args, timeout=900):
    t0 = time.time()
    r = subprocess.run(args, cwd=TREE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace"), time.time() - t0


hashes = os.path.join(OUT, "h.txt")
cards = os.path.join(OUT, "cards")
common = [PY, "-X", "utf8", "distill_jsonl.py", "--adopt", "--path", big,
          "--out-root", cards, "--hashes-out", hashes]
rc1, o1, t_dump = run(common + ["--dump-cards", cards])
open(hashes, "a", encoding="utf-8").close()
rc2, o2, t_full = run(common + ["--sidecar", os.path.join(OUT, "pidx.js"), "--scanned", hashes,
                                "--ledger-out", os.path.join(OUT, "ledger.json")])
row = next((r for r in json.load(open(os.path.join(OUT, "ledger.json"), encoding="utf-8"))["rows"]
            if r.get("class") == "adopted"), {})
print("дамп-нога (finalize) rc=%d: %.2f c | полная запись rc=%d: %.2f c | дельта %.2f c"
      % (rc1, t_dump, rc2, t_full, t_full - t_dump))
print("строка: jsonlFiles %s | jsonlBytes %s | diskSha %s (длина %d)"
      % (row.get("jsonlFiles"), row.get("jsonlBytes"), row.get("diskSha"),
         len(str(row.get("diskSha") or ""))))

inner = ("import sys,time,hashlib\n"
         "sys.path.insert(0, r'{tree}')\n"
         "import distill_jsonl as dj\n"
         "f = dj.catalog_files(r'{big}')\n"
         "t = time.time(); sha, n = dj.disk_sha(f); dt = time.time() - t\n"
         "chk = hashlib.sha256()\n"
         "for p in f:\n"
         "    with open(p, 'rb') as fh:\n"
         "        for c in iter(lambda: fh.read(4 << 20), b''):\n"
         "            chk.update(c)\n"
         "print(n, len(sha), sha, chk.hexdigest(), round(dt, 3), round(sha != chk.hexdigest()))\n"
        ).format(tree=TREE, big=big)
p = os.path.join(OUT, "own.py")
open(p, "w", encoding="utf-8").write(inner)
r = subprocess.run([PY, "-X", "utf8", p], cwd=TREE, env=env, stdout=subprocess.PIPE,
                   stderr=subprocess.STDOUT)
text = r.stdout.decode("utf-8", "replace").strip()
print("disk_sha + независимый пересчёт: %s" % text[:300])
parts = text.split()
n = int(parts[0])
ln = int(parts[1])
equal = parts[3] == parts[2]
dt = float(parts[4])
rate = (n / MIB) / dt
rate_own = (n / MIB) / (dt * 1.0)
delta_rate = (n / MIB) / max(t_full - t_dump, 0.001)
t_dump_rate = (n / MIB) / t_dump
print("\nскорости: disk_sha %.1f МиБ/с за %.2f c | независимый посчёт равный: %s (длина %d) | "
      "дельта прогона как отдельная нога %.1f МиБ/с | finalize-нога %.1f МиБ/с"
      % (rate, dt, "да" if equal else "НЕТ", ln, delta_rate, t_dump_rate))
print("ЭКСТРАПОЛЯЦИЯ на знаменатель %d Б (%.0f МиБ):" % (DEN, DEN / MIB))
print("   finalize ~ %.0f с | второй проход (disk_sha) ~ %.0f с | прирост +%.1f %% | всего ~ %.0f с"
      % (DEN / MIB / t_dump_rate, DEN / MIB / rate, 100.0 * (DEN / MIB / rate) / (DEN / MIB / t_dump_rate),
         DEN / MIB / t_dump_rate + DEN / MIB / rate))
print("   на живой корпус %d Б: второй проход ~ %.0f с" % (live_bytes, live_bytes / MIB / rate))
print("ОЦЕНКА: снята на одном файле %.1f ГиБ; полный корпус не читался ни разу" % (big_bytes / 1024 ** 3))
