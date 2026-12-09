# -*- coding: utf-8 -*-
"""N #92: дословность моего третьего письма в её сеансовом jsonl (корректная мера).

Дефект n128: подстрока искалась по сырому тексту JSONL, где переводы строк
экранированы как two-char escape, поэтому многострочная игла не могла совпасть.
Здесь носитель декодируется построчно через json, игла ищется в тексте блоков.

Вызов: python n129_verbatim_third_letter.py
"""
import datetime
import hashlib
import json
import pathlib
import sys

SESS = pathlib.Path(r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
A_JSONL = SESS / "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"
MINE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md-seventh/letter-to-A-92-seventh-third.md")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def blocks_of(obj):
    text = obj.get("text")
    if isinstance(text, str):
        yield obj.get("role") or "top", "text", text
    msg = obj.get("message") or {}
    role = msg.get("role") or "no-role"
    cont = msg.get("content")
    if isinstance(cont, str):
        yield role, "str", cont
    elif isinstance(cont, list):
        for blk in cont:
            if isinstance(blk, dict) and blk.get("type") == "text":
                yield role, "text", blk.get("text", "")


needle_full = MINE.read_text(encoding="utf-8")
needle = needle_full.strip()
res = {
    "мера": "n129: дословность третьего письма N в её jsonl по декодированным блокам",
    "снимок_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "носитель": A_JSONL.name,
    "размер_носителя_байт": A_JSONL.stat().st_size,
    "строк_носителя": 0,
    "игла_байт": len(MINE.read_bytes()),
    "игла_знаков_полная": len(needle_full),
    "игла_знаков_без_конца": len(needle),
    "игла_sha12": sha12(MINE.read_bytes()),
    "хиты_полная": [],
    "хиты_без_конца": [],
    "роли_хитов": [],
    "блоки_le_500b_user": 0,
}
with A_JSONL.open(encoding="utf-8", errors="replace") as fh:
    for i, line in enumerate(fh, 1):
        res["строк_носителя"] = i
        try:
            obj = json.loads(line)
        except Exception:
            continue
        for role, kind, text in blocks_of(obj):
            if role == "user" and kind == "text" and len(text.encode("utf-8")) <= 500:
                res["блоки_le_500b_user"] += 1
            if needle and needle in text:
                stamp = obj.get("timestamp") or obj.get("time") or ""
                res["хиты_без_конца"].append({"строка": i, "time": stamp, "role": role,
                                              "блок_знаков": len(text)})
                res["роли_хитов"].append(role)
            if needle_full in text:
                res["хиты_полная"].append({"строка": i, "time": obj.get("timestamp") or obj.get("time") or "",
                                           "role": role})

res["вердикт_ровно_один_носитель"] = len(res["хиты_без_конца"]) == 1
res["ровно_один_носитель_с_концом_строки"] = len(res["хиты_полная"]) == 1
r8 = MINE.read_bytes()
res["строка_A"] = {"заявка": "строка 168570, метка 02:51:35.842Z, один блок, дублей нет",
                   "моя_строка": [h["строка"] for h in res["хиты_без_конца"]],
                   "мой_time": [h["time"] for h in res["хиты_без_конца"]]}
dest = GLM / "2026-12-03_session/log2md-eighth-N/n129-verbatim-third-letter.json"
dest.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8", newline="")
sys.stdout.buffer.write((json.dumps(res, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
print("записано:", dest.as_posix(), dest.stat().st_size, "Б", sha12(dest.read_bytes()))
