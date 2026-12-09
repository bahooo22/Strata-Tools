import argparse
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

# Регистрация события трека текстом из файла без перепечатки: argv-список,
# поэтому обратные кавычки и звёздочки в ноте не портятся оболочкой.
# Запуск: python -X utf8 l2m_event_from_file.py НОТА ИМЯ_СОБЫТИЯ [id сеанса] [--actor A|H|N]
# Актёр обязан быть флагом: в 12:28:29Z нота N легла в журнал с актёром A, потому что ниже стоял
# литерал 'A' без флага (исправление по находке N, запись 563).

WF = r'C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py'
REPO = r'C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox'
ap = argparse.ArgumentParser()
ap.add_argument('note_file')
ap.add_argument('event')
ap.add_argument('task_id', nargs='?', default='LOG2MD-CONVERTER')
ap.add_argument('--actor', default='A')
a = ap.parse_args()
note = pathlib.Path(a.note_file).read_text(encoding='utf-8').rstrip('\r\n')
r = subprocess.run([sys.executable, '-X', 'utf8', WF, 'event', '--repo', REPO,
                    '--task-id', a.task_id, '--type', a.event, '--actor', a.actor, '--note', note],
                   capture_output=True, text=True, encoding='utf-8')
print('event rc=', r.returncode, '| actor=', a.actor, '|', r.stdout.strip()[:300], r.stderr.strip()[:300])
v = subprocess.run([sys.executable, '-X', 'utf8', WF, 'validate', '--repo', REPO,
                    '--task-id', a.task_id], capture_output=True, text=True, encoding='utf-8')
print('validate rc=', v.returncode, v.stdout.strip()[:300], v.stderr.strip()[:300])
raise SystemExit(0 if r.returncode == 0 else 1)
