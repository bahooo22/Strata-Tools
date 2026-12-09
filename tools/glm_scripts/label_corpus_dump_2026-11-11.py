#!/usr/bin/env python3
"""Дамп сегментов для ручной разметки эталонного корпуса (план §2.5, шаг d).

    python -X utf8 glm/scripts/label_corpus_dump_2026-11-11.py [на_секцию]

Классификация берётся тем же кодом, что и у `--plan`/`--labelcheck` (импорт из inbox_autopilot),
иначе страты расходились бы с тем, что реально меряется. JSON-выгрузка parse_inbox --json
разделов не содержит — по ней стратификация невозможна.

Выбор стратифицированный, а не «первые 40»: по N записей из каждого раздела, куда разложил
классификатор, плюс самые сомнительные. Разметку по этому дампу ставит человек — если бы метки
снимались с вывода классификатора, мера `--labelcheck` была бы подгонкой, а не проверкой.
"""
import sys

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
import inbox_autopilot as ap  # noqa: E402


def main(argv):
    per = int(argv[1]) if len(argv) > 1 else 4
    root = ap.Root()
    entries = list(ap.iter_inbox(root))
    rules = ap.load_rules(root)
    allowed = ap.allowed_sections(root)
    topics = ap.topics_of()
    for e in entries:
        ap.classify(e, rules, allowed, topics, ap.MIN_CONFIDENCE)
    by_sec = {}
    for e in entries:
        by_sec.setdefault(e.get("section") or "?", []).append(e)
    # Внутри раздела берём самые содержательные, а не первые: однострочная реплика без ответа
    # не документируема, и корпус из таких мерил бы только правило «фрагмент -> imported».
    for v in by_sec.values():
        v.sort(key=lambda e: (-int(e.get("bytes") or 0), e["id"]))
    picked, seen = [], set()
    for sec in sorted(by_sec):
        for e in by_sec[sec][:per]:
            picked.append(e)
            seen.add(e["id"])
    # Десятка fragments намеренно: разметка «это не документ» тоже должна быть в мере.
    thin = [e for e in entries if e["id"] not in seen]
    thin.sort(key=lambda e: (int(e.get("bytes") or 0), e["id"]))
    for e in thin:
        if len(picked) >= 40:
            break
        picked.append(e)
    for e in picked:
        seen.add(e["id"])
    print("отобрано %d из %d (стратов: %s)"
          % (len(picked), len(entries), ", ".join(
              "%s %d" % (k, min(len(v), per)) for k, v in sorted(by_sec.items()))))
    print("")
    for e in picked:
        print("id %s | %s | %s | conf %s | секция %s | %s Б, блоков %s, thinking %s, tools %s" %
              (e["id"][:6], e.get("date", ""), e.get("lang", "?"),
               e.get("confidence"), e.get("section"), e.get("bytes"),
               e.get("turns"), e.get("thinking"), e.get("tools")))
        print("   теги: %s" % ",".join(e.get("tags") or []))
        print("   тема: %s" % (e.get("topic", "")[:110] or "-"))
        print("   head: %s" % (e.get("head", "")[:300] or "-"))
        print("   итог: %s" % (e.get("outcome", "")[:220] or "-"))
        print("   tail: %s" % (e.get("tail", "")[:140] or "-"))
        print("   trace: %s" % " ;; ".join((e.get("trace") or [])[:3])[:200])
        print("")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
