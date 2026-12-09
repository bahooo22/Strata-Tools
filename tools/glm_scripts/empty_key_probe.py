#!/usr/bin/env python3
"""Зонд: почему мера A даёт 101 привязанных статей, а `distill_jsonl --scan` - 100.

Гипотеза: в сайдекаре одна запись имеет ключ `topic` с пустым значением, поэтому её отпечаток
равен `sha256(b"")[:16]`. Он совпадает с границей корпуса, у которой `human_text` непуст,
а ПЕРВАЯ строка пуста (текст начинается с перевода строки). such key = ложная привязка.

Печатает только длины и идентификаторы; тела сообщений не выводятся.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(r"C:/Projects/Strata-3060Ti/tmp/distill94-wt")))
import parse_inbox as pi                   # noqa: E402  канон предиката
import split_chat_export as sce  # noqa: E402

CORPUS = Path(r"C:/Users/eXample/.qoder/projects")
EMPTY_KEY = hashlib.sha256(b"").hexdigest()[:16]


def first_line_key(rec):
    txt = pi.human_text(rec)
    if not txt:
        return None, 0, 0
    head = txt.split("\n")[0].strip()
    return hashlib.sha256(sce.public_text(head)[:200].encode("utf-8")).hexdigest()[:16], \
        len(txt), len(head)


def main():
    files = sorted(CORPUS.rglob("*.jsonl"))
    print("файлов .jsonl %d" % len(files))
    hits = []
    human = 0
    empty_head = 0
    for fp in files:
        try:
            raw = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in raw.split("\n"):
            if '"humanInput"' not in line:
                continue
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            k, n, h = first_line_key(rec)
            if k is None:
                continue
            human += 1
            if h == 0:
                empty_head += 1
                if len(hits) < 5:
                    hits.append((fp.name, str(rec.get("sessionId", ""))[:8],
                                 str(rec.get("uuid", ""))[:8], str(rec.get("timestamp", "")), n))
            if k == EMPTY_KEY:
                print("ПУСТОЙ КЛЮЧ | файл %s | сессия %s | uuid %s | ts %s | знаков %d"
                      % (fp.name, str(rec.get("sessionId", ""))[:8], str(rec.get("uuid", ""))[:8],
                         str(rec.get("timestamp", "")), n))
    print("границ human_text %d | с пустой первой строкой %d" % (human, empty_head))
    print("примеры пустой первой строки: %s" % json.dumps(hits, ensure_ascii=False))


if __name__ == "__main__":
    main()
