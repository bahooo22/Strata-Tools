"""Шестой съём N по статусу A (раунды 20-24): сверка отпечатков, цепочки и трёх якорей.

Переиспользует канон glm/scripts/sent_prompt_restore.py (доставка) и
plan94_axis_margin_measure.js (ось по очкам); свою JS-мерку префиксов не дублирует -
префиксный census снимается тем же vm-способом, что и plan94_prefix_priority_control_measure.js.
Прогон: python -X utf8 n94_r24_status_check.py [docsDir]  ->  печать таблиц в stdout.
"""

import difflib
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")

GLM = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-04_session/log-distill-94"
NODE = "C:/Users/eXample/AppData/Local/Programs/nodejs/node.exe"
MARGIN = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/plan94_axis_margin_measure.js"
DOCS = sys.argv[1] if len(sys.argv) > 1 else "C:/Projects/Strata-3060Ti/docs"
WTPY = "C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py"
WTTEST = "C:/Projects/Strata-3060Ti/tmp/distill94-wt/tests/test_jsonl_distill.py"

CLAIM = {
    "carrier_log": (GLM + "/r24-recon-A/A-acceptance-r24-carrier.log", 5336, "9e53ec832cab"),
    "recon_log": (GLM + "/r24-recon-A/A-r24-recon.log", 3569, "33dbbae72782"),
    "letter_H": (GLM + "/r24-recon-A/letter-to-H-94-r20-r24-verdicts.md", 15861, "f8102d5ea4d3"),
    "letter_N": (GLM + "/r24-recon-A/letter-to-N-94-r20-r24-status.md", 4925, "199039b057b0"),
    "patch_r24": (GLM + "/r24-print-safe-addendum/PATCH-print-safe-r24.diff", 827, "da6be8d3e785"),
    "artifact_r23": (GLM + "/r23-signal5-form/distill_jsonl.after-r23.py", 163982, "5cb29ec8df44"),
    "artifact_r24": (GLM + "/r24-print-safe-addendum/distill_jsonl.after-r24.py", 163993, "50c0c136ecbe"),
}


def fp(path):
    raw = open(path, "rb").read()
    return len(raw), hashlib.sha256(raw).hexdigest()[:12], raw.count(b"\r"), len(raw.splitlines()), raw


def sec(title):
    print("\n" + "=" * 14, title)


print("== 1. отпечатки против заявленных ==")
data = {}
for name, (path, size, sha) in CLAIM.items():
    if not os.path.exists(path):
        print("  %-13s НЕТ ФАЙЛА %s" % (name, path))
        continue
    n, h, cr, lines, raw = fp(path)
    data[name] = raw
    ok = "СОВПАЛО" if (n == size and h == sha) else "РАСХОЖДЕНИЕ"
    print("  %-13s %d Б %s CR %d строк %d | заявлено %d Б %s | %s" % (name, n, h, cr, lines, size, sha, ok))

sec("2. цепочка носителя r23 -> r24 -> r23 (моя независимая реконструкция)")
tmp = tempfile.mkdtemp(prefix="n94r24_")
try:
    for mode in ("fwd", "rev"):
        base = "artifact_r23" if mode == "fwd" else "artifact_r24"
        dst = "distill_jsonl.py"
        open(os.path.join(tmp, dst), "wb").write(data[base])
        open(os.path.join(tmp, "p.diff"), "wb").write(data["patch_r24"])
        args = ["git", "-c", "core.autocrlf=false", "apply"] + (["-R"] if mode == "rev" else []) + ["p.diff"]
        rc = subprocess.run(args, cwd=tmp, capture_output=True).returncode
        got = open(os.path.join(tmp, dst), "rb").read()
        want = "artifact_r24" if mode == "fwd" else "artifact_r23"
        print("  %-4s rc=%d | %d Б %s | побайтово равен %s: %s"
              % (mode, rc, len(got), hashlib.sha256(got).hexdigest()[:12], want, got == data[want]))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

sec("3. drift живого дерева против артефакта r24")
if os.path.exists(WTPY):
    n, h, cr, lines, raw = fp(WTPY)
    print("  живой WT: %d Б %s CR %d строк %d | артефакт r24: %d Б | дельта %+d Б"
          % (n, h, cr, lines, len(data["artifact_r24"]), n - len(data["artifact_r24"])))
    a = data["artifact_r24"].decode("utf-8", "replace").split("\n")
    b = raw.decode("utf-8", "replace").split("\n")
    adds = dels = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        dels += (i2 - i1) if tag in ("replace", "delete") else 0
        adds += (j2 - j1) if tag in ("replace", "insert") else 0
    print("  строк: добавлено %d | удалено %d" % (adds, dels))
    os.makedirs(tmp, exist_ok=True)
    open(os.path.join(tmp, "distill_jsonl.py"), "wb").write(raw)
    open(os.path.join(tmp, "p.diff"), "wb").write(data["patch_r24"])
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--check", "p.diff"],
                       cwd=tmp, capture_output=True)
    print("  apply --check патча r24 против живого: rc=%d %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[:70].replace("\n", " ")))
    shutil.rmtree(tmp, ignore_errors=True)

sec("4. три находки формы: якоря на носителе r24 и в живом дереве")
carrier = data["artifact_r24"].decode("utf-8").split("\n")
live = open(WTPY, encoding="utf-8").read().split("\n") if os.path.exists(WTPY) else []


def where(lines, needle, limit=6):
    return [i for i, l in enumerate(lines, 1) if needle in l][:limit]


print("  card_defects: r24 %s | живой %s" % (where(carrier, "def card_defects"), where(live, "def card_defects")))
print("  cmd_check:    r24 %s | живой %s" % (where(carrier, "def cmd_check("), where(live, "def cmd_check(")))
print("  cmd_check_titles: r24 %s | живой %s" % (where(carrier, "def cmd_check_titles"), where(live, "def cmd_check_titles")))
print("  share = :     r24 %s | живой %s" % (where(carrier, "share = "), where(live, "share = ")))
print("  «Схема хода»: r24 %s | живой %s" % (where(carrier, "Схема хода"), where(live, "Схема хода")))
print("  строка r24:2262 = %s" % carrier[2261].strip()[:96])
s = carrier.index("def card_defects(text):") + 1
body = "\n".join(carrier[s - 1:s + 60])
print("  «Схема хода» внутри card_defects: %s | BLOCK_NAMES: %s" % ("Схема хода" in body, where(carrier, "BLOCK_NAMES =", 3)))
i = where(carrier, "def cmd_check(")[0]
print("  «Схема хода» в первых 120 строках cmd_check: %s" % ("Схема хода" in "\n".join(carrier[i - 1:i + 119])))
if os.path.exists(WTTEST):
    tl = open(WTTEST, encoding="utf-8").read().split("\n")
    print("  assert в тесте: локи %s | строка: %s" % (where(tl, "Схема хода", 4), tl[219].strip()[:96]))

sec("5. census существующих pathPrefixes (носитель - канон glm/scripts/plan94_prefix_priority_control_measure.js)")
CTRL = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/plan94_prefix_priority_control_measure.js"
out = subprocess.run([NODE, CTRL, DOCS], capture_output=True)
try:
    d = json.loads(out.stdout.decode("utf-8"))
    c = d["existingPrefixCensus"]
    print("  осей %d | префиксов %d | статей под ними %d из %d" % (c["axes"], c["prefixes"], c["total"], d["records"]))
    print("  по осям: %s" % json.dumps(c["per"], ensure_ascii=False))
    print("  под префиксами ДВУХ НОВЫХ осей: %d | CR файла projects.js: %d"
          % (d["t1_reachability"]["docsUnderNewPrefixes"], d["projectsFileCR"]))
    scope = d["t3_priceOnLiveCorpus"]
    for key in ("prioNewOnly безновыхосей", "prioAll безновыхосей", "prioAllInclOther безновыхосей"):
        print("  scope-цена %-28s переходов %d" % (key, scope[key]["changed"]))
except Exception as exc:
    print("  РАСХОЖДЕНИЕ: разбор вывода не состоялся:", exc, out.stderr.decode("utf-8", "replace")[:120])

sec("6. пересъём оси по очкам (канон glm/scripts/plan94_axis_margin_measure.js)")
out = subprocess.run([NODE, MARGIN, DOCS], capture_output=True)
try:
    d = json.loads(out.stdout.decode("utf-8"))
    for k, v in d["marginHeadToHead"].items():
        print("  %-10s кандидатов %d | выигрышей %d | ничьих %d | проигрышей %d"
              % (k, v["candidates"], v["wins"], v["ties"], v["loses"]))
    print("  база: strata %s | other %s | записей %s | откат корректен: %s"
          % (d["baseDist"].get("strata"), d["baseDist"].get("other"), d["records"], d["rollbackOk"]))
except Exception as exc:
    print("  РАСХОЖДЕНИЕ: разбор вывода не состоялся:", exc)

sec("7. снимок живого дерева и журнала (дрейф внутри хода)")
for p in [WTPY, WTTEST]:
    if os.path.exists(p):
        n, h, cr, lines, _ = fp(p)
        print("  %s: %d Б %s CR %d строк %d" % (os.path.basename(p), n, h, cr, lines))
print("  первый снимок distill_jsonl.py в этом ходе: 165 954 Б 700d68bb6083 (2 839 строк) ~06:44Z")
EVT = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl"
n, h, cr, lines, raw = fp(EVT)
recs = [l for l in raw.decode("utf-8", "replace").split("\n") if l.strip()]
print("  журнал: %d Б %s | записей %d | CR %d" % (n, h, len(recs), cr))
