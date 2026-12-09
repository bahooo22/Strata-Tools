"""Независимая пара без/с `fit_idf` для #92: один и тот же корпус, отличается один вызов.

Печатает гистограмму уверенностей и раскладку по разделам для двух режимов, чтобы проверить
вывод A «0.00 — свойство IDF на однородном корпусе». Режим `raw` повторяет прямой вызов
`classify` (как в `why_imported_probe.py`), режим `idf` повторяет путь `--plan`
(`inbox_autopilot.py:2345`). Ничего не пишет в канон: только `--json-out` в мой каталог.

Запуск: python n102_idf_pair.py --corpus conv|live --mode raw|idf [--json-out ФАЙЛ]
"""

import json
import pathlib
import sys
from collections import Counter

DOCS = pathlib.Path("C:/Projects/Strata-3060Ti/docs")
CONV = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md/out-real")
sys.path.insert(0, str(DOCS))


def med(vals):
    vals = sorted(vals)
    return vals[len(vals) // 2] if vals else 0


def collect(paths):
    import parse_inbox as pi
    entries = []
    for md in paths:
        try:
            info = pi.build_index(md, False)
        except pi.ParseError as exc:
            print("parse_error", md.name, exc)
            continue
        for e in info["entries"]:
            e = dict(e)
            e["_file"] = md
            entries.append(e)
    return entries


def main(argv=None):
    import argparse
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", choices=("conv", "live"), required=True)
    ap.add_argument("--mode", choices=("raw", "idf"), required=True)
    ap.add_argument("--json-out")
    o = ap.parse_args(argv)

    import inbox_autopilot as ia
    paths = sorted(CONV.glob("*.md")) if o.corpus == "conv" else [DOCS / "inbox" / "LlamaStrata-3060Ti_2026-11-04_13-23.md"]
    entries = collect(paths)
    roots = {e["_file"].parent for e in entries}
    rules = ia.load_rules(ia.Root(paths[0].parent))
    allowed = ia.allowed_sections(ia.Root(paths[0].parent))
    topics = ia.topics_of()
    fitted = ia.fit_idf(entries) if o.mode == "idf" else 0
    for e in entries:
        ia.classify(e, rules, allowed, topics, ia.MIN_CONFIDENCE)
    confs = [round(float(e.get("confidence") or 0.0), 4) for e in entries]
    res = {
        "corpus": o.corpus, "mode": o.mode, "files": len(paths), "segments": len(entries),
        "idf_fitted": fitted, "roots": len(roots),
        "conf_hist": dict(Counter(confs).most_common(8)),
        "conf_nonzero": sum(1 for c in confs if c > 0),
        "conf_median": med(confs),
        "sections": dict(Counter(e.get("section") or "-" for e in entries).most_common(10)),
        "min_conf": ia.MIN_CONFIDENCE,
        "empty_topic": sum(1 for e in entries if not str(e.get("topic") or "").strip()),
        "trace_head": (entries[0].get("trace") or [])[:4] if entries else [],
    }
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if o.json_out:
        pathlib.Path(o.json_out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
