#!/usr/bin/env python3
"""Быстрая сверка: 100 (мой `--scan` по карточкам) против 101 (мера A по всем границам).

Ключ считается той же формой носителя, что и в `distill_jsonl.topic_fingerprint`; предикат
`human_text` и загрузчик сайдекара переиспользуются, копия функции не заводится. Печатает
только числа, идентификаторы и длины - тела сообщений не выводятся.
"""

import json
import sys
from pathlib import Path

WT = Path(r"C:/Projects/Strata-3060Ti/tmp/distill94-wt")
sys.path.insert(0, str(WT))
import parse_inbox as pi                   # noqa: E402
import distill_jsonl as dj                 # noqa: E402

MARK = b'"humanInput"'
CORPUS = Path(r"C:/Users/eXample/.qoder/projects")


def main():
    idx, articles = dj.r0_index()
    print("сайдеккар: ключей %d | статей с непустой темой %d" % (len(idx), articles))
    hits = {}
    boundaries = 0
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
                boundaries += 1
                k = dj.topic_fingerprint(ht)
                if k in idx:
                    hits.setdefault(k, []).append((fp.name, str(rec.get("uuid", ""))[:8]))
    print("границ human_text %d | уникальных привязанных ключей %d" % (boundaries, len(hits)))
    extra = [k for k in hits if len(hits[k]) > 1]
    print("ключей с несколькими границами %d | пример %s" % (len(extra), json.dumps(hits[extra[0]] if extra else [], ensure_ascii=False)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
