import json
import re
import sys
from pathlib import Path

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/tmp/log2md-wt")
import log_to_md as l2m
import parse_inbox as pi

RUNS = Path(r"C:/Users/eXample/.qoder/logs/runs")
PICKS = ["2026-11-26T00-07-28-139+03-00-l6fqwn-p828",
         "2026-11-15T11-01-09-178+03-00-1wcoed-p5040",
         "2026-11-04T02-28-12-666+03-00-uwzjow-p47876"]
OUT = Path(r"C:/Projects/Strata-3060Ti/tmp/log2md-live")
OUT.mkdir(parents=True, exist_ok=True)

opts = __import__("argparse").Namespace()
opts.docs_root = r"C:/Projects/Strata-3060Ti/tmp/log2md-wt"
opts.top, opts.notices, opts.line = 8, 20, 200
opts.seg_max, opts.seg_src = l2m.seg_max_bytes(opts.docs_root)
opts.max_seg = opts.seg_max

rows = []
for name in PICKS:
    src = RUNS / name / "qodercli.log"
    before = sorted(p.name for p in OUT.glob("*.md"))
    out, st = l2m.convert_file(str(src), str(OUT), opts)
    new = [p for p in OUT.glob("*.md") if p.name not in before][0]
    text = new.read_text(encoding="utf-8")
    segs, counters, first, zero = pi.parse_export(str(new))
    blocks = [b for b in text.split("### **You**") if b.strip()]
    mark_bytes = [len(("### **You**" + b).encode("utf-8")) for b in blocks]
    leaks = l2m.find_needles(text, [l2m.CANARY_PROMPT, l2m.CANARY_DUMP])
    rows.append({
        "лог": name,
        "входБайт": st["входБайт"], "выходБайт": st["выходБайт"],
        "снижениеПроц": st["снижениеПроц"], "сеансов": st["сеансов"],
        "дамповСтрок": st["дамповСтрок"], "дамповБайт": st["дамповБайт"],
        "урезанныхСегментов": st["урезанныхСегментов"],
        "максСегментБайт": st["максСегментБайт"], "пределБайт": st["пределБайт"],
        "маркеровYou": text.count("### **You**"), "сегментовParse": len(segs),
        "пустыеТемы": sum(1 for s in segs if not s.get("topic")),
        "пустыеИтоги": sum(1 for s in segs if not s.get("answer")),
        "носительБайтМакс": max(mark_bytes, default=0),
        "chnote": l2m.TRUNC_NOTE in text, "cr": "\r" in text,
        "иглы": leaks,
        "jwt": len(re.findall(r"eyJ[A-Za-z0-9_-]{8,}\.", text)),
        "secretKv": len(re.findall(
            r"(?i)\b(token|secret|password|api_key|authorization|cookie|bearer)\s*[=:]\s*[\"']?[A-Za-z0-9._+/-]{6,}", text)),
        "homePaths": len(re.findall(r"[A-Za-z]:[\\\\/](?:Users|home)[\\\\/]\w+", text)),
        "предупреждение": st["предупреждение"],
    })
    print(json.dumps(rows[-1], ensure_ascii=False), flush=True)

Path(r"C:/Projects/Strata-3060Ti/tmp/log2md-live-check.json").write_text(
    json.dumps({"файлов": len(rows), "строки": rows}, ensure_ascii=False, indent=1),
    encoding="utf-8", newline="\n")
print("готово: файлов %d, резок %d" % (len(rows), sum(r["урезанныхСегментов"] for r in rows)), flush=True)
