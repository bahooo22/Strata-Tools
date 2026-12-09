#!/usr/bin/env python3
# Мерка «что доезжает из сырого первичника в то, что пишет автоматика»: CJK, U+FFFD и доли
# испорченных записей в сайдекаре и в записанных документах. Сырой экспорт — данные, его не
# правим; но превью в витрине и записанные сегменты — выход автоматики, и он обязан быть читаем.
import json
import sys
from pathlib import Path

docs = Path(sys.argv[1])
FF = "\ufffd"


def counts(text):
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff")
    return cjk, text.count(FF)


raw = (docs / "inbox" / "LlamaStrata-3060Ti_2026-11-04_13-23.md").read_text(encoding="utf-8")
c, f = counts(raw)
print("сырой экспорт: %d символов, CJK %d, U+FFFD %d" % (len(raw), c, f))

side = (docs / "inbox-index.js").read_text(encoding="utf-8")
body = side[side.index("["):side.rindex("]") + 1]
rows = json.loads(body)
c, f = counts(side)
print("сайдеккар: записей %d, байт %d, CJK %d, U+FFFD %d" % (len(rows), len(side.encode("utf-8")), c, f))
bad_head = [r for r in rows if FF in (r.get("head") or "") or FF in (r.get("tail") or "")]
bad_cjk = [r for r in rows if counts((r.get("head") or "") + (r.get("tail") or ""))[0] > 0]
bad_topic = [r for r in rows if FF in (r.get("topic") or "")]
print("записей с U+FFFD в head/tail: %d, с CJK в head/tail: %d, с U+FFFD в topic: %d"
      % (len(bad_head), len(bad_cjk), len(bad_topic)))
for r in bad_head[:3]:
    print("   пример id=%s head=%r" % (r["id"][:8], (r.get("head") or "")[:90]))

tot = {"cjk": 0, "ff": 0}
reg = json.loads((docs / "inbox" / "adopted.json").read_text(encoding="utf-8"))
paths = sorted({p for rec in reg.values() for p in rec.get("files", {})})
print("документов по реестру adopted.json: %d" % len(paths))
dirty = 0
for p in paths:
    t = Path(p).read_text(encoding="utf-8", errors="replace")
    cc, ff = counts(t)
    tot["cjk"] += cc
    tot["ff"] += ff
    if cc or ff:
        dirty += 1
        print("   ГРЯЗЬ %s: CJK %d, U+FFFD %d" % (Path(p).name, cc, ff))
print("итогу по записанным: CJK %d, U+FFFD %d, грязных файлов %d из %d"
      % (tot["cjk"], tot["ff"], dirty, len(paths)))

segs = sorted(docs.rglob("*13-23md-*.md"))
sc = sf = 0
d = 0
for p in segs:
    t = p.read_text(encoding="utf-8", errors="replace")
    cc, ff = counts(t)
    sc += cc
    sf += ff
    if cc or ff:
        d += 1
print("прежние 23 нарезки: CJK %d, U+FFFD %d, грязных %d из %d" % (sc, sf, d, len(segs)))
