"""Тотальная сверка носителя data.js с файлами на диске: тела inline-записей и метаданные всех.

Сборщик кладёт в `content` текст файла с нормализованными переносами (read_text) и ничего в
тексте не меняет (sanitize_entry правит только title/summary/headings). Значит для записей с
inline=True побайтовое равенство content против диска — проверяемое утверждение, и его надо
мерить тотально, а не на выборке. Для записей вне носителя (inline=False) тел в data.js нет,
и проверяется другое: путь жив, `bytes`/`lines` равны диску, и известно, где лежит единственный
экземпляр полного текста — это решает, что потеряется при удалении исходников в #66/#75.

Запуск: python -X utf8 article_body_total_verify_2026-12-02.py [--selftest]
Выход: glm/2026-12-02_session/qoder-logs-coverage/article-bodies.json
rc: 0 — всё сошлось, 3 — есть расхождения, 4 — мёртвая мерка или selftest не прошёл.
"""

import hashlib
import io
import json
import os
import sys
import time

DOCS = "C:/Projects/Strata-3060Ti/docs"
REPO = "C:/Projects/Strata-3060Ti"
GLM = "E:/eXample/Documents/Source/Github/_work_with_llm/glm"
OUT = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-coverage/article-bodies.json"
sys.path.insert(0, DOCS)
import build_manifest as bm  # noqa: E402


def norm(raw):
    return raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def where(rel_abs):
    """Где лежит файл: в git-каноне docs, в ядре engine, в рабочем каталоге glm или вне."""
    target = rel_abs.replace("\\", "/").lower()
    for name, root in (("docs", DOCS), ("engine", REPO + "/engine"), ("glm", GLM)):
        base = os.path.abspath(root).replace("\\", "/").lower()
        if target == base or target.startswith(base + "/"):
            return name
    return "вне-канона(" + target[0].upper() + ":)"


def selftest():
    """Сравнение обязано уметь краснеть: та же строка с разными переносами равна, а подмена — нет."""
    same = hashlib.sha256(norm(b"x\r\ny\r").encode("utf-8")).hexdigest() == \
        hashlib.sha256("x\ny\n".encode("utf-8")).hexdigest()
    poisons = hashlib.sha256(norm(b"x\r\ny").encode("utf-8")).hexdigest() != \
        hashlib.sha256("x\nZ".encode("utf-8")).hexdigest()
    print("selftest: нормализация переносов равна: %s, подменённое тело ловится: %s" % (same, poisons))
    return 0 if (same and poisons) else 4


def main():
    if "--selftest" in sys.argv:
        return selftest()
    data = bm.read_data("STRATA_DOCS")
    if data is None:
        print("STRATA_DOCS не читается из data.js")
        return 4
    eq, ne, nocontent, missing, flag_bad, meta_bad = [], [], [], [], [], []
    by_kind_all, outside_where, outside_reasons = {}, {}, {}
    outside_bytes = 0
    checked_bytes = 0
    t0 = time.time()
    for v in data:
        if not isinstance(v, dict) or "path" not in v:
            continue
        rel = v.get("path") or ""
        kind = v.get("kind") or "?"
        by_kind_all[kind] = by_kind_all.get(kind, 0) + 1
        if bool(v.get("inline")) != (v.get("content") is not None):
            flag_bad.append({"path": rel, "inline": v.get("inline"),
                             "hasContent": v.get("content") is not None})
        p = os.path.abspath(os.path.join(DOCS, rel.replace("/", os.sep)))
        if not os.path.isfile(p):
            missing.append({"path": rel, "inline": bool(v.get("inline"))})
            continue
        raw = open(p, "rb").read()
        disk = norm(raw)
        checked_bytes += len(raw)
        if v.get("bytes") != len(raw) or v.get("lines") != len(disk.splitlines()):
            meta_bad.append({"path": rel, "recBytes": v.get("bytes"), "diskBytes": len(raw),
                             "recLines": v.get("lines"), "diskLines": len(disk.splitlines())})
        if v.get("content") is None:
            loc = where(p)
            outside_where[loc] = outside_where.get(loc, 0) + 1
            outside_bytes += len(raw)
            reason = ("размер" if len(raw) > bm.INLINE_MAX
                      else "утечка" if bm.split_chat_export.has_public_leak(disk)
                      else "авто-нарезка" if any(m in disk[:1200] for m in bm.AUTO_MARKS)
                      else "иное")
            outside_reasons[reason] = outside_reasons.get(reason, 0) + 1
            nocontent.append({"path": rel, "kind": kind, "bytes": len(raw), "where": loc,
                              "reason": reason})
            continue
        a = hashlib.sha256(v["content"].encode("utf-8")).hexdigest()
        b = hashlib.sha256(disk.encode("utf-8")).hexdigest()
        item = {"path": rel, "kind": kind, "diskBytes": len(raw),
                "carrierBytes": len(v["content"].encode("utf-8")),
                "shaCarrier": a[:16], "shaDisk": b[:16]}
        (eq if a == b else ne).append(item)
    res = {
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%S+03:00"),
        "carrierSha256": hashlib.sha256(open(bm.DATA, "rb").read()).hexdigest(),
        "records": len(data),
        "recordsSeen": sum(by_kind_all.values()),
        "byKind": dict(sorted(by_kind_all.items(), key=lambda kv: -kv[1])),
        "inlineChecked": len(eq) + len(ne),
        "byteEqual": len(eq),
        "byteMismatched": len(ne),
        "outsideCarrier": len(nocontent),
        "outsideBytes": outside_bytes,
        "outsideByWhere": dict(sorted(outside_where.items(), key=lambda kv: -kv[1])),
        "outsideByReason": dict(sorted(outside_reasons.items(), key=lambda kv: -kv[1])),
        "outsideByKind": {},
        "outsideList": [{"path": it["path"], "kind": it["kind"], "bytes": it["bytes"],
                         "where": it["where"]} for it in nocontent],
        "metadataMismatched": len(meta_bad),
        "unreadable": len(missing),
        "flagMismatch": len(flag_bad),
        "diskBytesRead": checked_bytes,
        "seconds": round(time.time() - t0, 2),
        "mismatches": ne[:40],
        "missingList": missing[:20],
        "flagBad": flag_bad[:20],
        "metaBad": meta_bad[:20],
    }
    for it in nocontent:
        k = it["kind"]
        res["outsideByKind"][k] = res["outsideByKind"].get(k, 0) + 1
    with io.open(OUT, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("записей в носителе %d, разобрано %d, с телом %d, без тела %d" % (
        res["records"], res["recordsSeen"], res["inlineChecked"], res["outsideCarrier"]))
    print("тела побайтово равны диску: %d, расхождений: %d" % (res["byteEqual"], res["byteMismatched"]))
    print("метаданные bytes/lines совпали у всех: %s (расхождений %d)" % (
        not meta_bad, res["metadataMismatched"]))
    print("файлов нет на диске: %d, флаг inline против тела: %d" % (
        res["unreadable"], res["flagMismatch"]))
    print("прочитано с диска МиБ: %.1f за %.1f с" % (res["diskBytesRead"] / (1 << 20), res["seconds"]))
    print("вне носителя: %d файлов, %.1f МиБ, по размещению: %s" % (
        res["outsideCarrier"], res["outsideBytes"] / (1 << 20), res["outsideByWhere"]))
    print("вне носителя по видам: %s" % dict(sorted(res["outsideByKind"].items(), key=lambda kv: -kv[1])))
    print("причины non-inline: %s" % res["outsideByReason"])
    if ne:
        print("первые расхождения тела:")
        for m in ne[:8]:
            print("  %s carrier=%d disk=%d %s…/%s…" % (m["path"], m["carrierBytes"], m["diskBytes"],
                                                       m["shaCarrier"], m["shaDisk"]))
    if meta_bad:
        print("первые расхождения метаданных:", meta_bad[:3])
    print("записано:", OUT)
    if res["recordsSeen"] == 0 or res["inlineChecked"] == 0:
        print("МЕРКА НИЧЕГО НЕ ПРОВЕРИЛА (разобрано %d, с телом %d) — зелёный невалиден" % (
            res["recordsSeen"], res["inlineChecked"]))
        return 4
    return 3 if (ne or missing or flag_bad or meta_bad or outside_reasons.get("иное")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
