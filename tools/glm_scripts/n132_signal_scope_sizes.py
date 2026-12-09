# -*- coding: utf-8 -*-
"""N #92: два скоупа размера сигнального блока (весь блок против сигнальной части).

Вопрос: её формулировка «блок типа text длиной до 500 Б» (событие 334, «сам сигнал
315-342 Б») против моего замера 448-527 Б. Первая гипотеза (в блоке русская преамбула
хука, а она меряет только сигнальный хвост) ОПРОВЕРГНУТА: преамбула 0 Б, блок целиком
и есть сигнал. Истинная причина - единица: 315-342 это ЗНАКИ тех же блоков, в байтах
получается 448-527 Б из-за трёхбайтовых иероглифов метки. Порог 500 в знаках не режет
ни одного сигнала, в байтах режет 135 из 355.

Вызов: python n132_signal_scope_sizes.py
"""
import collections
import datetime
import hashlib
import json
import pathlib
import re
import sys

A_JSONL = pathlib.Path(r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
ISO = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z")
TID = re.compile(r"Turn ID: (agent-message:[0-9a-f]{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
CEIL = 700


def is_cjk(ch):
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF


whole, part, chars = [], [], []
target = {32805, 73438, 166714, 168285}
rows = {}
with A_JSONL.open(encoding="utf-8", errors="replace") as fh:
    for i, line in enumerate(fh, 1):
        if "Turn ID:" not in line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        m = o.get("message") or {}
        if m.get("role") != "user":
            continue
        for blk in m.get("content") or []:
            if not (isinstance(blk, dict) and blk.get("type") == "text"):
                continue
            t = blk.get("text", "")
            wb = len(t.encode("utf-8"))
            if wb > CEIL or "Turn ID:" not in t or len(ISO.findall(t)) != 1 or not TID.findall(t):
                continue
            idx = next((k for k, ch in enumerate(t) if is_cjk(ch)), None)
            start = t.rfind("\n", 0, idx) + 1 if idx is not None else 0
            pb = len(t[start:].encode("utf-8"))
            whole.append(wb)
            part.append(pb)
            chars.append(len(t))
            if i in target:
                rows[i] = {"весь_блок_Б": wb, "сигнальная_часть_Б": pb, "преамбула_Б": wb - pb,
                           "знаков": len(t)}

res = {
    "мера": "n132: скоупы размера сигнального блока",
    "снимок_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "сигналов": len(whole),
    "весь_блок_Б": {"мин": min(whole), "макс": max(whole),
                   "медиана": sorted(whole)[len(whole) // 2],
                   "гистограмма": dict(sorted(collections.Counter(whole).items()))},
    "сигнальная_часть_Б": {"мин": min(part), "макс": max(part),
                            "медиана": sorted(part)[len(part) // 2],
                            "гистограмма_top": dict(sorted(collections.Counter(part).items(),
                                                           key=lambda kv: -kv[1])[:6])},
    "знаки_блока": {"мин": min(chars), "макс": max(chars),
                    "медиана": sorted(chars)[len(chars) // 2],
                    "гистограмма": dict(sorted(collections.Counter(chars).items()))},
    "цеиль_500_в_знаках_отсекло_бы": len([c for c in chars if c > 500]),
    "единица_её_315_342": "знаки (не байты): в знаках ровно два значения 315 и 342 держат 176 и 121 сигнал",
    "преамбула_Б": {"мин": min(w - p for w, p in zip(whole, part)),
                    "макс": max(w - p for w, p in zip(whole, part))},
    "цеиль_500_по_всему_блоку_отсекло_бы": len([w for w in whole if w > 500]),
    "цеиль_500_по_сигнальной_части_отсекло_бы": len([p for p in part if p > 500]),
    "целевые_строки": rows,
}
dest = GLM / "2026-12-03_session/log2md-eighth-N/n132-signal-scope-sizes.json"
dest.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8", newline="")
sys.stdout.buffer.write((json.dumps(res, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
print("записано:", dest.as_posix(), dest.stat().st_size, "Б",
      hashlib.sha256(dest.read_bytes()).hexdigest()[:12])
