"""Сравнивает собранный data.js с тем, что даёт диск, и печатает первые расхождения.

Диагностика для приёмки #94: гейт build_manifest.py --check печатает только вердикт
«ОТСТАЛ», без указания причины. Скрипт пересобирает payload в памяти (без записи в
DATA) и находит отличающиеся записи по偏移.

Запуск: python -X utf8 plan94_payload_diff.py <дир-с-деревом-docs>
"""

import difflib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def main(tree: str) -> int:
    root = Path(tree).resolve()
    sys.path.insert(0, str(root))
    import build_manifest as bm

    notes: list = []
    auto = bm.auto_entries_for(notes)
    docs, notes2, _, charts = bm.build(auto_entries=auto)
    sections, topics = bm.read_sections(), bm.read_topics()
    catalog = bm.load_tag_catalog()
    want = bm.payload(sections, topics, docs, catalog)
    have = Path(bm.DATA).read_text(encoding="utf-8")

    print("дерево:", root)
    print("DATA:", bm.DATA, len(have.encode("utf-8")), "Б")
    print("пересборка:", len(want.encode("utf-8")), "Б")
    if have == want:
        print("РАВНЫ")
        return 0

    # Линейный префикс/суффикс: difflib.SequenceMatcher на 7 МБ не завершается за разумное время.
    lo, hi = 0, min(len(have), len(want))
    while lo < hi and have[lo] == want[lo]:
        lo += 1
    a, b = have[lo:], want[lo:]
    tail = 0
    while tail < min(len(a), len(b)) and a[len(a) - 1 - tail] == b[len(b) - 1 - tail]:
        tail += 1
    print("первое расхождение: смещение %d | длина файла %d, пересборки %d | общий хвост %d" % (
        lo, len(have), len(want), tail))
    left_a = have[max(0, lo - 200):lo]
    k = left_a.rfind("{")
    print("контекст до: ...%s" % have[max(0, k - 60):lo].replace("\n", "\\n")[-220:])
    print("файл после: %r" % have[lo:len(a) - tail + lo][:200].replace("\n", "\\n"))
    print("диск после: %r" % want[lo:len(b) - tail + lo][:200].replace("\n", "\\n"))

    def records(text: str, name: str):
        start = text.index(name)
        bracket = text.index("[", start)
        obj, _ = json.JSONDecoder().raw_decode(text[bracket:])
        return obj

    file_recs = records(have, "STRATA_DOCS")
    disk_recs = records(want, "STRATA_DOCS")
    print("записей: файл %d, диск %d" % (len(file_recs), len(disk_recs)))
    fp = [r.get("path") for r in file_recs]
    dp = [r.get("path") for r in disk_recs]
    if fp != dp:
        only_f = [p for p in fp if p not in set(dp)]
        only_d = [p for p in dp if p not in set(fp)]
        print("порядок/состав путей различается: только в файле %s | только с диска %s" % (
            only_f[:5], only_d[:5]))
    same_path_diff = 0
    shown = 0
    for f, d in zip(file_recs, disk_recs):
        if f == d:
            continue
        same_path_diff += 1
        if shown < 5:
            keys = [k for k in set(f) | set(d) if f.get(k) != d.get(k)]
            print("!== %s поля %s" % (f.get("path"), keys))
            for k in keys:
                fv, dv = str(f.get(k)), str(d.get(k))
                print("   %s: файл=%r(%d) диск=%r(%d)" % (k, fv[:70], len(fv), dv[:70], len(dv)))
            shown += 1
    print("различающихся записей:", same_path_diff)
    file_ch = records(have, "STRATA_CHARTS") if "STRATA_CHARTS" in have else []
    disk_ch = records(want, "STRATA_CHARTS") if "STRATA_CHARTS" in want else []
    ch_diff = sum(1 for f, d in zip(file_ch, disk_ch) if f != d)
    print("charts: записей файл %d диск %d, различается %d" % (len(file_ch), len(disk_ch), ch_diff))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
