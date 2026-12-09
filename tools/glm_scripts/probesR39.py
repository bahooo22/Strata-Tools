# -*- coding: utf-8 -*-
"""Пробы N по r39: контроль базы 1978944, независимая мерка конкатенации, пустой каталог,
чувствительность за пределом 1 МиБ, идемпотентность строки леджера.

Мерка не вызывает функций проверяемого модуля: отбор файлов и sha256 считаются собственным кодом,
--adopt запускается подпроцессом нужного дерева, все записи уходят в tmp.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PY = sys.executable
BASE = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp\wt"          # пин 1978944 (база носителя)
CANON = r"C:\Projects\Strata-3060Ti\tmp\n94r39\wt"           # канон e57d028 (со слоем)
HERE = r"C:\Projects\Strata-3060Ti\tmp\n94r39"
TMP = os.path.join(HERE, "probe-out")
CATALOG_A = os.path.join(os.path.expanduser("~"), ".qoder", "projects",
                         "E--eXample-Documents-Source-Github-Tezam-Parser-scan-internet")
LEDGER_REL = os.path.join("meta", "distill-ledger-2026-12-03.files.json")
PAD = 1024 * 1024
log = []


def say(s):
    print(s, flush=True)
    log.append(s)


def own_files(path):
    if not os.path.isdir(path):
        return [path]
    out = []
    for dp, dn, fn in os.walk(path):
        dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
        for f in fn:
            if f.lower().endswith(".jsonl"):
                out.append(os.path.join(dp, f))
    return sorted(out)


def own_sha(files):
    d = hashlib.sha256()
    tot = 0
    for f in files:
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(4 << 20), b""):
                d.update(chunk)
                tot += len(chunk)
    return d.hexdigest(), tot


def run_adopt(tree, target, tmp, extra=()):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    tag = hashlib.sha256(os.path.abspath(target).encode("utf-8")).hexdigest()[:8] + ("-".join(extra)[:12] if extra else "")
    hashes = os.path.join(tmp, "hashes-%s.txt" % tag)
    cards = os.path.join(tmp, "cards-%s" % tag)
    ledger = os.path.join(tmp, "ledger-%s.json" % tag)
    common = [PY, "-X", "utf8", "distill_jsonl.py", "--adopt", "--path", target,
              "--out-root", cards, "--hashes-out", hashes] + list(extra)
    dump = subprocess.run(common + ["--dump-cards", cards], cwd=tree, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not os.path.isfile(hashes):
        open(hashes, "w", encoding="utf-8").write("")
    p = subprocess.run(common + ["--sidecar", os.path.join(tmp, "pidx-%s.js" % tag),
                                 "--scanned", hashes, "--ledger-out", ledger],
                       cwd=tree, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = dump.stdout.decode("utf-8", "replace") + "\n" + p.stdout.decode("utf-8", "replace")
    obj = hashlib.sha256(os.path.abspath(target).encode("utf-8")).hexdigest()[:16]
    data = json.load(open(ledger, encoding="utf-8")) if os.path.isfile(ledger) else {}
    row = next((r for r in data.get("rows", []) if r.get("objectId") == obj), None)
    return p.returncode, row, text, data, obj, ledger


def errline(text):
    for l in text.strip().splitlines():
        if any(k in l for k in ("Traceback", "Error", "ОТКАЗ", "error")):
            return l.strip()[:150]
    return ""


# ---------- 1. Контроль базы: что делал слой ДО ----------
say("=== 1. контроль на базе 1978944 (tmp/n94r38fp/wt) ===")
tb = os.path.join(TMP, "base")
shutil.rmtree(tb, ignore_errors=True)
os.makedirs(tb, exist_ok=True)
src = open(os.path.join(BASE, "distill_jsonl.py"), encoding="utf-8").read()
i = src.find("def disk_sha")
say("база, disk_sha: " + src[i:i + 340].replace("\n", " | ")[:330])
i2 = src.find("def cmd_adopt")
say("база, cmd_adopt имеет catalog_files: %s ; вызывает finalize(a.path: %s"
    % ("catalog_files" in src[i2:i2 + 900], "finalize(a.path" in src[i2:i2 + 900]))
filesA = own_files(CATALOG_A)
rc, row, text, data, obj, lp = run_adopt(BASE, CATALOG_A, tb)
say("база, --adopt каталогом: rc=%d | строка: %s | ошибка: %s"
    % (rc, "нет" if row is None else json.dumps(row, ensure_ascii=False)[:120], errline(text)))
say("база, файл леджера создан: %s" % os.path.isfile(lp))
rc2, row2, text2, data2, obj2, lp2 = run_adopt(BASE, filesA[0], tb)
say("база, --adopt одним файлом: rc=%d | diskSha=%s (длина %d) | jsonlFiles=%s | jsonlBytes=%s"
    % (rc2, (row2 or {}).get("diskSha"), len(str((row2 or {}).get("diskSha") or "")),
       (row2 or {}).get("jsonlFiles"), (row2 or {}).get("jsonlBytes")))
own, ownb = own_sha([filesA[0]])
say("база, независимая конкатенация этого файла: %s... (64), байт %d | совпала с записью: %s"
    % (own[:16], ownb, (row2 or {}).get("diskSha") == own))
say("база, запись равна префиксу конкатенации до 16 знаков: %s"
    % (str((row2 or {}).get("diskSha") or "") == own[:16]))
d1 = hashlib.sha256()
with open(filesA[0], "rb") as fh:
    d1.update(fh.read(PAD))
say("база, sha(first 1 MiB)[:16] = %s | записано = %s | равно: %s"
    % (d1.hexdigest()[:16], (row2 or {}).get("diskSha"), d1.hexdigest()[:16] == str((row2 or {}).get("diskSha") or "")))
led = json.load(open(os.path.join(BASE, LEDGER_REL), encoding="utf-8"))
nulls = sum(1 for r in led["rows"] if r.get("diskSha") is None)
say("база, леджер: строк %d | diskSha null: %d | не-null: %s"
    % (len(led["rows"]), nulls, sorted({str(r.get("diskSha"))[:20] for r in led["rows"] if r.get("diskSha")})))
say("база, objectId в каноне-шаблоне: %s" % json.dumps({k: v for k, v in led["rowTemplate"].items()
    if k in ("objectId", "diskSha", "catalog", "newestMtime")}, ensure_ascii=False)[:300])

# ---------- 2. Канон со слоем ----------
say("")
say("=== 2. канон e57d028 (tmp/n94r39/wt) ===")
tc = os.path.join(TMP, "canon")
shutil.rmtree(tc, ignore_errors=True)
os.makedirs(tc, exist_ok=True)
ownA, ownAb = own_sha(filesA)
say("каталог A: файлов %d | байт %d | конкатенация %s" % (len(filesA), ownAb, ownA))
rc, row, text, data, obj, lp = run_adopt(CANON, CATALOG_A, tc)
say("слой, --adopt каталогом: rc=%d | jsonlFiles=%s (мерка %d) | jsonlBytes=%s (мерка %d) | "
    "diskSha=%s (длина %d) | равно мерке: %s"
    % (rc, (row or {}).get("jsonlFiles"), len(filesA), (row or {}).get("jsonlBytes"), ownAb,
       (row or {}).get("diskSha"), len(str((row or {}).get("diskSha") or "")),
       (row or {}).get("diskSha") == ownA))
say("слой, class=%s | episodesSeen=%s | newestMtime=%s | строк в леджере %d (база %d)"
    % ((row or {}).get("class"), (row or {}).get("episodesSeen"), (row or {}).get("newestMtime"),
       len(data.get("rows", [])), len(led["rows"])))
rc2, row2, text2, data2, obj2, lp2 = run_adopt(CANON, CATALOG_A, tc)
say("слой, повтор того же каталога: rc=%d | diskSha равна прежнему: %s | строк в леджере %d | "
    "дублей objectId: %d" % (rc2, (row2 or {}).get("diskSha") == (row or {}).get("diskSha"),
                             len(data2.get("rows", [])),
                             len(data2.get("rows", [])) - len({r.get("objectId") for r in data2.get("rows", [])})))
rc3, row3, text3, data3, obj3, lp3 = run_adopt(CANON, filesA[0], tc)
say("слой, --adopt одним файлом: rc=%d | objectId %s (каталог дал %s) | diskSha=%s (длина %d) | "
    "равно мерке файла: %s | строк стало %d"
    % (rc3, obj3, obj, (row3 or {}).get("diskSha"), len(str((row3 or {}).get("diskSha") or "")),
       (row3 or {}).get("diskSha") == own_sha([filesA[0]])[0], len(data3.get("rows", []))))

# пустой каталог
empty = os.path.join(tc, "empty-cat")
os.makedirs(empty, exist_ok=True)
r = subprocess.run([PY, "-X", "utf8", "distill_jsonl.py", "--adopt", "--path", empty,
                    "--ledger-out", os.path.join(tc, "ledger-empty.json")],
                   cwd=CANON, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
say("слой, пустой каталог: rc=%d | вывод: %s" % (r.returncode, r.stdout.decode("utf-8", "replace").strip()[:120]))
# каталог без .jsonl, но с другим файлом
open(os.path.join(empty, "readme.md"), "w", encoding="utf-8").write("нет носителя\n")
r = subprocess.run([PY, "-X", "utf8", "distill_jsonl.py", "--adopt", "--path", empty,
                    "--ledger-out", os.path.join(tc, "ledger-empty.json")],
                   cwd=CANON, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
say("слой, каталог с одним .md: rc=%d | вывод: %s" % (r.returncode, r.stdout.decode("utf-8", "replace").strip()[:120]))

# ---------- 3. чувствительность за пределом 1 МиБ ----------
say("")
say("=== 3. носитель больше 1 МиБ: байты за старым пределом ----------")
cat = os.path.join(tc, "projects", "E--synthetic-n")
os.makedirs(cat, exist_ok=True)
sys.path.insert(0, os.path.join(CANON, "tests"))
sys.path.insert(0, CANON)
from test_jsonl_distill import episode_records  # noqa: E402
sys.path.pop(0)
sys.path.pop(0)
for name in ("s1.jsonl", "s2.jsonl"):
    blob = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in episode_records())
    pad = "\n" + json.dumps({"type": "system", "note": "a" * PAD}) + "\n" if name == "s1.jsonl" else ""
    open(os.path.join(cat, name), "w", encoding="utf-8", newline="\n").write(blob + pad)
f1 = os.path.join(cat, "s1.jsonl")
size1 = os.path.getsize(f1)
rc, row, text, data, obj, lp = run_adopt(CANON, cat, tc)
first = (row or {}).get("diskSha")
pre16 = hashlib.sha256(open(f1, "rb").read(PAD) + open(os.path.join(cat, "s2.jsonl"), "rb").read()).hexdigest()[:16]
say("синтетика: байт %d (s1 = %d > 1 МиБ) | rc=%d | diskSha=%s (длина %d) | равно моей конкатенации: %s"
    % (sum(os.path.getsize(os.path.join(cat, x)) for x in os.listdir(cat)), size1, rc, first,
       len(str(first or "")), first == own_sha(own_files(cat))[0]))
say("синтетика, префикс старого носителя (первые 1 МиБ s1 + s2)[:16] = %s | совпал с новой записью: %s"
    % (pre16, pre16 == str(first or "")[:16]))
tail = open(f1, "rb").read()[-40:]
open(f1, "ab").write(b"\n" + json.dumps({"type": "system", "note": "TAIL-CHANGE-AFTER-1MIB"}) .encode("utf-8") + b"\n")
rc, row2, text2, data2, obj2, lp2 = run_adopt(CANON, cat, tc)
say("синтетика после дописки ХВОСТА (за 1 МиБ): diskSha %s -> %s | изменилась: %s | байт %d -> %d"
    % (str(first)[:12], str(row2.get("diskSha"))[:12], row2.get("diskSha") != first,
       (row or {}).get("jsonlBytes"), row2.get("jsonlBytes")))
say("синтетика: старая мера (sha первых 1 МиБ)[:16] до и после хвоста: %s / %s | одинаково: %s"
    % (pre16, hashlib.sha256(open(f1, "rb").read(PAD) + open(os.path.join(cat, "s2.jsonl"), "rb").read()).hexdigest()[:16],
       pre16 == hashlib.sha256(open(f1, "rb").read(PAD) + open(os.path.join(cat, "s2.jsonl"), "rb").read()).hexdigest()[:16]))
# порядок обхода: переименование меняет хеш (конкатенация упорядочена)
say("синтетика: моя конкатенация по sorted(обход) = %s... | записано = %s... | порядок значим: %s"
    % (own_sha(own_files(cat))[0][:12], str(row2.get("diskSha"))[:12],
       own_sha(own_files(cat)[::-1])[0] != own_sha(own_files(cat))[0]))
keep = open(f1, "rb").read()[:size1]
open(f1, "wb").write(keep)
say("s1 обрезан до %d байт: %s" % (size1, os.path.getsize(f1) == size1))

open(os.path.join(HERE, "probesR39.txt"), "w", encoding="utf-8").write("\n".join(log) + "\n")
say("\nжурнал: %s" % os.path.join(HERE, "probesR39.txt"))
