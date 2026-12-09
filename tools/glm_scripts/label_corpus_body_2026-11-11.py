#!/usr/bin/env python3
"""Карта тела сегмента по его id: чем именно заполнены байты, если «блоков ответа 0».

    python -X utf8 glm/scripts/label_corpus_body_2026-11-11.py <префикс id> [<префикс> ...]

Метка корпуса обязана ставиться по содержанию, а не по догадке: без этой карты сегменты в
290–605 КБ с нулём блоков разбирались бы вслепую, и `--labelcheck` мерил бы мою фантазию.
Печатает счётчики типов строк и равномерно выбранную нарезку заголовков с телом.
"""
import re
import sys

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
import inbox_autopilot as ap  # noqa: E402
import split_chat_export as sce  # noqa: E402

MAX_LINES = 90


def kind(line):
    if sce.RE_YOU.match(line):
        return "YOU"
    if sce.RE_ASSISTANT.match(line):
        return "ASST"
    if sce.RE_THINKING.match(line):
        return "THINK"
    if sce.RE_TOOL.match(line):
        return "TOOL"
    if line.startswith("####"):
        return "h4"
    if line.startswith("###"):
        return "h3"
    return ""


def main(argv):
    prefixes = argv[1:]
    if not prefixes:
        print("нет ни одного id на входе: проверка не состоялась")
        return 2
    root = ap.Root()
    entries = {e["id"]: e for e in ap.iter_inbox(root)}
    hits = [i for i in entries if any(i.startswith(p) for p in prefixes)]
    for p in prefixes:
        if not any(i.startswith(p) for i in entries):
            print("id %s не найден в inbox" % p)
    for sid in hits:
        e = entries[sid]
        # `src` — имя файла для показателя мусорных имён, `_file` — абсолютный путь, годный для open.
        raw = open(e["_file"], "rb").read()[e["start"]:e["end"]]
        lines = raw.decode("utf-8", "replace").splitlines()
        tally = {}
        for l in lines:
            k = kind(l)
            if k:
                tally[k] = tally.get(k, 0) + 1
        print("=== id %s | %s | %d..%d = %d Б | строк %d" %
              (sid[:6], e["src"].name if hasattr(e["src"], "name") else e["src"],
               e["start"], e["end"], len(raw), len(lines)))
        print("    типы строк: %s" % ", ".join("%s %d" % kv for kv in sorted(tally.items())))
        marked = [(i, l, kind(l)) for i, l in enumerate(lines)]
        heads = [t for t in marked if t[2] in ("YOU", "ASST", "h3", "h4")]
        body = [t for t in marked if not t[2] and t[1].strip()]
        print("    заголовков %d, телесных строк %d" % (len(heads), len(body)))
        step_h = max(1, len(heads) // (MAX_LINES // 2)) if heads else 1
        for _, l, k in heads[::step_h][:MAX_LINES // 2]:
            print("    %-5s| %s" % (k, l[:120]))
        step_b = max(1, len(body) // (MAX_LINES // 2)) if body else 1
        for _, l, _k in body[::step_b][:MAX_LINES // 2]:
            print("    text  | %s" % l[:120])
        print("")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
