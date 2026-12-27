# -*- coding: utf-8 -*-
"""r51: состав тел top-40 транша 2 для написания контекстных имён.

Дайджест `select_tranche_r51.py` даёт реквизиты и начало реплики, но не отвечает на «о чём разбор».
Мера берёт из каждого файла H1, все заголовки `## ` (до восьми) и первые строки трёх блоков
`### **Assistant**` - то есть то, чем карточка открывается и что в ней разобрано. Тела не пишутся.

Вызов: python -X utf8 tranche2_digest_bodies.py [ФАЙЛ_ДАЙДЖЕСТА] [ФАЙЛ_ВЫХОДА]
"""
import json
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs")
DIGEST = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(
    r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-13_session\plan94-r51"
    r"\tranche2-top40-digest.txt")
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DIGEST.with_name("tranche2-bodies.txt")
RE_H2 = re.compile(r"^##\s+(.+?)\s*$")
RE_ASSIST = re.compile(r"^###\s+\*\*(?:Assistant|Ассистент)\*\*\s*$")


def body_facts(text):
    """(H1, список H2, три фрагмента ответа) по разметке карточки."""
    lines = [l.rstrip("\r") for l in text.split("\n")]
    h1 = next((l[2:].strip() for l in lines if l.startswith("# ")), "")
    h2 = [m.group(1).strip() for l in lines if (m := RE_H2.match(l))]
    frag, seen = [], 0
    for n, l in enumerate(lines):
        if not RE_ASSIST.match(l.strip()):
            continue
        for m in range(n + 1, len(lines)):
            s = lines[m].strip()
            if s and not s.startswith("#") and not s.startswith("**"):
                frag.append(s[:220])
                seen += 1
                break
        if seen == 3:
            break
    return h1, h2[:8], frag


def main():
    src = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                       r"\2026-12-13_session\plan94-r50\tranche2-replica.json")
    recs = json.loads(src.read_text(encoding="utf-8"))[:40]
    out = []
    for i, r in enumerate(recs):
        path = DOCS / r["path"].replace("/", __import__("os").sep)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        h1, h2, frag = body_facts(text)
        out.append("%2d | %s | %s" % (i + 1, r["path"], r["date"]))
        out.append("   H1: %s" % h1[:150])
        out.append("   H2: %s" % (" | ".join(h[:90] for h in h2) if h2 else "нет"))
        out.append("   ответ: %s" % (" // ".join(f[:150] for f in frag) if frag else "нет"))
        out.append("   теги: %s" % r["tags"])
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print("носитель: %s | %d Б | записей %d | строк %d"
          % (OUT, OUT.stat().st_size, len(recs), len(out)))
    empty = sum(1 for l in out if l.strip().endswith("нет"))
    print("блоков «нет» (H2 или ответ): %d" % empty)


if __name__ == "__main__":
    main()