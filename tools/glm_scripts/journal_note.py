# -*- coding: utf-8 -*-
"""Регистрационная нота трека: скан -> страховка -> workflow.py event -> сверка -> validate.

Канонический носитель для всех раундов: параметры флагами, чтобы каждый раунд не плодил копию меры.
Нота читается дословно из файла (--note-file, финальный LF снимается), запись ищется в журнале по
равенству текста, а не по позиции.

Вызов:
    python -X utf8 journal_note.py --actor A --note-file НОТА.md [--prefix A] [--type doc-note]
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
ap.add_argument("--actor", required=True)
ap.add_argument("--type", default="doc-note")
ap.add_argument("--note-file", required=True)
ap.add_argument("--prefix", default="")
ap.add_argument("--wf", default="C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py")
ap.add_argument("--leak", default="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
a = ap.parse_args()

TRACK = Path(a.track)
JOURNAL = TRACK / "docs/workflow/events.jsonl"
NOTE_FILE = Path(a.note_file)
PREFIX = a.prefix or a.actor.upper()


def run(args):
    r = subprocess.run(args, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def records():
    raw = JOURNAL.read_bytes()
    return [x for x in raw.split(b"\n") if x.strip()], raw


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


note = NOTE_FILE.read_text(encoding="utf-8").rstrip("\n")
rc, out, err = run([sys.executable, a.leak, "--prose", str(NOTE_FILE)])
print("leakcheck nota rc=%d%s" % (rc, "" if rc == 0 else " -> " + out.strip()[:600]))
if rc != 0:
    sys.exit(1)

before, raw_before = records()
n_before = len(before)
backup = JOURNAL.parent / ("events-backup-%s%d-pre.jsonl" % (PREFIX, n_before))
shutil.copyfile(JOURNAL, backup)
print("журнал до: %d записей | %d Б | CR %d | sha12 %s"
      % (n_before, len(raw_before), raw_before.count(b"\r"), sha12(raw_before)))
print("страховка до: %s (%d Б, равна = %s)"
      % (backup.name, backup.stat().st_size, backup.read_bytes() == raw_before))

rc, out, err = run([sys.executable, a.wf, "event", "--repo", str(TRACK), "--task-id", a.task,
                   "--type", a.type, "--actor", a.actor, "--note", note])
print("event rc=%d | %s" % (rc, out.strip()[:400]))
if err.strip():
    print("stderr: " + err.strip()[:400])
if rc != 0:
    sys.exit(2)

after, raw_after = records()
idx = None
for i, line in enumerate(after, 1):
    try:
        obj = json.loads(line.decode("utf-8"))
    except Exception:
        continue
    if obj.get("actor") == a.actor and obj.get("note") == note:
        idx = i
post = JOURNAL.parent / ("events-backup-%s%d-post.jsonl" % (PREFIX, len(after)))
shutil.copyfile(JOURNAL, post)
last = json.loads(after[-1].decode("utf-8"))
print("журнал после: %d записей (было %d) | %d Б | CR %d | sha12 %s"
      % (len(after), n_before, len(raw_after), raw_after.count(b"\r"), sha12(raw_after)))
print("фактический индекс ноты %s | ожиданный %d | последняя запись actor=%s event=%s"
      % (idx, n_before + 1, last.get("actor"), last.get("event")))
print("префикс-инвариант: страховка равна префиксу = %s" % raw_after.startswith(raw_before))
print("паритет ноты: журнал == файл без финального LF = %s | нота %d знаков"
      % (last.get("note") == note, len(note)))
print("страховка после: %s (%d Б)" % (post.name, post.stat().st_size))

rc, out, err = run([sys.executable, a.wf, "validate", "--repo", str(TRACK), "--task-id", a.task])
print("validate rc=%d | %s" % (rc, out.strip()[-500:]))
if err.strip():
    print("stderr: " + err.strip()[:300])
state = json.loads((TRACK / "docs/workflow/state.json").read_text(encoding="utf-8"))
t = state["tasks"][a.task]
print("state: гейт %s | статус %s | вердикт %s"
      % (t.get("gate") or t.get("level") or "?", t.get("status"), (t.get("review") or {}).get("verdict")))
