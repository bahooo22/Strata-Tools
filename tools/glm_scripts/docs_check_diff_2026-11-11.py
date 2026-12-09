#!/usr/bin/env python3
"""Чем именно диск расходится с data.js: печатает файлы только с диска и только из манифеста.

    python -X utf8 glm/scripts/docs_check_diff_2026-11-11.py

`build_manifest.py --check` говорит «документов 800, на диске 801», но не называет лишнего;
без имени расхождение чинить вслепую нельзя.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
import build_manifest as bm  # noqa: E402


def js_paths():
    text = (Path(bm.DOCS) / "data.js").read_text(encoding="utf-8")
    m = re.search(r"window\.STRATA_DOCS = (\[.*?\n\]);\n", text, re.S)
    if not m:
        raise SystemExit("window.STRATA_DOCS не найден в data.js: проверка не состоялась")
    return {d["path"] for d in json.loads(m.group(1))}


def main():
    # Ручные записи manifest.js (../engine/..., ../harness/...) вне автоскана по определению:
    # сравнивать их с диском — значит получать ложный распад на 17 записей при зелёном --check.
    manual, _auto = bm.read_manifest_parts()
    extras = {e["path"].lower() for e in manual}
    on_disk = {rel.lower() for rel, _s, _t in bm.scan_disk([])}
    in_js = {p.lower() for p in js_paths()}
    only_disk = sorted(on_disk - in_js)
    only_js = sorted(in_js - on_disk - extras)
    print("на диске %d, в data.js %d, ручных extras %d (норма)"
          % (len(on_disk), len(in_js), len(extras)))
    print("только на диске (%d):" % len(only_disk))
    for p in only_disk:
        print("  %s" % p)
    print("только в data.js (%d):" % len(only_js))
    for p in only_js:
        print("  %s" % p)
    return 0 if not only_disk and not only_js else 1


if __name__ == "__main__":
    sys.exit(main())
