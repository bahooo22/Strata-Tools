"""Приёмка конвертера .log -> .md: приватность, носимость каноническим парсером docs, гигиена текста.

Меры независимые от конвертера: дампы .log читаются сырыми байтами и ищутся в .md как подстроки,
носимость доказывает parse_export + classify_entries из канона docs, а не самопись log2md.
"""
import json
import os
import re
import subprocess
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import parse_inbox as pi          # noqa: E402  # канон docs: форма носителя
import split_chat_export as sce   # noqa: E402

LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT = "E:/tmp/log2md/out-real"
def md_for(log_path):
    """Конвертер именует вывод по имени каталога прогона: runs/<run>/qodercli.log -> <run>.md."""
    return os.path.join(OUT, os.path.basename(os.path.dirname(log_path.rstrip("/\\"))) + ".md")


PAIRS = [(l.strip(), md_for(l.strip())) for l in open("E:/tmp/log2md/list-top.txt", encoding="utf-8") if l.strip()]
RE_DUMP = re.compile(r"\[permission-check\][^\n]{0,200}?context=\{")
RE_SECRET = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.|\beyJ[A-Za-z0-9_-]{20,}", re.I)
RE_KV = re.compile(r"(?i)\b(token|secret|password|api_key|apikey|authorization|cookie|bearer)\s*[=:]\s*[\"']?[A-Za-z0-9._+/=-]{8,}")
RE_HOME = re.compile(r"[A-Za-z]:[\/](?:Users|home)[\/]\w")
FRAG_LEN = 90


def dumps(path, want=40):
    """Фрагменты тел сообщений из строк дампов: ровно то, что не имеет права попасть в вывод."""
    out, step = [], max(1, want)
    with open(path, "rb") as fh:
        n = 0
        for raw in fh:
            n += 1
            if len(raw) < 4000 or not RE_DUMP.search(raw[:8000].decode("utf-8", "replace")):
                continue
            s = raw.decode("utf-8", "replace")
            i = s.find("context={")
            if i < 0:
                continue
            body = s[i + 9:]
            k = len(body) // (step + 1) or 1
            for j in range(0, min(len(body) - FRAG_LEN, step * k), k):
                frag = body[j:j + FRAG_LEN]
                if len(frag.strip()) >= 60 and "\ufffd" not in frag:
                    out.append(frag)
                if len(out) >= want * 4:
                    return out, n
    return out, n


rows = []
for src, md in PAIRS:
    r = {"лог": os.path.basename(os.path.dirname(src)), "md": md, "есть": os.path.exists(md)}
    if not r["есть"]:
        rows.append(r)
        continue
    text = open(md, encoding="utf-8").read()
    r["байтMd"] = len(text.encode())
    r["байтЛог"] = os.path.getsize(src)
    # 1. приватность: ни один фрагмент тела из дампа не встретился в выводе
    frags, lines = dumps(src)
    r["дамповФрагментов"] = len(frags)
    r["утечокТел"] = sum(1 for f in frags if f in text)
    # 2. секреты и домашние пути
    r["jwt"] = len(RE_SECRET.findall(text))
    r["secretKv"] = len(RE_KV.findall(text))
    r["домашнихПутей"] = len(RE_HOME.findall(text))
    # 3. канонический разбор: носимость в витрину
    parsed, counters, first_mark, _ = pi.parse_export(md)
    r["сегментов"] = len(parsed)
    r["счетчики"] = counters
    r["первыйOffset"] = first_mark
    r["темНепустых"] = sum(1 for g in parsed if (g.get("topic") or "").strip())
    r["ответовНепустых"] = sum(1 for g in parsed if any((b or "").strip() for b in (g.get("answer") or [])))
    r["примерТемы"] = (parsed[0].get("topic") or "")[:70] if parsed else ""
    r["меткаYou"] = text.count("### **You**")
    r["меткаExported"] = "**Exported:**" in text
    # 4. CJK/склейки канонической меркой
    p = subprocess.run([sys.executable, LEAK, "--prose", md], capture_output=True)
    r["leakRc"] = p.returncode
    r["leakОтрывок"] = (p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace"))[:120].replace("\n", " | ")
    rows.append(r)

print(json.dumps(rows, ensure_ascii=False, indent=1))
tot = [r for r in rows if r.get("есть")]
print("ИТОГ файлов=%d  утечекТел=%d  jwt=%d  secretKv=%d  путей=%d  сегментов=%d  leakRc!=0: %d" % (
    len(tot), sum(r["утечокТел"] for r in tot), sum(r["jwt"] for r in tot),
    sum(r["secretKv"] for r in tot), sum(r["домашнихПутей"] for r in tot),
    sum(r["сегментов"] for r in tot), sum(1 for r in tot if r["leakRc"] != 0)))
