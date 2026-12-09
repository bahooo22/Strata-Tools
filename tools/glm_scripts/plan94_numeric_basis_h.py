"""Независимая пересъёмка площади `--model-read` по числовому базису (H, раунд 22, #94).

Мера НЕ пересказывает порог: `qualifies` и `EXIT_FAILURES` импортируются из живого носителя
`C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py`, иначе знаменатель уезжает (у A прежняя
редакция меры давала 1239 против 1279 у носителя).

Классы считаются по годным эпизодам:
  A - «без числа события»: у эпизода нет ни одного печатаемого числа события (коды выхода, счётчики
      сбоев, `is_error`); пуст структурно, потому что порог требует сбоя.
  B - «без правки в код`: `mutations == 0` и `additions + deletions + bytes_written == 0`.

Запуск:
  python -X utf8 plan94_numeric_basis_h.py --selftest
  python -X utf8 plan94_numeric_basis_h.py КОРПУС.json [--axis strata] [--blist] [--cards КАТАЛОГ]
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

CARRIER = "C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py"


def load_carrier():
    spec = importlib.util.spec_from_file_location("distill_carrier_h", CARRIER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DJ = load_carrier()
QUALIFIES = DJ.qualifies
EXIT_FAILURES = DJ.EXIT_FAILURES

EVENT_FIELDS = ("is_error", "error_tools", "probe_error", "run_failure", "interrupted")


def event_numbers(ep):
    """Печатные числа события этого эпизода: коды выхода и ненулевые счётчики сбоев."""
    out = []
    for k in sorted((ep.get("exit") or {}).keys(), key=str):
        out.append("exit:%s" % k)
    for f in EVENT_FIELDS:
        v = ep.get(f) or 0
        try:
            n = int(v)
        except (TypeError, ValueError):
            n = len(v) if isinstance(v, (list, dict, str)) else 0
        if n:
            out.append("%s:%d" % (f, n))
    for f in ("thinking", "tool_use", "tool_result", "tool_cycles", "cycles", "final_text_chars"):
        if ep.get(f):
            out.append("%s:%d" % (f, ep[f]))
    return out


def class_a(ep):
    return not event_numbers(ep)


def class_b(ep):
    return (ep.get("mutations") or 0) == 0 and (
        (ep.get("additions") or 0) + (ep.get("deletions") or 0) + (ep.get("bytes_written") or 0)) == 0


def breakdown(eps):
    """Разборка класса B по тому, чем именно держится число события."""
    nonzero_code = nonprobe_only = code_only = 0
    for ep in eps:
        codes = [str(k) for k, v in (ep.get("exit") or {}).items() if v]
        has_bad_code = any(k in EXIT_FAILURES for k in codes)
        nonprobe_fail = int(ep.get("is_error") or 0) > 0 or bool(ep.get("error_tools"))
        if has_bad_code and nonprobe_fail:
            nonzero_code += 1
        elif nonprobe_fail:
            nonprobe_only += 1
        elif has_bad_code:
            code_only += 1
    return {"ненулевой код выхода + сбой не-зонда": nonzero_code,
            "только сбой не-зонда": nonprobe_only,
            "только ненулевой код выхода": code_only}


def measure(eps, axis=None):
    if axis:
        eps = [e for e in eps if (e.get("attribution") or {}).get("project") == axis]
    good = [e for e in eps if QUALIFIES(e)]
    a = [e for e in good if class_a(e)]
    b = [e for e in good if class_b(e)]
    print("вход: эпизодов %d%s | годных по носителю %d"
          % (len(eps), " (ось %s)" % axis if axis else "", len(good)))
    print("класс A (без числа события): %d (%.1f %%)" % (len(a), 100.0 * len(a) / max(1, len(good))))
    print("класс B (без правки в код): %d (%.1f %%)" % (len(b), 100.0 * len(b) / max(1, len(good))))
    return good, a, b


def selftest():
    ok = []
    base = {"thinking": 1, "tool_use": 2, "final_text_chars": 10, "exit": {"0": 1},
            "is_error": 1, "chunk_id": "x01"}
    ok.append(("порог импортирован, не пересказан",
               QUALIFIES(base) and "qualifies" in dir(DJ) and bool(EXIT_FAILURES)))
    ok.append(("сбой по is_error годен, без сбоя - нет",
               QUALIFIES(base) and not QUALIFIES({**base, "is_error": 0, "exit": {"0": 1}})))
    ok.append(("ненулевой код выхода годит без is_error",
               QUALIFIES({**base, "is_error": 0, "exit": {"1": 1}})))
    ok.append(("класс A пуст на годном с кодом выхода", not class_a(base)))
    ok.append(("класс A красен на гоном без чисел", class_a({**base, "exit": {}, "is_error": 0,
                                                             "thinking": 0, "tool_use": 0,
                                                             "final_text_chars": 0})))
    ok.append(("класс B: нули во всех полях правки", class_b(base)))
    ok.append(("класс C: bytes_written снимает B", not class_b({**base, "bytes_written": 7})))
    ok.append(("класс C: additions снимает B", not class_b({**base, "additions": 1})))
    ok.append(("класс C: mutations снимает B", not class_b({**base, "mutations": 2})))
    for n, (name, res) in enumerate(ok, 1):
        print("канарейка %d | %-38s | %s" % (n, name, "OK" if res else "ПРОВАЛ"))
    print("SELFTEST:", "PASS" if all(r for _, r in ok) else "FAIL")
    return 0 if all(r for _, r in ok) else 1


def cards_check(d):
    """По готовой партии карточек: сколько карт «без правки в код» и сколько без цифр вообще."""
    names = sorted(f for f in os.listdir(d) if f.endswith(".md"))
    by_id = {}
    # chunk_id карточки печатается в её теле в форме `chunk_id=<hex>`
    for f in names:
        txt = open(os.path.join(d, f), encoding="utf-8").read()
        m = re.search(r"chunk_id[=:\s]+([0-9a-f]{16})", txt)
        if m:
            by_id[m.group(1)] = txt
    print("карточек в %s: %d | с разобранным chunk_id: %d" % (d, len(names), len(by_id)))
    return by_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", nargs="?")
    ap.add_argument("--axis")
    ap.add_argument("--blist", action="store_true")
    ap.add_argument("--cards")
    ap.add_argument("--ids")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    if not a.corpus:
        print("нужен путь корпуса r15")
        raise SystemExit(2)
    raw = open(a.corpus, "rb").read()
    print("корпус | %d Б | sha256 %s" % (len(raw), hashlib.sha256(raw).hexdigest()[:12]))
    data = json.loads(raw.decode("utf-8"))
    eps = data["episodes"] if isinstance(data, dict) and "episodes" in data else data
    print("эпизодов в файле: %d" % len(eps))
    dist = collections.Counter((e.get("attribution") or {}).get("project") or "other" for e in eps)
    print("распределение по attribution.project:", dict(dist.most_common(6)))
    good, a_list, b_list = measure(eps, a.axis)
    if a.axis:
        for ax, cnt in dist.most_common():
            if cnt:
                print("  ось %-22s эпизодов %d" % (ax, cnt))
    if a.ids:
        want = a.ids.split(",")
        hits = [w for w in want if any(e["chunk_id"] == w for e in b_list)]
        print("пилотная тройка в классе B: %d из %d | %s"
              % (len(hits), len(want), " | ".join(hits) or "нет"))
    if a.blist:
        bd = breakdown(b_list)
        print("разборка класса B по числу события: %s | сумма %d"
              % (bd, sum(bd.values())))
        print("список chunk_id класса B (%d):" % len(b_list))
        print(" | ".join(sorted(e["chunk_id"] for e in b_list)))
    if a.cards:
        by_id = cards_check(a.cards)
        want = {e["chunk_id"] for e in good if class_b(e)}
        inter = sorted(set(by_id) & want)
        nodigit = sorted(cid for cid, txt in by_id.items()
                         if not any(re.search(r"\d", v) for k, v in
                                    DJ.card_blocks(txt).items()
                                    if k in DJ.NUMBERED_BLOCKS))
        print("карточек партии без правки в код: %d | карточек без цифры в числовых блоках: %d"
              % (len(inter), len(nodigit)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
