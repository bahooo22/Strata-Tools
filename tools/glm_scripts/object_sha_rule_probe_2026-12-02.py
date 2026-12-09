# -*- coding: utf-8 -*-
"""Проверяет, каким правилом агрегации получен объектный SHA-256 из per-file SHA.

Источник — только канон: docs/meta/qoder-logs-all-2026-11-30.files.json. В каждой
строке summary.files содержит per-file sha256, а summary.sha256 — отпечаток объекта,
напечатанный в статье. Диск не читается, поэтому вывод не зависит от целостности
томов и от того, живы ли исходные логи.

Перебираются кандидаты: порядок (как в списке / сортировка по пути / по hex),
полезная нагрузка (только hex, hex+путь, путь, путь+размер, пары key=value),
разделитель (нет / \\n / ,) и представление digest (hex-строка / сырые байты).

Вызов:
    python -X utf8 object_sha_rule_probe_2026-12-02.py
    python -X utf8 object_sha_rule_probe_2026-12-02.py --selftest
Результат: glm/2026-12-02_session/qoder-logs-coverage/object-sha-rule.json
"""
import argparse
import hashlib
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

FILES_JSON = r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs-all-2026-11-30.files.json"
OUT_JSON = os.path.expandvars(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-coverage/object-sha-rule.json")


def orderings(files):
    yield "listed", files
    yield "sorted_path", sorted(files, key=lambda e: e.get("path", ""))
    yield "sorted_sha", sorted(files, key=lambda e: e.get("sha256", ""))


def payloads(files, mode):
    for e in files:
        h = e.get("sha256", "")
        p = e.get("path", "")
        b = str(e.get("bytes", ""))
        if mode == "hex":
            yield h
        elif mode == "hex_nl_path":
            yield h + " " + p
        elif mode == "path_colon_sha":
            yield p + ":" + h
        elif mode == "path_eq_sha":
            yield p + "=" + h
        elif mode == "path_only":
            yield p
        elif mode == "path_bytes":
            yield p + " " + b
        elif mode == "sha_bytes":
            yield h + " " + b
        elif mode == "bytes_colon_sha":
            yield b + ":" + h


def candidates(files):
    for oname, ordered in orderings(files):
        for pmode in ("hex", "hex_nl_path", "path_colon_sha", "path_eq_sha",
                      "path_only", "path_bytes", "sha_bytes", "bytes_colon_sha"):
            text = "".join(payloads(ordered, pmode))
            yield f"{oname}|{pmode}|join|raw_text", hashlib.sha256(text.encode("utf-8")).hexdigest()
            for sep_name, sep in (("nosep", ""), ("nl", "\n"), ("comma", ",")):
                joined = sep.join(payloads(ordered, pmode))
                yield (f"{oname}|{pmode}|{sep_name}|as_text",
                       hashlib.sha256(joined.encode("utf-8")).hexdigest())
                if pmode == "hex":
                    try:
                        raw = b"".join(bytes.fromhex(x) for x in payloads(ordered, "hex"))
                        yield (f"{oname}|{pmode}|{sep_name}|as_bytes",
                               hashlib.sha256(raw).hexdigest())
                    except ValueError:
                        pass


def build_object(rows):
    result = {}
    for r in rows:
        s = r.get("summary") or {}
        files = s.get("files") or []
        if isinstance(files, str):
            continue
        oid = r.get("objectId")
        result[oid] = {"recorded": s.get("sha256"), "files": files,
                       "rowFiles": r.get("files"), "rowPath": r.get("path")}
    return result


def run(objects, limit=None):
    rule_hits = {}
    rule_total = 0
    per_object = {}
    items = list(objects.items())
    if limit:
        items = items[:limit]
    for oid, rec in items:
        files = rec["files"]
        if not files or not rec["recorded"]:
            per_object[oid] = {"state": "no-data"}
            continue
        matched = []
        for name, value in candidates(files):
            rule_total += 1
            if value == rec["recorded"]:
                matched.append(name)
            rule_hits.setdefault(name, 0)
        for name in matched:
            rule_hits[name] += 1
        single = len(files) == 1
        trivial = single and files[0].get("sha256") == rec["recorded"]
        per_object[oid] = {"state": "matched" if matched else "unmatched",
                           "rules": matched, "fileCount": len(files),
                           "objShaIsFileSha": trivial}
    return rule_hits, per_object


def selftest():
    print("=== самопроверка меры ===")
    d = hashlib.sha256(b"abc").hexdigest()
    e = hashlib.sha256(b"def").hexdigest()
    files = [{"path": "b.jsonl", "sha256": e, "bytes": 3},
             {"path": "a.jsonl", "sha256": d, "bytes": 3}]
    got = dict(candidates(files))
    checked = len(got)
    print(f"кандидатов на объект: {checked}, правило записано: {len(got) > 0}")
    # эталонная утечка: объект = hex-конкатенация в порядке списка
    want = hashlib.sha256((e + d).encode()).hexdigest()
    probe = {"x": {"recorded": want, "files": files, "rowFiles": 2, "rowPath": "z"}}
    hits, per = run(probe)
    ok = per["x"]["state"] == "matched" and "listed|hex|nosep|as_text" in per["x"]["rules"]
    print(f"эталон (конкатенация hex в порядке списка) опознан: {ok}")
    print(f"правило из списка: {per['x']['rules'][:3]}")
    # негатив: отпечаток не из этого набора
    bad = {"y": {"recorded": "0" * 64, "files": files, "rowFiles": 2, "rowPath": "z"}}
    _, perp = run(bad)
    print(f"негатив (0*64) даёт unmatched: {perp['y']['state'] == 'unmatched'}")
    return 0 if (checked > 20 and ok and perp["y"]["state"] == "unmatched") else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=OUT_JSON)
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    data = json.load(open(FILES_JSON, encoding="utf-8"))
    objects = build_object(data["rows"])
    multi = {k: v for k, v in objects.items() if len(v["files"]) > 1}
    single = {k: v for k, v in objects.items() if len(v["files"]) == 1}
    print(f"объектов: всего {len(objects)}, однофайловых {len(single)}, многофайловых {len(multi)}")
    hits_m, per_m = run(multi, a.limit)
    hits_s, per_s = run(single, a.limit)
    rule_names = sorted(set(hits_m) | set(hits_s))
    agg = {rn: (hits_s.get(rn, 0), hits_m.get(rn, 0)) for rn in rule_names}
    best = sorted(agg.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:8]
    print("=== правила: совпадено (однофайловые / многофайловые) ===")
    for rn, (ns, nm) in best:
        print(f"  {ns}/{len(single)}  {nm}/{len(multi)}  {rn}")
    fully = [rn for rn, (ns, nm) in agg.items() if nm == len(multi) and ns == len(single)]
    print(f"полностью воспроизводящих правило: {fully if fully else 'нет'}")
    unmatched = [k for k, v in per_m.items() if v.get("state") == "unmatched"]
    print(f"многофайловых без совпадения: {len(unmatched)}")
    if unmatched:
        k = unmatched[0]
        print(f"  пример {k}: файлов {len(objects[k]['files'])}, записано {per_m[k]['fileCount']}")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"source": FILES_JSON, "counts": {"objects": len(objects),
               "single": len(single), "multi": len(multi), "rules": len(rule_names)},
               "perRule": {rn: {"single": s, "multi": m} for rn, (s, m) in agg.items()},
               "fullyReproducing": fully,
               "singleDetail": {k: {"objShaIsFileSha": v.get("objShaIsFileSha"),
                                    "rules": v.get("rules", [])} for k, v in per_s.items()},
               "multiUnmatched": unmatched,
               "multiDetail": {k: v for k, v in per_m.items()}},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("записано:", a.out)


if __name__ == "__main__":
    main()
