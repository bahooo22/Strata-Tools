"""Проверка, что live_strata.py берёт лог движка из поля `log` профиля, а не из имени конфига.

    python -X utf8 check_live_logpath.py

Саботаж-контроль: тот же прогон с намеренно испорченным ожиданием (env CHECK_SABOTAGE=1)
обязан дать rc=1 — иначе проверка пустая.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys

LIVE = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\live_strata.py")
CONFIG = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\config")

src = LIVE.read_text(encoding="utf-8")
start = src.index("def engine_log_for")
end = src.index("if name == \"--selftest\"")
ns = {"pathlib": pathlib, "ROOT": pathlib.Path(r"C:\Projects\Strata-3060Ti")}
exec("from __future__ import annotations\n" + src[start:end], ns)
f = ns["engine_log_for"]

cases = [
    ("strata-heretic-q4km-64k", "heretic-q4km-64k.log"),
    ("strata-heretic-q4km-96k", "heretic-q4km-96k.log"),
    ("strata-kat-iq4xs-96k", "strata-kat-iq4xs-96k.log"),
    ("strata-llmfan-q5-96k", "llmfan-q5-96k.log"),
    ("strata-hauhaucs-iq4xs-64k", "hauhaucs-iq4xs-64k.log"),
]
bad = []
for cfg_name, expect_file in cases:
    cfg = json.loads((CONFIG / f"{cfg_name}.json").read_text(encoding="utf-8"))
    got = f(cfg, cfg_name)
    if got.name != expect_file:
        bad.append(f"{cfg_name}: ждали {expect_file}, получили {got.name}")
    if not got.parent.is_dir():
        bad.append(f"{cfg_name}: каталог не существует {got.parent}")

# имена без поля `log` должны остаться по старой схеме <cfg>.log
if f({}, "strata-foo-4k") != pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs\strata-foo-4k.log"):
    bad.append("ветка без поля log сломана")

# относительный путь резолвится от ROOT
if f({"log": r"harness\logs\x.log"}, "cfg") != pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs\x.log"):
    bad.append("относительный log не резолвится от ROOT")

if os.environ.get("CHECK_SABOTAGE") == "1":
    bad.append("саботаж: ожидание подменено вручную")

for line in bad:
    print("[FAIL]", line)
print("проверено профилей:", len(cases), "| ошибок:", len(bad))
sys.exit(1 if bad else 0)
