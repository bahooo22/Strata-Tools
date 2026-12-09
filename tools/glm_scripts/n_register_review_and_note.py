# -*- coding: utf-8 -*-
"""Регистрация вердикта N: скан -> review -> страховка журнала -> нота -> validate.

Канонический носитель: параметры задаются флагами, чтобы каждый раунд не плодил копию меры.
Нота читается дословно из файла (--note-file, финальный LF снимается) или строится по шаблону.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ap = argparse.ArgumentParser()
ap.add_argument("--track", default="C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox")
ap.add_argument("--task", default="LOG-DISTILL-94")
ap.add_argument("--report", default="")
ap.add_argument("--report-rel", default="")
ap.add_argument("--note-file", default="")
ap.add_argument("--out", default="E:/tmp/n94r38/register.out")
ap.add_argument("--verdict", default="CODE_APPROVED")
ap.add_argument("--prefix", default="N")
a = ap.parse_args()

TRACK = Path(a.track)
WF = "C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py"
TASK = a.task
REPORT = Path(a.report) if a.report else TRACK / "docs/workflow/tasks/LOG-DISTILL-94/REVIEW_REPORT-94-r36-37-N.md"
REPORT_REL = a.report_rel or "docs/workflow/tasks/LOG-DISTILL-94/REVIEW_REPORT-94-r36-37-N.md"
JOURNAL = TRACK / "docs/workflow/events.jsonl"
LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT = Path(a.out)
OUT.parent.mkdir(parents=True, exist_ok=True)


def sha12(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


log = []


def say(s):
    log.append(s)
    print(s)


def records():
    raw = JOURNAL.read_bytes()
    return [x for x in raw.split(b"\n") if x.strip()], raw


# 1. Скан отчёта до любых действий
rc, out, err = run([sys.executable, LEAK, "--prose", str(REPORT)])
say("leakcheck report rc=%d" % rc)
if out.strip():
    say(out.strip()[:1200])
if err.strip():
    say("stderr: " + err.strip()[:400])
if rc != 0:
    say("ПРЕКРАЩАЮ: отчёт не чист")
    OUT.write_text("\n".join(log), encoding="utf-8")
    sys.exit(1)

rs = REPORT.stat().st_size
rp = sha12(REPORT)
say("отчёт: %d Б, sha12 %s, строк %d" % (rs, rp, len(REPORT.read_text(encoding="utf-8").splitlines())))

# 2. Снимок журнала до + страховка
recs_before, raw_before = records()
n_before = len(recs_before)
backup = JOURNAL.parent / ("events-backup-%s%d-pre.jsonl" % (a.prefix, n_before))
shutil.copyfile(JOURNAL, backup)
say("журнал до: %d записей, %d Б, CR %d" % (n_before, len(raw_before), raw_before.count(b"\r")))
say("страховка: %s (%d Б, равна = %s)" % (backup.name, backup.stat().st_size, backup.read_bytes() == raw_before))

# 3. Регистрация review. У подкоманды нет флага --actor: авторity зашит в ARTIFACT_AUTHORS (REVIEW_REPORT = N).
rc, out, err = run([sys.executable, WF, "review", "--repo", str(TRACK), "--task-id", TASK,
                    "--verdict", a.verdict, "--report", REPORT_REL])
say("review rc=%d" % rc)
say(out.strip()[:900])
if err.strip():
    say("stderr: " + err.strip()[:600])
if rc != 0:
    OUT.write_text("\n".join(log), encoding="utf-8")
    sys.exit(2)

# 4. Нота: номер = фактический индекс следующей записи
note_no = n_before + 1
if a.note_file:
    note_file = Path(a.note_file)
    note = note_file.read_text(encoding="utf-8").rstrip("\n")
    say("нота взята дословно из %s (%d знаков)" % (note_file.name, len(note)))
else:
    note = (
        "N: вердикт по раундам 36 и 37 зарегистрирован - CODE_APPROVED на пине c66770b. Отчёт "
        "REVIEW_REPORT-94-r36-37-N.md (%d Б, %s). Неподвижная точка снята моей меркой: записей tags с "
        "расхождением 0 из 1004, article-tags.review.json побайтово равен пересъёмке (9b7cdc43f0dc), "
        "остальные три артефакта отличаются только штампом (3 байта). Блоб держит tag_assigns 2852, "
        "origins auto 2532, inherited 44, manual 276 и обе новые позиции: topic:acceptance и "
        "topic:upstream. Предполёт не молчит при потере: четыре пробы дают rc=1 со словом РАСХОЖДЕНИЕ, "
        "отсутствующий или пустой блок counts даёт rc=2, равенство даёт rc=0; живой прогон rc=0 при росте "
        "на 1 файл и 451 089 743 байта (знаменатель живой - каталог логов растёт от наших сеансов). Гейты "
        "на финальных байтах: selftest 79, TAGS OK 1004 / 165 / 45, PAYLOAD OK 1069 из 1234, бюджет rc=0 "
        "при равенстве диска и LF-нормы, distill --selftest PASS, privacy rc=1 на 1222 маркерах, links "
        "rc=1 на 46 битых целях, pytest 195 passed за 84.73 с (у A 77,19 с на том же наборе). Носители "
        "PATCH-r32, PATCH-r32b, PATCH-r33 canonical ложатся без флагов и дают деревья, равные коммитам "
        "90b673fd1c8c, e19850daf9ec, 9996c1987d43 - находка раздела 6 прежнего отчёта снята. Парность "
        "таксономии после сведения 48 на 45: сирот 0, пустых ключей 0, STRATA_TAGS равна словарю. "
        "Расхождения ведения: INTEGRATION_REPORT в письме ad447c40f19a против слота af07d7d3fae0, журнал "
        "%d записей на снимок письма против 523. Границы: витрина и engine не тронуты, push не "
        "выполнялся, форма карточки, партия переносов и пункт (ё) не рецензированы."
        % (rs, rp, n_before)
    )
    note_file = Path("E:/tmp/n94r38/note-r3637.md")
    note_file.write_text(note + "\n", encoding="utf-8")
rc, out, err = run([sys.executable, LEAK, "--prose", str(note_file)])
say("leakcheck nota rc=%d" % rc)
if out.strip():
    say(out.strip()[:800])
if rc != 0:
    say("ПРЕКРАЩАЮ: нота не чиста, регистрация уже сделана - починить ноту отдельно")
    OUT.write_text("\n".join(log), encoding="utf-8")
    sys.exit(3)

rc, out, err = run([sys.executable, WF, "event", "--repo", str(TRACK), "--task-id", TASK,
                    "--type", "doc-note", "--actor", "N", "--note", note])
say("event rc=%d" % rc)
say(out.strip()[:500])
if err.strip():
    say("stderr: " + err.strip()[:500])

# 5. Проверка: запись на месте, номер верен, паритет ноты с носителем
recs_after, raw_after = records()
idx = None
for i, line in enumerate(recs_after, start=1):
    try:
        obj = json.loads(line.decode("utf-8"))
    except Exception:
        continue
    if obj.get("actor") == "N" and obj.get("note") == note:
        idx = i
say("журнал после: %d записей (было %d), ожиданный номер %d, фактический индекс %s"
    % (len(recs_after), n_before, note_no, idx))
say("префикс-инвариант: страховка равна префиксу = %s"
    % raw_after.startswith(raw_before))
last = json.loads(recs_after[-1].decode("utf-8"))
say("последняя запись: actor %s | event %s | time %s" % (last.get("actor"), last.get("event"), last.get("time")))
post_backup = JOURNAL.parent / ("events-backup-%s%d-post.jsonl" % (a.prefix, len(recs_after)))
shutil.copyfile(JOURNAL, post_backup)
say("страховка после: %s (%d Б)" % (post_backup.name, post_backup.stat().st_size))

# 6. validate + обратное чтение state.json
rc, out, err = run([sys.executable, WF, "validate", "--repo", str(TRACK), "--task-id", TASK])
say("validate rc=%d" % rc)
say(out.strip()[:900])
if err.strip():
    say("stderr: " + err.strip()[:400])

state = json.loads((TRACK / "docs/workflow/state.json").read_text(encoding="utf-8"))
t = state["tasks"][TASK]
rv = t.get("review", {})
art = t.get("artifacts", {}).get("REVIEW_REPORT", {})
say("review.verdict = %s | reviewer = %s | критериев истинно: %d из %d"
    % (rv.get("verdict"), rv.get("reviewer"), sum(1 for v in rv.get("criteria", {}).values() if v is True), len(rv.get("criteria", {}))))
say("review.report = %s" % rv.get("report"))
say("artifacts.REVIEW_REPORT: автор %s | статус %s | sha12 %s | слот-файл %s"
    % (art.get("author"), art.get("status"), str(art.get("sha256", ""))[:12], art.get("path")))
say("три отпечатка: файл %s | слот %s | запись в state %s"
    % (rp, str(art.get("sha256", ""))[:12], "равны" if str(art.get("sha256", ""))[:12] == rp else "РАСХОЖДЕНИЕ"))
say("note parity: нота в журнале равна носителю без финального LF = %s"
    % (last.get("note") == note_file.read_text(encoding="utf-8").rstrip("\n")))
say("gate = %s" % (t.get("gate") or t.get("level") or "?"))

OUT.write_text("\n".join(log), encoding="utf-8")
say("\nжурнал операций сохранён: %s" % OUT)
