"""Мера числового базиса эпизода для площади `--model-read` (план #94, п. 2 и п. 4).

Зачем: хозяин отверг счётчики инструментов как лицо статьи, поэтому карточка обязана опираться на
снятое число СОБЫТИЯ (правка легла в код, ненулевой код выхода, реальное падение процесса), а не на
счётчик циклов и не на число ошибок-зондов (п. 4: E4 - рабочий зонд, не дефект).

Порог карточки берётся НЕ моей копией, а функцией `qualifies()` живого носителя: прежняя редакция
меры пересказывала порог сама и получила 1239 против 1279 у носителя.

Вызов:
  python -X utf8 plan94_numeric_basis.py СНИМОК.json [--axis strata] [--carrier distill_jsonl.py]
                                                 [--json ФАЙЛ]
  python -X utf8 plan94_numeric_basis.py --selftest

Приватность: печатаются только chunk_id и счётчики; тексты лога в вывод не попадают.
"""
import importlib.util
import json
import sys

PROBE_TOOLS = ("Read", "Glob", "Grep", "LS")


def load_carrier(path):
    spec = importlib.util.spec_from_file_location("distill_carrier", path)
    if spec is None or spec.loader is None:
        raise SystemExit("отказ: носитель не читается - %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("qualifies", "EXIT_FAILURES"):
        if not hasattr(mod, name):
            raise SystemExit("отказ: в носителе нет %s - мера неприменима" % name)
    return mod


def event_numbers(ep, failures):
    keys = {str(x) for x in failures}
    hits = []
    if int(ep.get("additions") or 0) + int(ep.get("deletions") or 0) > 0:
        hits.append("правка в код")
    if int(ep.get("bytes_written") or 0) > 0:
        hits.append("байты записи")
    if any(str(code) in keys for code in (ep.get("exit") or {})):
        hits.append("ненулевой код выхода")
    if ep.get("run_failure"):
        hits.append("падение процесса")
    real_errors = int(ep.get("is_error") or 0) - int(ep.get("probe_error") or 0)
    if real_errors > 0:
        hits.append("сбой не-зонда")
    return hits


def no_landed_change(ep):
    """Класс B: эпизод годен по порогу, но в него не легло ни одной правки - «число результата» взять не из чего."""
    return (int(ep.get("additions") or 0) + int(ep.get("deletions") or 0)
            + int(ep.get("bytes_written") or 0)) == 0 and int(ep.get("mutations") or 0) == 0


def measure(episodes, want_axis, carrier):
    pool = [e for e in episodes
            if want_axis is None or (e.get("attribution") or {}).get("project") == want_axis]
    fit = [e for e in pool if carrier.qualifies(e)]
    thin = [e for e in fit if not event_numbers(e, carrier.EXIT_FAILURES)]
    nochange = [e for e in fit if no_landed_change(e)]
    return pool, fit, thin, nochange


GOOD = {"chunk_id": "a" * 16, "attribution": {"project": "strata"}, "thinking": 2, "tool_use": 3,
        "is_error": 1, "probe_error": 0, "final_text_chars": 120, "additions": 4, "deletions": 0,
        "bytes_written": 0, "exit": {"1": 2}, "run_failure": False}
PROBE_ONLY = {"chunk_id": "b" * 16, "attribution": {"project": "strata"}, "thinking": 1,
              "tool_use": 2, "is_error": 3, "probe_error": 3, "final_text_chars": 80,
              "additions": 0, "deletions": 0, "bytes_written": 0, "exit": {"0": 5},
              "run_failure": False, "cycles": 9}
CLEAN = dict(PROBE_ONLY, chunk_id="c" * 16, is_error=0, probe_error=0, exit={})


def selftest():
    class Stub:
        EXIT_FAILURES = ("1", "2", "127", "128")

        @staticmethod
        def qualifies(ep):
            return (ep["thinking"] >= 1 and ep["tool_use"] >= 2
                    and (any(k in ep["exit"] for k in Stub.EXIT_FAILURES) or ep["is_error"] > 0)
                    and ep["final_text_chars"] > 0)

    code_only = dict(PROBE_ONLY, chunk_id="d" * 16, exit={"1": 1, "0": 7})
    checks = (
        ("канарейка 1: правка в код даёт базис", event_numbers(GOOD, Stub.EXIT_FAILURES) != []),
        ("канарейка 2: только ошибки-зонды базисом не считаются",
         event_numbers(PROBE_ONLY, Stub.EXIT_FAILURES) == []),
        ("канарейка 3: циклы и байты итога базисом не считаются",
         PROBE_ONLY["cycles"] == 9 and not event_numbers(PROBE_ONLY, Stub.EXIT_FAILURES)),
        ("канарейка 4: пустой вход даёт нулевой знаменатель, а не молчание",
         measure([], "strata", Stub)[1] == []),
        ("канарейка 5: код выхода в строковой форме носителя даёт базис",
         event_numbers(code_only, Stub.EXIT_FAILURES) == ["ненулевой код выхода"]),
    )
    ok = True
    for name, cond in checks:
        print(("OK  " if cond else "FAIL") + " " + name)
        ok = ok and bool(cond)
    pool, fit, thin, nochange = measure([GOOD, PROBE_ONLY, CLEAN], "strata", Stub)
    gate = len(fit) == 2 and len(thin) == 1
    print(("OK  " if gate else "FAIL") + " канарейка 6: тонкий базис отделён от годного (2 годных, 1 тонкий)")
    write_only = dict(PROBE_ONLY, chunk_id="e" * 16, bytes_written=4096)
    check7 = [str(e["chunk_id"]) for e in nochange] == [str(PROBE_ONLY["chunk_id"])]
    gate7 = check7 and not any(str(e["chunk_id"]) == GOOD["chunk_id"] for e in nochange)
    print(("OK  " if gate7 else "FAIL")
          + " канарейка 7: класс «без правки в код» берёт годный без мутации и отвергает годный с правкой")
    check8 = not any(str(e["chunk_id"]) == write_only["chunk_id"] for e in measure(
        [write_only], "strata", Stub)[3])
    print(("OK  " if check8 else "FAIL")
          + " канарейка 8: запись байт (Write) считается правкой и не попадает в класс B")
    print("САМОПРОВЕРКА: " + ("OK" if ok and gate and gate7 and check8 else "ПРОВАЛЕНА"))
    return 0 if (ok and gate and gate7 and check8) else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if not argv:
        print("отказ: не указан снимок скана - проверка не состоялась")
        return 2
    carrier_path = argv[argv.index("--carrier") + 1] if "--carrier" in argv else \
        r"C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py"
    carrier = load_carrier(carrier_path)
    with open(argv[0], encoding="utf-8") as handle:
        data = json.load(handle)
    episodes = data.get("episodes") if isinstance(data, dict) else data
    if not episodes:
        print("отказ: в снимке нет эпизодов - проверка не состоялась")
        return 2
    axis = argv[argv.index("--axis") + 1] if "--axis" in argv else None
    pool, fit, thin, nochange = measure(episodes, axis, carrier)
    if not fit:
        print("отказ: ни одного годного эпизода по порогу носителя - проверка не состоялась")
        return 2
    share = 100.0 * len(thin) / len(fit)
    share_b = 100.0 * len(nochange) / len(fit)
    print("носитель: %s" % carrier_path)
    print("ось: %s | эпизодов %d | годных по носителю %d" % (axis or "все", len(pool), len(fit)))
    print("класс A, без числа события: %d (%.1f %%)" % (len(thin), share))
    print("класс B, без правки в код: %d (%.1f %%)" % (len(nochange), share_b))
    for ep in thin:
        print("  A " + str(ep.get("chunk_id")) + " | циклы %d | ошибок %d (зондов %d) | знаков итога %d"
              % (int(ep.get("cycles") or 0), int(ep.get("is_error") or 0),
                 int(ep.get("probe_error") or 0), int(ep.get("final_text_chars") or 0)))
    if "--blist" in argv:
        hist = {}
        for ep in nochange:
            key = "/".join(event_numbers(ep, carrier.EXIT_FAILURES)) or "нет числа события"
            hist[key] = hist.get(key, 0) + 1
        print("класс B по имеющемуся числу события:",
              " | ".join("%s: %d" % (k, v) for k, v in sorted(hist.items(), key=lambda x: -x[1])))
        for ep in nochange:
            print("  B " + str(ep.get("chunk_id"))
                  + " | отказов %d | циклов %d | %s"
                  % (int(ep.get("rejected") or 0), int(ep.get("cycles") or 0),
                     "/".join(event_numbers(ep, carrier.EXIT_FAILURES)) or "нет числа события"))
    if "--json" in argv:
        out = argv[argv.index("--json") + 1]
        with open(out, "w", encoding="utf-8") as handle:
            json.dump({"carrier": carrier_path, "axis": axis, "pool": len(pool),
                       "qualified": len(fit), "thin": len(thin), "share": round(share, 1),
                       "no_landed_change": len(nochange),
                       "share_no_landed_change": round(share_b, 1),
                       "chunk_ids": [str(e.get("chunk_id")) for e in thin],
                       "nochange_ids": [str(e.get("chunk_id")) for e in nochange]},
                      handle, ensure_ascii=False, indent=1)
        print("снимок: " + out)
    print("ВЕРДИКТ: " + ("ПЛОЩАДЬ ДОЧИТЫВАНИЯ ЕСТЬ" if thin else "ДОЧИТЫВАТЬ НЕЧЕГО"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
