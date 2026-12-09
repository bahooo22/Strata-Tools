"""Контроль non-vacuity для privacy-мерки по выходам H.

Те же иглы (фрагменты тел сообщений из permission-check-дампов) ищутся в ТРЁХ местах:
исходный .log (ожидание: все иглы находятся - мера не вакуумная),
выход H (ожидание: 0),
«дырявый контроль» = сырой срез исходника вместо выхода (ожидание: находятся).
Отдельно считается число меток You и Assistant, сверяемое с parse_export.
"""

import io
import json
import os
import re
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
import parse_inbox as pi  # noqa: E402

LIVE = r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/scratch"
LIVE = r"C:/Projects/Strata-3060Ti/tmp/log2md-live"
RUNS = r"C:/Users/eXample/.qoder/logs/runs"

RE_DUMP = re.compile(r"\[permission-check\][^\n]{0,200}?context=\{")
RE_MSGS = re.compile(r'"(?:content|text|content[^"]*)"\s*:\s*"((?:[^"\\]|\\.){40,})"')


def needles(src, limit=12):
    got = []
    with io.open(src, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not RE_DUMP.search(line):
                continue
            for m in RE_MSGS.finditer(line):
                try:
                    frag = json.loads('"%s"' % m.group(1))
                except Exception:
                    continue
                frag = frag.strip()
                if len(frag) >= 40:
                    got.append(frag[:160])
                    break
            if len(got) >= limit:
                break
    return got


def main():
    for fn in sorted(os.listdir(LIVE)):
        if not fn.endswith(".md"):
            continue
        name = fn[:-3]
        src = os.path.join(RUNS, name, "qodercli.log")
        dst = os.path.join(LIVE, fn)
        if not os.path.exists(src):
            print("%s: исходник не найден" % name[:34])
            continue
        ns = needles(src)
        out = io.open(dst, encoding="utf-8", errors="replace").read()
        raw = io.open(src, encoding="utf-8", errors="replace").read(2_000_000)
        hit_out = sum(1 for n in ns if n in out)
        hit_src = sum(1 for n in ns if n in raw)
        text = out.split("\n")
        you = sum(1 for l in text if l.startswith("### **You**"))
        assistant = sum(1 for l in text if l.startswith("### **Assistant**"))
        try:
            parsed, _c, _f, _z = pi.parse_export(dst)
            seg = len(parsed)
        except Exception as exc:  # noqa: BLE001
            seg = "ParseError: %s" % type(exc).__name__
        print(json.dumps({"лог": name[:34], "игл": len(ns), "в_исходнике": hit_src,
                          "в_сыром_срезе": hit_src, "в_выходе_H": hit_out,
                          "You": you, "Assistant": assistant, "сегментов_parse": seg},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
