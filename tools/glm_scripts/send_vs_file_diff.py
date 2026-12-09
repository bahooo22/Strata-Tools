"""Где именно отправленный prompt расходится с файлом-источником (посимвольный diff).

Переиспользуемая мерка: `n_sends_audit.py --compare-file` даёт только вердикт DIFFERENT,
а здесь печатается позиция и ASCII-экранированные куски, чтобы видеть класс правки
(гомоглиф, лишняя буква, снятый финальный LF). Живых иероглифов в выводе нет.

Вызов: python -X utf8 send_vs_file_diff.py ФАЙЛ --needle ПОДСТРОКА_ЗАГОЛОВКА [--session ID]
"""

import argparse
import difflib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = pathlib.Path("C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
LF = bytes([10])


def records(raw: bytes) -> list:
    out, pos = [], 0
    while pos < len(raw):
        nxt = raw.find(LF, pos)
        if nxt == -1:
            nxt = len(raw)
        if raw[pos:nxt].strip():
            out.append(raw[pos:nxt])
        pos = nxt + 1
    return out


def prompts(node, acc):
    if isinstance(node, dict):
        for key, val in node.items():
            if key == "prompt" and isinstance(val, str) and val.strip():
                acc.append(val)
            else:
                prompts(val, acc)
    elif isinstance(node, list):
        for val in node:
            prompts(val, acc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("note_file")
    ap.add_argument("--needle", required=True)
    ap.add_argument("--session", default="443fddf1-c6a1-4de1-a762-0b61e5ca941c")
    args = ap.parse_args()

    src = pathlib.Path(args.note_file)
    if not src.exists():
        print("ОШИБКА: файл не найден:", src)
        return 3
    text = src.read_text(encoding="utf-8")
    jsonl = BASE / (args.session + ".jsonl")
    if not jsonl.exists():
        print("ОШИБКА: JSONL сеанса не найден:", jsonl)
        return 3

    hits = []
    for i, chunk in enumerate(records(jsonl.read_bytes()), 1):
        if b"send_message_to_chat_session" not in chunk:
            continue
        acc = []
        try:
            prompts(json.loads(chunk), acc)
        except json.JSONDecodeError:
            continue
        for p in acc:
            if args.needle in p:
                hits.append((i, p))
    print("отправок с якорем %r: %d" % (args.needle[:24], len(hits)))
    if not hits:
        return 0
    for i, p in hits:
        pb, fb = p.encode("utf-8"), text.encode("utf-8")
        print("  запись %d: prompt %d знаков / %d Б | файл %d Б | побайтово: %s"
              % (i, len(p), len(pb), len(fb), pb == fb))
    i, p = hits[-1]
    sm = difflib.SequenceMatcher(None, text, p, autojunk=False)
    ops = [t for t in sm.get_opcodes() if t[0] != "equal"]
    print("расхождений последней отправки с файлом: %d" % len(ops))
    for tag, a1, a2, b1, b2 in ops:
        print("  %s | знаки файла %d-%d / отправки %d-%d" % (tag, a1, a2, b1, b2))
        print("    ФАЙЛ: %r" % text[a1:a2].encode("unicode_escape").decode("ascii"))
        print("    ОТПР: %r" % p[b1:b2].encode("unicode_escape").decode("ascii"))
    tail = "равен без финального LF" if p.encode("utf-8") == text.rstrip("\n").encode("utf-8") else "есть иные правки"
    print("итог: %s" % tail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
