#!/usr/bin/env python3
"""Разбор расхождения 101 (мера A) против 100 (`distill_jsonl --scan`): какой ключ выпадает.

Множество ключей корпуса считается один раз и сохраняется. Дальше сравниваются две формы
построения ключа СТАТЬИ: у A - `sha256(public_text(topic)[:200])`, у меня - та же функция,
но пропущенная через обрезку по первой строке (`topic_fingerprint`). Печатаются только ключи,
длины и идентификаторы; тела сообщений не выводятся.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/tmp/distill94-wt")
import parse_inbox as pi                   # noqa: E402
import split_chat_export as sce            # noqa: E402
import distill_jsonl as dj                 # noqa: E402

CORPUS = Path(r"C:/Users/eXample/.qoder/projects")
CACHE = Path(r"C:/Projects/Strata-3060Ti/tmp/distill94-out/corpus-boundary-keys.json")
MARK = b'"humanInput"'


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def key_a(topic):
    return sha16(sce.public_text(topic)[:200])


def sidecar_rows():
    raw = open(r"C:/Projects/Strata-3060Ti/docs/inbox-index.js", encoding="utf-8").read()
    m = re_search(raw)
    return [e for e in m if isinstance(e, dict) and "topic" in e]


def re_search(raw):
    import re
    mm = re.search(r"window\.STRATA_INBOX\s*=\s*(\[.*\])\s*;?\s*$", raw, re.S) or \
         re.search(r"=\s*(\[.*\])\s*;?\s*$", raw, re.S)
    return json.loads(mm.group(1))


def corpus_keys():
    if CACHE.exists():
        return set(json.loads(CACHE.read_text(encoding="utf-8")))
    keys = set()
    n = 0
    for fp in sorted(CORPUS.rglob("*.jsonl")):
        with open(fp, "rb") as fh:
            for line in fh:
                if MARK not in line:
                    continue
                try:
                    rec = json.loads(line.decode("utf-8", "replace"))
                except json.JSONDecodeError:
                    continue
                if not isinstance(rec, dict):
                    continue
                ht = pi.human_text(rec)
                if not ht:
                    continue
                n += 1
                keys.add(dj.topic_fingerprint(ht))
    CACHE.write_text(json.dumps(sorted(keys)), encoding="utf-8")
    print("корпус: границ %d | уникальных ключей %d" % (n, len(keys)))
    return keys


def main():
    ck = corpus_keys()
    rows = sidecar_rows()
    a_keys, my_keys, multi = set(), set(), 0
    for e in rows:
        t = e["topic"]
        if t is None:
            continue
        a_keys.add(key_a(t))
        my_keys.add(dj.topic_fingerprint(t))
        if "\n" in t:
            multi += 1
    print("статей с topic %d | тем с переводом строки %d | ключей A %d | моих ключей %d"
          % (len(rows), multi, len(a_keys), len(my_keys)))
    hits_a = a_keys & ck
    hits_my = my_keys & ck
    print("попаданий A %d | моих %d" % (len(hits_a), len(hits_my)))
    extra = hits_a - hits_my
    print("ключей только у A: %d" % len(extra))
    for k in sorted(extra):
        for e in rows:
            if e.get("topic") is not None and key_a(e["topic"]) == k:
                print("  id %s | длина темы %d | есть \\n %s | мой ключ %s"
                      % (e.get("id", ""), len(e["topic"]), chr(10) in e["topic"],
                         dj.topic_fingerprint(e["topic"])))
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
