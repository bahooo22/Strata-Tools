"""Широкий контроль приватности: равномерная выборка фрагментов по ВСЕМ строкам лога."""
import json
import os
import sys

OUT = "E:/tmp/log2md/out-real"
STEP = 1500          # одна проба на каждые STEP строк
FRAG = 90
WANT = 400


def md_for(log_path):
    return os.path.join(OUT, os.path.basename(os.path.dirname(log_path.rstrip("/\\"))) + ".md")


rows = []
for line in open("E:/tmp/log2md/list-top.txt", encoding="utf-8"):
    src = line.strip()
    if not src:
        continue
    md = md_for(src)
    text = open(md, encoding="utf-8").read()
    hits, sampled, lines = 0, 0, 0
    ex = []
    with open(src, "rb") as fh:
        for i, raw in enumerate(fh):
            lines = i + 1
            if i % STEP:
                continue
            s = raw.decode("utf-8", "replace").strip()
            if len(s) < FRAG + 40:
                continue
            frag = s[len(s) // 3:len(s) // 3 + FRAG]
            if len(frag) < FRAG or "\ufffd" in frag:
                continue
            sampled += 1
            if frag in text:
                hits += 1
                if len(ex) < 3:
                    ex.append(frag[:60])
            if sampled >= WANT:
                break
    rows.append({"лог": os.path.basename(os.path.dirname(src)), "строкПросмотрено": lines,
                 "проб": sampled, "попаданийВывод": hits, "примеры": ex,
                 "байтMd": os.path.getsize(md)})
print(json.dumps(rows, ensure_ascii=False, indent=1))
print("ИТОГ широкой пробы: проб=%d попаданий=%d" % (
    sum(r["проб"] for r in rows), sum(r["попаданийВывод"] for r in rows)))
