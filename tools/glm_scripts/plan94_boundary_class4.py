# -*- coding: utf-8 -*-
"""План #94, п. 1: счётчик четвёртого класса границ (goal-continuation).

Мерка ИМПОРТИРУЕТ живые предикаты, а не переписывает их:
  * `parse_inbox.human_text` - канонический предикат границы (docs/parse_inbox.py:191-204);
  * `distill_jsonl.classify_boundary` + `ENVELOPE`/`CJK` - трёхклассовый классификатор носителя.

Печатает полное разложение `type: user` без потерь, чтобы «прочие» границы нельзя было
спутать с потерей. Тела записей не печатаются никогда: только имена полей, классы и размеры.

Вызов:
  python -X utf8 plan94_boundary_class4.py --selftest
  python -X utf8 plan94_boundary_class4.py --path FILE.jsonl [--limit 60001] [--control]
  python -X utf8 plan94_boundary_class4.py --corpus DIR [--out RESULT.json]
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile

DOCS = r"C:/Projects/Strata-3060Ti/docs"
CARRIER = r"C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py"

# Контроль окна A (первые 60 001 строку живого файла A), снят 04.12 этой меркой.
CONTROL_A = {"lines": 60001, "user": 10599, "boundary": 239, "bnd": {"ordinary": 111,
             "delegated-envelope": 36, "supervise-header": 92}, "paired": 10134,
             "injected": 226, "class4": 71, "meta_no_blocks": 125, "compact": 12}

LINES = []


def say(line):
    LINES.append(line)
    print(line)


def load_live():
    sys.path.insert(0, DOCS)
    import parse_inbox as pi
    spec = importlib.util.spec_from_file_location("distill94", CARRIER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return pi, mod


def content_shape(rec):
    m = rec.get("message")
    bl = m.get("content") if isinstance(m, dict) else None
    if isinstance(bl, list):
        kinds = sorted({str(b.get("type")) for b in bl if isinstance(b, dict) and b.get("type")})
        return ("blocks", "+".join(kinds) or "пусто"), bl
    if isinstance(bl, str):
        return ("str", "str"), None
    return ("none", "нет"), None


def scan(path, limit=None):
    pi, mod = load_live()
    agg = {"lines": 0, "broken": 0, "type": collections.Counter(), "bnd": collections.Counter(),
           "boundary": 0, "paired": 0, "inj_origin": collections.Counter(),
           "inj_noorigin_shape": collections.Counter(), "compact": 0, "class4": 0,
           "bnd_origin": collections.Counter(), "inj_shape": collections.Counter(),
           "class4_chars": 0, "class4_min": None, "class4_max": 0, "user_no_hu": 0}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if limit and agg["lines"] >= limit:
                break
            agg["lines"] += 1
            try:
                rec = json.loads(line)
            except Exception:
                agg["broken"] += 1
                continue
            if not isinstance(rec, dict):
                agg["broken"] += 1
                continue
            ty = rec.get("type")
            agg["type"][str(ty)] += 1
            if ty != "user":
                continue
            ht = pi.human_text(rec)
            if ht:
                agg["boundary"] += 1
                agg["bnd"][mod.classify_boundary(ht)] += 1
                agg["bnd_origin"][origin_kind(rec)] += 1
                continue
            agg["user_no_hu"] += 1
            if rec.get("sourceToolAssistantUUID") or "toolUseResult" in rec:
                agg["paired"] += 1
                continue
            agg["inj_origin"][origin_kind(rec)] += 1
            shape, _bl = content_shape(rec)
            agg["inj_shape"][origin_kind(rec) + "|" + shape[1]] += 1
            agg["inj_noorigin_shape"][shape[1]] += 1
            if rec.get("isCompactSummary"):
                agg["compact"] += 1
            if origin_kind(rec) == "task-notification":
                agg["class4"] += 1
                n = len(_text_of(rec))
                agg["class4_chars"] += n
                agg["class4_min"] = n if agg["class4_min"] is None else min(agg["class4_min"], n)
                agg["class4_max"] = max(agg["class4_max"], n)
    agg["type"] = dict(agg["type"])
    agg["bnd"] = dict(agg["bnd"])
    agg["inj_origin"] = dict(agg["inj_origin"])
    agg["inj_shape"] = dict(agg["inj_shape"])
    agg["inj_noorigin_shape"] = dict(agg["inj_noorigin_shape"])
    agg["bnd_origin"] = dict(agg["bnd_origin"])
    return agg


def origin_kind(rec):
    o = rec.get("origin")
    if o is None:
        return "ключ_отсутствует" if "origin" not in rec else "null"
    return str(o.get("kind")) if isinstance(o, dict) else "не_словарь"


def _text_of(rec):
    m = rec.get("message")
    bl = m.get("content") if isinstance(m, dict) else None
    if isinstance(bl, list):
        return "".join(b.get("text", "") for b in bl if isinstance(b, dict) and b.get("type") == "text")
    return bl if isinstance(bl, str) else ""


def report(agg, label):
    say("== %s ==" % label)
    say("строк %d | битых %d | записей user %d" % (agg["lines"], agg["broken"], agg["type"].get("user", 0)))
    say("типы: %s" % ", ".join("%s=%d" % (k, v) for k, v in sorted(agg["type"].items())))
    say("границ human_text: %d | разбивка: %s" % (agg["boundary"],
        " ".join("%s=%d" % (k, agg["bnd"].get(k, 0)) for k in
                 ("ordinary", "delegated-envelope", "supervise-header"))))
    say("origin у границ: %s" % ", ".join("%s=%d" % (k, v) for k, v in sorted(agg["bnd_origin"].items())))
    say("user без реплики: %d = пары %d + непарные %d" % (agg["user_no_hu"], agg["paired"],
        agg["user_no_hu"] - agg["paired"]))
    say("непарные по origin.kind: %s" % ", ".join("%s=%d" % (k, v) for k, v in sorted(agg["inj_origin"].items())))
    say("непарные origin|форма: %s" % ", ".join("%s=%d" % (k, v) for k, v in sorted(agg["inj_shape"].items())))
    say("КЛАСС 4 (origin.kind=task-notification, не пара, не граница): %d" % agg["class4"])
    if agg["class4"]:
        say("  знаки в теле класса 4: мин %s макс %d сумма %d" % (agg["class4_min"], agg["class4_max"], agg["class4_chars"]))
    say("из них isCompactSummary: %d" % agg["compact"])
    lost = agg["user_no_hu"] - agg["paired"] - sum(agg["inj_origin"].values())
    say("беспотерьность: не разложено %d (обязано быть 0)" % lost)
    return lost


def selftest():
    bad = 0
    tmp = tempfile.mkdtemp(prefix="p94c4_")
    p = os.path.join(tmp, "s.jsonl")
    rows = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}]}},
        {"type": "user", "humanInput": {"text": "вопрос"}, "origin": {"kind": "human"},
         "message": {"content": [{"type": "text", "text": "вопрос"}]}},
        {"type": "user", "sourceToolAssistantUUID": "A1", "toolUseResult": {"exitCode": 1},
         "message": {"content": [{"type": "tool_result", "tool_use_id": "a0"}]}},
        {"type": "user", "isMeta": True, "origin": {"kind": "task-notification"},
         "message": {"content": [{"type": "text", "text": "y" * 400}]}},
        {"type": "user", "isMeta": True, "origin": {"kind": "human"},
         "message": {"content": []}},
        {"type": "user", "isCompactSummary": True,
         "message": {"content": [{"type": "text", "text": "z" * 90}]}},
        # К3 негативный контроль: та же инъекция, но с репликой, обязана уйти из класса 4
        {"type": "user", "humanInput": {"text": "инъекция с humanInput"},
         "origin": {"kind": "task-notification"},
         "message": {"content": [{"type": "text", "text": "w"}]}},
    ]
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    agg = scan(p)
    checks = [
        ("К1 границы = 2 (обе с непустым human_text)", agg["boundary"] == 2),
        ("К2 класс 4 = 1 (инъекция без реплики)", agg["class4"] == 1),
        ("К3 негативный: инъекция с humanInput не в классе 4", agg["class4"] == 1 and agg["boundary"] == 2),
        ("К4 пары = 1", agg["paired"] == 1),
        ("К5 compact = 1", agg["compact"] == 1),
        ("К6 беспотерьность: user 6 = границы 2 + без реплики 4", agg["type"].get("user") == 6
         and agg["user_no_hu"] == 4 and agg["boundary"] + agg["user_no_hu"] == 6),
    ]
    for name, ok in checks:
        bad += not ok
        say("%-12s | %s" % ("OK" if ok else "РАСХОЖДЕНИЕ", name))
    lost = report(agg, "синтетика selftest")
    bad += lost != 0
    leak = re.search(r"/[^\s]*[а-яё]|[а-яё][^\s]*\.(md|py|js|json|ps1|bat)", "\n".join(LINES))
    say("%-12s | К7 приватность печати: незащищённых путей нет" % ("OK" if not leak else "РАСХОЖДЕНИЕ"))
    bad += bool(leak)
    return 1 if bad else 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(newline="\n", encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--path")
    ap.add_argument("--corpus")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out")
    ap.add_argument("--control", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    rc = 0
    if a.path:
        agg = scan(a.path, a.limit or None)
        lost = report(agg, os.path.basename(a.path) + (" (окно %d)" % a.limit if a.limit else ""))
        rc = rc or lost != 0
        if a.control and a.limit == CONTROL_A["lines"]:
            have = {"user": agg["type"].get("user", 0), "boundary": agg["boundary"],
                    "paired": agg["paired"], "injected": agg["user_no_hu"] - agg["paired"],
                    "class4": agg["class4"], "compact": agg["compact"]}
            for k, want in (("user", CONTROL_A["user"]), ("boundary", CONTROL_A["boundary"]),
                            ("paired", CONTROL_A["paired"]), ("injected", CONTROL_A["injected"]),
                            ("class4", CONTROL_A["class4"]), ("compact", CONTROL_A["compact"])):
                rc = rc or have[k] != want
                say("контроль окна A %-9s: снято %6d | контроль %6d | %s" % (k, have[k], want,
                    "СОВПАДЕНИЕ" if have[k] == want else "РАСХОЖДЕНИЕ"))
            for k, want in CONTROL_A["bnd"].items():
                got = agg["bnd"].get(k, 0)
                rc = rc or got != want
                say("контроль окна A %-18s: снято %6d | контроль %6d | %s" % (k, got, want,
                    "СОВПАДЕНИЕ" if got == want else "РАСХОЖДЕНИЕ"))
    if a.corpus:
        files = []
        for dp, _dn, fn in os.walk(a.corpus):
            for f in fn:
                if f.endswith(".jsonl"):
                    files.append(os.path.join(dp, f))
        files.sort()
        tot = {"lines": 0, "broken": 0, "type": collections.Counter(), "bnd": collections.Counter(),
               "boundary": 0, "paired": 0, "inj_origin": collections.Counter(),
               "inj_shape": collections.Counter(), "inj_noorigin_shape": collections.Counter(),
               "compact": 0, "class4": 0, "bnd_origin": collections.Counter(), "user_no_hu": 0,
               "class4_chars": 0, "class4_min": None, "class4_max": 0}
        per = {}
        for fp in files:
            g = scan(fp)
            for k, v in g.items():
                if isinstance(v, (collections.Counter, dict)):
                    for kk, vv in v.items():
                        tot[k][kk] = tot[k].get(kk, 0) + vv
                elif k == "class4_min":
                    tot[k] = v if tot[k] is None else (min(tot[k], v) if v is not None else tot[k])
                elif isinstance(v, (int, float)):
                    tot[k] += v
            if g["class4"]:
                per[hashlib.sha256(fp.encode("utf-8")).hexdigest()[:16]] = g["class4"]
        tot["type"] = dict(tot["type"])
        lost = report(tot, "корпус: %d файлов" % len(files))
        rc = rc or lost != 0
        say("файлов с ненулевым классом 4: %d из %d" % (len(per), len(files)))
        if a.out:
            json.dump({"files": len(files), "agg": {k: (dict(v) if isinstance(v, collections.Counter)
                        else v) for k, v in tot.items()}, "perFile": per},
                      open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            say("носитель: %s" % a.out)
    if not a.path and not a.corpus and not a.selftest:
        say("нужен --selftest, --path или --corpus")
        return 2
    return rc


if __name__ == "__main__":
    sys.exit(main())
