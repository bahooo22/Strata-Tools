"""Мерка: где именно в журнале сеанса лежит подстрока — роль, путь поля, время, тип записи.

Нужна, чтобы отличить входящую доставку (humanInput.text / message.content[].text в записи роли user)
от собственных эхо-повторов (thinking / tool_use.input / tool_result в записи роли assistant).
Если у «входящего письма» нет ни одной user-записи с текстом — это не доставка, а текст, выросший
внутри моего же контекста.

Запуск: PYTHONUTF8=1 python -X utf8 incoming_delivery_scan.py --session ID --needle ПОДСТРОКА
        [--window 2026-12-05T15:20,2026-12-05T15:40]
"""
import argparse
import hashlib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
LOG_ROOT = pathlib.Path("C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
CJK = " ".join("%04X-%04X" % (o, o + 0xF) for o in
               (0x3040, 0x30A0, 0x3400, 0x4E00, 0xAC00))


def paths(obj, needle, pre=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += paths(v, needle, "%s.%s" % (pre, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += paths(v, needle, "%s[%d]" % (pre, i))
    elif isinstance(obj, str) and needle in obj:
        out.append((pre, obj.count(needle), len(obj)))
    return out


ap = argparse.ArgumentParser()
ap.add_argument("--session", required=True)
ap.add_argument("--needle", required=True)
ap.add_argument("--window", default="")
a = ap.parse_args()

logs = sorted(LOG_ROOT.glob("%s*.jsonl" % a.session))
if not logs:
    print("ЖУРНАЛ НЕ НАЙДЕН по префиксу:", a.session, "| каталог:", LOG_ROOT)
    sys.exit(2)
log = logs[0]
raw = log.read_bytes()
lines = raw.decode("utf-8", "replace").splitlines()
print("журнал:", log.name, "|", len(raw), "Б |", len(lines), "записей | sha12",
      hashlib.sha256(raw).hexdigest()[:12])
print("диапазон CJK (живые символы не печатаю):", CJK)
print("вхождений подстроки во всём журнале:", raw.decode("utf-8", "replace").count(a.needle))

lo, hi = ("", "")
if a.window:
    lo, hi = [s.strip() for s in a.window.split(",", 1)]
tot = user_text = other = 0
seen = {}
for idx, line in enumerate(lines):
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        continue
    stamp = str(rec.get("timestamp") or rec.get("ts") or "")
    if lo and stamp < lo:
        continue
    if hi and stamp > hi:
        continue
    tot += 1
    hits = paths(rec, a.needle)
    if not hits:
        continue
    role = rec.get("role") or (rec.get("message") or {}).get("role") or "?"
    for p, cnt, ln in hits:
        other += cnt
        key = (role, p)
        seen[key] = seen.get(key, 0) + cnt
        if role == "user" and ("humanInput" in p or ".text" in p):
            user_text += cnt
        print("запись %d | %s | роль %s | тип %s | поле %s | вхождений %d | длина поля %d"
              % (idx, stamp, role, rec.get("type"), p, cnt, ln))
print("---")
print("роль+поле -> всего вхождений:", {("".join(k)): v for k, v in sorted(seen.items())})
print("окно:", lo or "всё", "..", hi or "конец", "| записей в окне:", tot,
      "| вхождений всего:", other, "| входящих текстовых (user):", user_text)
print("ВЕРДИКТ:", "ЕСТЬ ВХОДЯЩАЯ ДОСТАВКА" if user_text else
      "НЕТ ВХОДЯЩЕЙ ДОСТАВКИ — подстрока живёт только в моих thinking/tool_use/tool_result")
