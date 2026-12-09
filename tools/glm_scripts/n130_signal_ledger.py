# -*- coding: utf-8 -*-
"""N #92: сводный журнал терминальных сигналов в её сеансовом jsonl.

Независимая проверка тезисов события 334: «334 компактных сигнала, 0 повторных
Turn ID», верхние границы задержки по 24.11 и 27.11, максимумы сегодняшнего дня.
Сигнальный блок: role == user, блок type == text, <= 700 Б, содержит "Turn ID:".
Задержка = timestamp строки носителя минус метка завершения внутри блока.
Метка завершения: в корректном сигнальном блоке ровно одна ISO-метка,
она и есть завершение хода (доставка живёт в поле timestamp строки).

Границы меры (сняты на ходе, обе были дефектами первого фильтра):
- 500 Б из формулировки 334 отсекают реальные сигналы 503 и 527 Б;
- старый формат несёт "Turn ID: <uuid>" без префикса agent-message.

Вызов: python n130_signal_ledger.py
"""
import collections
import datetime
import hashlib
import json
import pathlib
import re
import sys

SESS = pathlib.Path(r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
A_JSONL = SESS / "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
ISO = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z")
TID = re.compile(r"Turn ID: (agent-message:[0-9a-f]{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
CHECK = [32805, 73438, 166714, 168285, 168570]
CEIL = 700


def parse(t):
    if "." in t:
        return datetime.datetime.strptime(t, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=datetime.timezone.utc)
    return datetime.datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)


rows = []
with A_JSONL.open(encoding="utf-8", errors="replace") as fh:
    for i, line in enumerate(fh, 1):
        if "Turn ID:" not in line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        msg = obj.get("message") or {}
        if msg.get("role") != "user":
            continue
        for blk in msg.get("content") or []:
            if not (isinstance(blk, dict) and blk.get("type") == "text"):
                continue
            text = blk.get("text", "")
            size = len(text.encode("utf-8"))
            if size > CEIL:
                continue
            if "Turn ID:" not in text:
                continue
            stamp = obj.get("timestamp") or ""
            ends = ISO.findall(text)
            tid = TID.findall(text)
            why = ""
            if not stamp:
                why = "нет timestamp"
            elif len(ends) != 1:
                why = f"ISO-меток {len(ends)}"
            elif not tid:
                why = "Turn ID не распознан"
            if why:
                rows.append({"строка": i, "разблок": True, "причина": why, "байт": size})
                continue
            delay = (parse(stamp) - parse(ends[0])).total_seconds()
            rows.append({"строка": i, "tid": tid[0], "завершение": ends[0], "доставка": stamp,
                         "задержка_с": round(delay, 3), "байт": size,
                         "сутки": ends[0][:10]})
good = [r for r in rows if not r.get("разблок")]
skip = [r for r in rows if r.get("разблок")]
by_day = collections.defaultdict(list)
for r in good:
    by_day[r["сутки"]].append(r["задержка_с"])
tidc = collections.Counter(r["tid"] for r in good)
dups = {k: v for k, v in tidc.items() if v > 1}
uniq_first = sorted({r["tid"]: r for r in good}.items(), key=lambda kv: kv[1]["доставка"])
per_tid_delay = [next(r["задержка_с"] for r in good if r["tid"] == t) for t, _ in uniq_first]
res = {
    "мера": "n130: журнал терминальных сигналов (независимая пересъёмка тезисов 334)",
    "класс_сигнала": {"роль": "user", "блок": "type == text", "потолок_байт": CEIL,
                       "формы_TID": "agent-message:<hex> и uuid", "требование": "ровно одна ISO-метка в блоке"},
    "снимок_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "носитель": A_JSONL.name,
    "сигналов_всего": len(good),
    "блоков_пропущено": len(skip),
    "причины_пропусков": dict(collections.Counter(r["причина"] for r in skip)),
    "размеры_сигналов": {"мин_Б": min(r["байт"] for r in good), "макс_Б": max(r["байт"] for r in good)},
    "пропуски": skip[:5],
    "уникальных_TID": len(tidc),
    "повторных_TID": len(dups),
    "примеры_повторов": list(dups.items())[:5],
    "максимумы_по_суткам": {d: {"сигналов": len(v), "мин_с": round(min(v), 2),
                                 "медиана_с": round(sorted(v)[len(v) // 2], 2),
                                 "макс_с": round(max(v), 2),
                                 "макс_чмис": f"{int(max(v)//60)} мин {round(max(v)%60)} с"}
                             for d, v in sorted(by_day.items())},
    "исторический_максимум_с": round(max(r["задержка_с"] for r in good), 2),
    "исторический_максимум_строка": max(good, key=lambda r: r["задержка_с"])["строка"],
    "медиана_первой_доставки_с": round(sorted(per_tid_delay)[len(per_tid_delay) // 2], 2),
    "целевые_строки": [r for r in good if r["строка"] in CHECK],
}
dest = GLM / "2026-12-03_session/log2md-eighth-N/n130-signal-ledger.json"
dest.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8", newline="")
sys.stdout.buffer.write((json.dumps(res, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
print("записано:", dest.as_posix(), dest.stat().st_size, "Б",
      hashlib.sha256(dest.read_bytes()).hexdigest()[:12])
