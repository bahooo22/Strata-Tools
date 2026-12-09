# -*- coding: utf-8 -*-
"""Проверка последней записи журнала: время, автор, тип, дословность ноты файлу."""

import hashlib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

JOURNAL = pathlib.Path(
    "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl"
)

note_file = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
if note_file is not None and (str(note_file).startswith("-") or not note_file.exists()):
    print(f"ОШИБКА: файл ноты не найден: {note_file}")
    print("Вызов: python -X utf8 journal_last_note_check.py ПУТЬ_К_НОТЕ (позиционный аргумент, без флага)")
    raise SystemExit(3)

CR = bytes([13])
LF = bytes([10])
raw = JOURNAL.read_bytes()
# Границы записей мерим по LF: splitlines делит и по CR, а CR в журнале есть из содержимого нот.
lines = []
pos = 0
while pos < len(raw):
    nxt = raw.find(LF, pos)
    if nxt == -1:
        nxt = len(raw)
    if raw[pos:nxt].strip():
        lines.append(raw[pos:nxt])
    pos = nxt + 1
recs = [json.loads(l) for l in lines]
print(f"записей {len(recs)} | {len(raw):,} Б | sha12 {hashlib.sha256(raw).hexdigest()[:12]}"
      f" | CR {raw.count(CR)} | LF {raw.count(LF)}")
for i, r in enumerate(recs[-3:], start=len(recs) - 2):
    print(f"  {i}: {r.get('time')} {r.get('actor')} {r.get('event')} "
          f"| {(r.get('note') or '')[:50]}")

if note_file and note_file.exists():
    last = recs[-1]
    actor = (last.get("actor") or "").strip().upper()
    journal_note = (last.get("note") or "").encode("utf-8")
    file_bytes = note_file.read_bytes()
    file_note = note_file.read_text(encoding="utf-8").rstrip("\r\n").encode("utf-8")
    # События A пишет обёртка со снятием финальных CR/LF, события N — как есть вместе с LF.
    basis = file_note if actor == "A" else file_bytes
    basis_name = "файл без финального LF" if actor == "A" else "файл как есть"
    same = journal_note == basis
    print()
    print(f"последняя запись: актёр {actor or '?'} -> сравнение с {basis_name}")
    print(f"нота: журнал {len(journal_note)} Б / файл {len(file_bytes)} Б "
          f"(без финального LF {len(file_note)} Б) -> {'РАВНО' if same else 'РАСХОЖДЕНИЕ'}")
    print(f"sha12: журнал {hashlib.sha256(journal_note).hexdigest()[:12]} "
          f"| файл {hashlib.sha256(file_bytes).hexdigest()[:12]} "
          f"| файл без финального LF {hashlib.sha256(file_note).hexdigest()[:12]}")
    if not same:
        print("Проверь актёра последней записи: если журнал обновился чужой записью, "
              "нота сверяется с ней, а не с твоей.")
