"""Дамп носителя канона (data.js) в jsonl, чтобы старый код прогнать на том же корпусе.

Зачем: цена правки должна мериться на одном носителе. Патченый `tag_migrate.py` читает data.js,
докоренный — только внешний jsonl, поэтому носитель экспортируется в тот же формат и подаётся
обеим версиям одинаково.
"""
import json
import os
import sys

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/docs")
import tag_migrate as tm  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carrier_from_data.jsonl")
recs = tm.load_data_corpus()
with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    for r in recs:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
inline = sum(1 for r in recs if r.get("body"))
print("записей %d, с встроенным телом %d, файл %d байт" % (len(recs), inline, os.path.getsize(OUT)))
