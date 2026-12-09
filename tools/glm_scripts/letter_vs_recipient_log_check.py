# -*- coding: utf-8 -*-
"""Сверка доставленного письма с файлом-носителем по журналу ПОЛУЧАТЕЛЯ.

Критерий равенства - побайтовое ВХОЖДЕНИЕ файла в текстовый блок: платформа оборачивает
делегированное сообщение в свой конверт, поэтому равенство всего блока файлу на этой площади
невозможно. Для площади ОТПРАВИТЕЛЯ (поле prompt в своём журнале) критерий остаётся равенством.

Вызов: python -X utf8 letter_vs_recipient_log_check.py ФАЙЛ_ПИСЬМА --recipient СЕССИЯ --needle ЯКОРЬ
Границы записей мерятся по байту LF; тексты собираются из роли user, тип text.
"""

import argparse
import hashlib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
NEWLINE = bytes([10])
LOGS = pathlib.Path("C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")

ap = argparse.ArgumentParser()
ap.add_argument("letter")
ap.add_argument("--recipient", required=True)
ap.add_argument("--needle", required=True)
args = ap.parse_args()

raw = (LOGS / (args.recipient + ".jsonl")).read_bytes()
records = []
pos = 0
while pos < len(raw):
    nxt = raw.find(NEWLINE, pos)
    if nxt == -1:
        nxt = len(raw)
    chunk = raw[pos:nxt]
    if chunk.strip():
        try:
            records.append(json.loads(chunk))
        except ValueError:
            pass
    pos = nxt + 1

needle = args.needle
letter_bytes = pathlib.Path(args.letter).read_bytes()
letter_stripped = letter_bytes.rstrip(bytes([13]) + NEWLINE)
print(f"файл-носитель: {len(letter_bytes)} Б / {hashlib.sha256(letter_bytes).hexdigest()[:12]}"
      f" (без финального LF {len(letter_stripped)} Б / {hashlib.sha256(letter_stripped).hexdigest()[:12]})")
print(f"журнал получателя: записей {len(records)} | {len(raw):,} Б | sha12 {hashlib.sha256(raw).hexdigest()[:12]}")

hits = 0
for index, rec in enumerate(records, 1):
    if rec.get("type") != "user" and rec.get("role") != "user":
        continue
    message = rec.get("message") or {}
    for block in message.get("content") or []:
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        text = block.get("text") or ""
        if needle not in text:
            continue
        data = text.encode("utf-8")
        hits += 1
        exact = data == letter_bytes
        stripped = data == letter_stripped
        offset = data.find(letter_bytes)
        offset_stripped = data.find(letter_stripped)
        if exact:
            verdict = "РАВЕН ФАЙЛУ ПОБАЙТОВО"
        elif stripped:
            verdict = "РАВЕН ФАЙЛУ БЕЗ ФИНАЛЬНОГО LF"
        elif offset >= 0:
            verdict = (f"ФАЙЛ ВХОДИТ В БЛОК ПОБАЙТОВО (сдвиг {offset} Б, "
                       f"надбавка конверта {len(data) - len(letter_bytes)} Б)")
        elif offset_stripped >= 0:
            verdict = (f"ФАЙЛ БЕЗ ФИНАЛЬНОГО LF ВХОДИТ В БЛОК (сдвиг {offset_stripped} Б, "
                       f"надбавка конверта {len(data) - len(letter_stripped)} Б)")
        else:
            verdict = "РАСХОЖДЕНИЕ"
        print(f"  запись {index} | {rec.get('timestamp') or rec.get('time')} | {len(data)} Б / "
              f"{hashlib.sha256(data).hexdigest()[:12]} -> {verdict}")
        if verdict == "РАСХОЖДЕНИЕ":
            limit = min(len(data), len(letter_bytes))
            first = next((i for i in range(limit) if data[i] != letter_bytes[i]), limit)
            print(f"    первый отличающийся байт: {first} | файл {letter_bytes[first:first + 24]!r} "
                  f"| доставка {data[first:first + 24]!r}")
print(f"всего текстовых блоков получателя с якорем: {hits}")
if hits == 0:
    print("ЯКОРЬ НЕ НАЙДЕН в роли user: проверь якорь или перезапусти после записи журнала")
