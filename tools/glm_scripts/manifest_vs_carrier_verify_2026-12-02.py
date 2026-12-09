"""Тотальная сверка manifest.js с data.js и с диском: третий носитель каталога.

`build_manifest.py --check` сравнивает байты `data.js` и `charts-data.js` и краснеет при
расхождении, а справочные числа `manifest.js` печатает только замечанием ("manifest говорит
N строк, на диске M") и на rc не влияет. Значит зелёный гейт сам по себе не доказывает, что
ручной слой метаданных (`window.STRATA_DOCS` в manifest.js) согласован с собранным носителем и
файлами. Здесь меряется ровно это: для каждой строки manifest.js ищется запись data.js того же
пути и сравниваются поля, а числа `bytes`/`lines` дополнительно сверяются с диском.

Парсер manifest.js и нормализация текста берутся из самого сборщика, чтобы не заводить копию
правил, которая может разойтись с ним.

Запуск: python -X utf8 manifest_vs_carrier_verify_2026-12-02.py [--selftest]
Выход: glm/2026-12-02_session/qoder-logs-coverage/manifest-vs-carrier.json
rc: 0 — расхождений нет, 3 — есть, 4 — мёртвая мерка или selftest не прошёл.
"""

import io
import json
import os
import sys
import time

DOCS = "C:/Projects/Strata-3060Ti/docs"
OUT = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-coverage/manifest-vs-carrier.json"
sys.path.insert(0, DOCS)
import build_manifest as bm  # noqa: E402

FIELDS = ("section", "date", "kind", "lines", "bytes")


def disk_facts(rel):
    p = os.path.abspath(os.path.join(DOCS, rel.replace("/", os.sep)))
    if not os.path.isfile(p):
        return None
    raw = open(p, "rb").read()
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    return {"bytes": len(raw), "lines": len(text.splitlines())}


def selftest():
    """Мерка обязана краснеть: расхождение в одном поле ловится, совпадение — нет."""
    a = {"path": "x.md", "lines": 10, "bytes": 100, "kind": "md", "section": "s", "date": "2026-01-01"}
    b = dict(a)
    clean = bm_diff(a, b) == []
    b["lines"] = 11
    caught = len(bm_diff(a, b)) == 1
    print("selftest: совпадение чисто: %s, изменённое поле ловится: %s" % (clean, caught))
    return 0 if (clean and caught) else 4


def bm_diff(man, carr):
    """Поля, в которых ручная строка manifest.js расходится с записью data.js."""
    return [f for f in FIELDS if man.get(f) != carr.get(f)]


def main():
    if "--selftest" in sys.argv:
        return selftest()
    data = bm.read_data("STRATA_DOCS")
    manual, auto = bm.read_manifest_parts()
    if not data or not (manual or auto):
        print("МЕРКА НИЧЕГО НЕ ЧИТАЕТ: записей data.js %d, строк manifest.js %d+%d" % (
            len(data or []), len(manual), len(auto)))
        return 4
    by_path = {}
    dup_carrier = []
    for v in data:
        if isinstance(v, dict) and v.get("path"):
            if v["path"] in by_path:
                dup_carrier.append(v["path"])
            by_path[v["path"]] = v
    res = {"manual": len(manual), "auto": len(auto), "carrier": len(by_path),
           "carrierDupPaths": dup_carrier[:10]}
    t0 = time.time()
    disk_bytes = 0
    for label, rows in (("manual", manual), ("auto", auto)):
        miss, field_bad, disk_bad, gone = [], [], [], []
        for m in rows:
            rel = m.get("path")
            c = by_path.get(rel)
            if c is None:
                gone.append(rel)
                continue
            d = bm_diff(m, c)
            if d:
                field_bad.append({"path": rel, "fields": d,
                                  "manifest": {k: m.get(k) for k in d},
                                  "carrier": {k: c.get(k) for k in d}})
            facts = disk_facts(rel)
            if facts is None:
                miss.append(rel)
                continue
            disk_bytes += facts["bytes"]
            if (m.get("bytes"), m.get("lines")) != (facts["bytes"], facts["lines"]):
                disk_bad.append({"path": rel, "manifestBytes": m.get("bytes"),
                                 "diskBytes": facts["bytes"], "manifestLines": m.get("lines"),
                                 "diskLines": facts["lines"],
                                 "carrierBytes": c.get("bytes"), "carrierLines": c.get("lines")})
        res[label] = {"rows": len(rows), "inCarrier": len(rows) - len(gone),
                      "absentFromCarrier": len(gone), "absentPaths": gone[:10],
                      "noFileOnDisk": len(miss), "missingPaths": miss[:10],
                      "fieldsDifferFromCarrier": len(field_bad),
                      "fieldSamples": field_bad[:10],
                      "fieldsDifferFromDisk": len(disk_bad), "diskSamples": disk_bad[:10]}
    covered = {m.get("path") for m in manual + auto}
    res["carrierPathsNotInManifest"] = len([p for p in by_path if p not in covered])
    res["carrierNotInManifestSample"] = [p for p in by_path if p not in covered][:10]
    res["diskBytesRead"] = disk_bytes
    res["seconds"] = round(time.time() - t0, 2)
    bad = 0
    for k in ("manual", "auto"):
        bad += res[k]["absentFromCarrier"] + res[k]["noFileOnDisk"] + \
            res[k]["fieldsDifferFromCarrier"] + res[k]["fieldsDifferFromDisk"]
    bad += res["carrierPathsNotInManifest"] + len(dup_carrier)
    res["totalDivergences"] = bad
    with io.open(OUT, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    for k in ("manual", "auto"):
        r = res[k]
        print("%s: строк %d, в носителе %d, вне носителя %d, файла нет на диске %d, "
              "поля против data.js %d, bytes/lines против диска %d" % (
                  k, r["rows"], r["inCarrier"], r["absentFromCarrier"], r["noFileOnDisk"],
                  r["fieldsDifferFromCarrier"], r["fieldsDifferFromDisk"]))
    print("строк в manifest.js: ручных %d, авто %d; записей в data.js %d" % (
        res["manual"]["rows"], res["auto"]["rows"], res["carrier"]))
    print("путей в data.js без строки в manifest.js: %d, дублей путей в носителе: %d" % (
        res["carrierPathsNotInManifest"], len(dup_carrier)))
    print("прочитано с диска МиБ: %.1f за %.1f с" % (res["diskBytesRead"] / (1 << 20), res["seconds"]))
    if res["manual"]["rows"] + res["auto"]["rows"] == 0 or res["carrier"] == 0:
        print("МЕРКА НИЧЕГО НЕ СРАВНИЛА — зелёный невалиден")
        return 4
    print("итог расхождений: %d" % bad)
    print("записано:", OUT)
    return 3 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
