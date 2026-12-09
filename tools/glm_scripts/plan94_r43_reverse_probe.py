"""Живой зонд обратного перехода `--adopt` (r43): вложенная цель -> каталог -> снова вложенная.

Канон не трогается: карточки, сайдекар и леджер пишутся в E:/tmp/r43/. Читается только база леджера и
живой корпус логов. Шаги гоняются в одном процессе и связываются через `dj.LEDGER`: у `--adopt` нет
входного флага леджера, он всегда читает модульную константу и пишет в `--ledger-out`, поэтому без
перестановки указателя второй шаг стартует от базы, а не от результата первого (это и есть граница
живой связки, а не дефект перехода).

На каждом шаге печатается rc, число строк до и после, поля затронутых строк и сверка `diskSha` с
независимой конкатенацией носителя своей области.

Запуск: PYTHONUTF8=1 python -X utf8 plan94_r43_reverse_probe.py
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import distill_jsonl as dj  # noqa: E402

BASE_LEDGER = os.path.join(DOCS, "meta", "distill-ledger-2026-12-03.files.json")
CAT = r"C:/Users/eXample/.qoder/projects/C--Users-eXample-Documents-Qoder-2026-11-24-9289e731"
UUID = "9289e731-4043-4d6e-a553-ff092478d611"
NESTED = os.path.join(CAT, UUID, "subagents")
WORK = pathlib.Path(r"E:/tmp/r43")
PRIVACY_MARKS = ('"thinking"', "tool_result", "humanInput")
NS = dj.ledger_object_id("%s/%s/subagents" % (os.path.basename(CAT), UUID))
TP = dj.ledger_object_id(os.path.basename(CAT))
WORK.mkdir(parents=True, exist_ok=True)


def sha_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def independent(path):
    files = []
    if os.path.isdir(path):
        for dp, dn, fn in os.walk(path):
            dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
            files += [os.path.join(dp, f) for f in fn if f.lower().endswith(".jsonl")]
    else:
        files = [path]
    digest, total = hashlib.sha256(), 0
    for fp in sorted(files):
        b = pathlib.Path(fp).read_bytes()
        digest.update(b)
        total += len(b)
    return digest.hexdigest(), total, len(sorted(files))


def rows_of(ledger):
    return json.loads(pathlib.Path(ledger).read_text(encoding="utf-8"))["rows"]


def pick(rows, obj):
    hit = [r for r in rows if r["objectId"] == obj]
    return hit[0] if len(hit) == 1 else None


def step(tag, target, prev_ledger):
    box = WORK / tag
    box.mkdir(parents=True, exist_ok=True)
    cards, hashes = box / "cards", box / "hashes.txt"
    led, side = box / "ledger-out.json", box / "process-index.js"
    for stale in (led, side, hashes):
        if stale.exists():
            stale.unlink()
    dj.LEDGER = str(prev_ledger or BASE_LEDGER)
    common = ["--path", target, "--out-root", str(box), "--hashes-out", str(hashes)]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc_dump = dj.main(["--adopt", "--dump-cards", str(cards)] + common)
        listed = [l.split()[0] for l in hashes.read_text(encoding="utf-8").splitlines() if l.strip()] if hashes.exists() else []
        on_disk = sorted(cards.rglob("*.md"))
        leaks = sum(1 for p in on_disk for m in PRIVACY_MARKS if m in p.read_text(encoding="utf-8", errors="replace"))
        rc = dj.main(["--adopt", "--scanned", str(hashes), "--sidecar", str(side), "--ledger-out", str(led)] + common)
    out = buf.getvalue().strip().splitlines()
    before, after = rows_of(dj.LEDGER), rows_of(led) if led.exists() else []
    print("== %s: цель %s" % (tag, os.path.relpath(target, os.path.dirname(CAT))))
    print("   дамп rc=%d | карточек в отметке %d, на диске %d | отметка подмножество дампа: %s | маркеров приватности %d"
          % (rc_dump, len(listed), len(on_disk), bool(listed) and set(listed) <= {sha_file(p) for p in on_disk}, leaks))
    print("   adopt rc=%d | строк леджера до %d после %d" % (rc, len(before), len(after)))
    for line in out[-3:]:
        print("   | %s" % line[:170])
    for obj in (NS, TP):
        r = pick(after, obj)
        if r:
            print("   строка %s -> %s | catalog=%s | файлов %d байт %d diskSha %s карточек %d"
                  % (obj, "есть", r["catalog"], r["jsonlFiles"], r["jsonlBytes"], (r["diskSha"] or "")[:12],
                     len(r.get("chunks") or [])))
    return led, after


print("база: строк %d | каталожная строка уже в базе: %s | вложенная: %s"
      % (len(rows_of(BASE_LEDGER)), pick(rows_of(BASE_LEDGER), TP) is not None,
         pick(rows_of(BASE_LEDGER), NS) is not None))
n_sha, n_bytes, n_files = independent(NESTED)
t_sha, t_bytes, t_files = independent(CAT)
print("независимый посчёт: вложенная %d файлов %d Б sha %s | каталог %d файлов %d Б sha %s"
      % (n_files, n_bytes, n_sha[:12], t_files, t_bytes, t_sha[:12]))

led1, a1 = step("s1-nested", NESTED, None)
led2, a2 = step("s2-catalog", CAT, led1)
led3, a3 = step("s3-nested-again", NESTED, led2)
n1, t2 = pick(a1, NS), pick(a2, TP)
n3, t3 = pick(a3, NS), pick(a3, TP)
print("== сводка обратного перехода")
print("   строк: шаг1 %d, шаг2 %d, шаг3 %d (прирост после повтора той же цели: %+d)"
      % (len(a1), len(a2), len(a3), len(a3) - len(a2)))
print("   вложенная строка: шаг1 %s, шаг3 %s, побайтово равна шагу1 %s"
      % (n1 is not None, n3 is not None, n1 == n3))
print("   каталожная строка: шаг2 %s, после шага3 не тронута %s" % (t2 is not None, t2 == t3))
print("   diskSha вложенной == независимой конкатенации: %s" % (bool(n1) and n1["diskSha"] == n_sha))
print("   diskSha каталога == независимой конкатенации: %s" % (bool(t2) and t2["diskSha"] == t_sha))
print("   секция вложенной сохранена: %s | каталог без секции: %s"
      % (bool(n3) and n3["catalog"].endswith("/subagents"), bool(t3) and "/" not in t3["catalog"]))
print("   инвариант logcat-<catalog>: вложенная %s, каталог %s"
      % (bool(n3) and dj.ledger_object_id(n3["catalog"]) == n3["objectId"],
         bool(t3) and dj.ledger_object_id(t3["catalog"]) == t3["objectId"]))
print("   носители не перепутаны: вложенная %d файла, каталог %d файла -> строки %s"
      % (n1 and n1["jsonlFiles"], t2 and t2["jsonlFiles"],
         "раздельные" if (n1 and t2 and n1["jsonlFiles"] == n_files and t2["jsonlFiles"] == t_files) else "смешаны"))
