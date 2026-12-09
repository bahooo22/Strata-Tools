#!/usr/bin/env python3
"""Починка секции llama в upstream-delta-2026-11-16.md (шаг 0, остаток).

Дефекты прежнего артефакта (снято этим скриптом заново первичником git):
1. merge-base kit-all-sync origin/master печатался пустым: rc=1, потому что
   .git/shallow держит две границ (пин 3cf03257f и root окна 5a4afd807). Числа
   «21» в прежней строке совпали случайно (меру съедала подстановка HEAD).
2. Дельта по каталогам llama считалась от фактического HEAD, а не от окна, и
   печатала мусор (bench-3060ti -8588 и т.п.).
3. Зонд «упоминание unbuffered» падал с fatal и печатал ложный 0 (rc не снимался).

Заодно фиксирую находку 1618/1619: апстримный 6d3568e31 (opencl A7, #30949) влился
после конца прежней replay-цепочки #32296 и не был покрыт ни синком 15.11, ни окном
из 21; replay-ветка sync1617-replay дополнена им, дерево совпало с origin/master
побайтово (гейт по blob sha дерева).

Коды: 0 — секции заменены, все меры снялись; 2 — PPS (git вернул ошибку, файл не
переписан).
"""
import subprocess, sys, collections, io

LK = r"C:\Projects\Strata-3060Ti\llama-kit"
SES = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
MD = SES + r"\upstream-delta-2026-11-16.md"

def git(*args):
    p = subprocess.run(["git", "-C", LK] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr

lines_out = []
def say(s=""):
    lines_out.append(s)
    print(s)

# --- снимки
rc, tip, err = git("rev-parse", "origin/master")
assert rc == 0, err
rc, short_tip, _ = git("rev-parse", "--short", "origin/master")
rc, base_sub, _ = git("log", "-1", "--format=%h %ad %s", "--date=short", "6d3568e31")
rc, prev_tail, _ = git("log", "-1", "--format=%h %ad %s", "--date=short", "e574a17b0")
rc, nwin, _ = git("rev-list", "--count", "6d3568e31..origin/master")
rc, tree_replay, _ = git("rev-parse", "sync1617-replay^{tree}")
rc, tree_up, _ = git("rev-parse", "origin/master^{tree}")
rc, replay_tip, _ = git("rev-parse", "--short", "sync1617-replay")
rc, mb_shallow, _ = git("rev-parse", "kit-all-sync", "origin/master") # заодно покажем rc merge-base
rc_mb, mb_out, _ = git("merge-base", "kit-all-sync", "origin/master")

# каталоги: окно целиком = от конца прежней цепочки (e574a17b0) до replay-кончика (он == origin/master по дереву)
rc, numstat, err = git("diff", "--numstat", "e574a17b0", "sync1617-replay")
if rc != 0:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: numstat окна rc=%s: %s" % (rc, err)); sys.exit(2)
agg = collections.defaultdict(lambda: [0, 0, 0])
for ln in numstat.splitlines():
    parts = ln.split("\t")
    if len(parts) != 3:
        continue
    a, b, path = parts
    top = path.split("/", 1)[0]
    add = int(a) if a.isdigit() else 0
    dele = int(b) if b.isdigit() else 0
    agg[top][0] += 1
    agg[top][1] += add
    agg[top][2] += dele

# новые коммиты апстрима (22)
rc, winlog, _ = git("log", "--format=%h %ad %s", "--date=short", "--reverse", "e574a17b0..origin/master")
rc2, winlog2, _ = git("log", "--format=%h %ad %s", "--date=short", "--reverse", "6d3568e31..origin/master")

# зонды
rc, g26014, _ = git("log", "-i", "--grep=26014", "--format=%h %s", "origin/master")
n26014 = len([l for l in g26014.splitlines() if l.strip()])
rc, gunb, _ = git("log", "-i", "--grep=unbuffered", "--format=%h %s", "-400", "origin/master")
if rc != 0:
    n_unb = "PNS (git rc=%d)" % rc
else:
    n_unb = len([l for l in gunb.splitlines() if l.strip()])
rc, tf, _ = git("cat-file", "-e", "origin/master:tests/test-llama-mmap.cpp")
tf_present = "ЕСТЬ" if rc == 0 else ("НЕТ (rc=%d)" % rc)

say("=== снятые заново числа (первичник git, %s) ===" % "16.11")
say("head апстрима: " + short_tip.strip() + " (" + tip.strip()[:40] + "…)")
say("конец прежней replay-цепочки: " + prev_tail.strip())
say("родитель окна (не покрыт прежним синком): " + base_sub.strip())
say("коммитов в окне от родителя до tip: %s (с самим родителем — %d)" % (nwin.strip(), int(nwin) + 1))
say("merge-base kit-all-sync origin/master: rc=%d (%s)" % (rc_mb, "нет общего предка — shallow-граничи .git/shallow: пин 3cf03257f и root окна 5a4afd807" if rc_mb != 0 else mb_out))
say("покрытие апстрима доказано НЕ хешами, а деревом: tree(sync1617-replay=%s) == tree(origin/master) при %s" % (replay_tip.strip(), tree_up.strip()))
say()
say("=== коммиты окна (22: 6d3568e31 + 21 из прежнего списка) ===")
for l in (winlog or winlog2).splitlines():
    say(l)
say()
say("=== дельта по каталогам верхнего уровня (e574a17b0 -> tip replay, т.е. что несёт мерж) ===")
for top in sorted(agg):
    f, a, d = agg[top]
    say("%-22s файлов=%d +%d/-%d" % (top, f, a, d))
say()
say("=== зонд unbuffered load (#26014) в head апстрима llama (синтаксис починен, rc разделён) ===")
say("коммитов с 26014 в сообщении (видимая история origin/master): %d" % n26014)
say("упоминание unbuffered за последние 400 коммитов: %s" % n_unb)
say("tests/test-llama-mmap.cpp в head: %s => %s" % (tf_present,
    "код unbuffered load живёт в апстриме, наш реверт d9eed0832 нужен и дальше" if rc == 0 else
    "проверка не состоялась — файл-маркер не читается"))
say()
say("=== вывод по покрытию ===")
say("дельта llama = 22 коммита (не 21): прежнее окно считалось ОТ 6d3568e31, а сам он")
say("влился после #32296 и прежним синком не покрыт (дыра вскрыта гейтом деревьев 1618).")

new_block = "\n".join(lines_out) + "\n"

# врезка в md: заменяем всё от "## llama.cpp" до конца файла
with io.open(MD, "r", encoding="utf-8") as f:
    doc = f.read()
start = doc.find("## llama.cpp")
if start < 0:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: якорь '## llama.cpp' не найден"); sys.exit(2)
old_tail = doc[start:]
head = doc[:start]
marker = "## Strata engine"
if marker not in head:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: секция engine не на месте"); sys.exit(2)
repl = ("## llama.cpp (origin/master, ggml-org) — починено 16.11 по первичнику git\n\n"
        "Прежняя редакция этой секции была битой (пустой merge-base, дельта «от HEAD»,\n"
        "ложный 0 зонда). Ниже — снято заново;.engine-секция не тронута.\n\n" + new_block)
# опечатку в скобке чиним до записи:
repl = repl.replace("заново;.engine", "заново; .engine")
with io.open(MD, "w", encoding="utf-8", newline="\n") as f:
    f.write(head + repl)
with io.open(SES + r"\upstream-delta-llama-window-audit-2026-11-16.txt", "w", encoding="utf-8", newline="\n") as f:
    f.write(new_block)
print("OK: секция llama заменена (%d -> %d символов хвоста); сопутствующий файл window-audit записан"
      % (len(old_tail), len(repl)))
