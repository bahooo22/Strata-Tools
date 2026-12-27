# -*- coding: utf-8 -*-
"""Сверка класса «имя = первая реплика» с осью hex-хвоста (раунд r51).

Зачем: в теле 0a1bbcb класс по снимку (236) и число hex-хвостов (302) выглядели расхождением, а
предыдущая съёмка была снята одноразовым вызовом и не воспроизводилась. Мера перенесена в файл,
чтобы остаток класса после каждого транша снимался одной и той же меркой по двум состояниям дерева.

Признаки (оба читаются из самой карточки, не из `data.js`: там `title` уже нормализован):

* `A` - класс: нормализованный H1 и первая непустая строка после `### **You**` совпадают как
  префиксы, H1 не короче 12 знаков (правило то же, что в `select_tranche_r51.py`);
* `H6` - имя оканчивается на токен из одних лишь шестнадцатеричных знаков длиной 3..8 после дефиса,
  то есть в имени живёт хвост-идентификатор вместо названия. нижняя граница 3, а не 6, потому что
  имена срезаются по `TITLE_MAX` и хвост приходит усечённым (`…-скрина-7b2`), иначе ось недомеряется.

Разложение `H6 без A` по причине даёт список карточек, которые траншами имён не отмываются: у них
нет человеческой реплики либо имя уже контекстное и лишь случайно оканчивается на hex-подобный токен.

Вызов: python -X utf8 class_vs_hex_r51.py КОРЕНЬ_DOCS [--show]
`--show` печатает список `H6 без A` с найденным хвостом. Координаты снимаются по указанному корню -
для сравнения состояний распакуйте нужный коммит (`git archive КОММИТ | tar -x -C /путь`) и вызовите
меру на распакованном дереве.
"""
import json
import os
import re
import sys
from collections import Counter

PUNCT = " \t.,;:!?«»\"'()[]{}–—-*`"
RE_HEX_TAIL = re.compile(r'-([0-9a-f]{3,8})$')


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower()).strip(PUNCT)


def rows(root):
    raw = open(os.path.join(root, "data.js"), encoding="utf-8").read()
    docs, _ = json.JSONDecoder().raw_decode(raw[raw.index("[", raw.index("STRATA_DOCS")):])
    return docs


def head_replica(root, path):
    try:
        text = open(os.path.join(root, path.replace("/", os.sep)), encoding="utf-8").read()
    except OSError:
        return None, None
    lines = [l.rstrip("\r") for l in text.split("\n")]
    head = next((l[2:].strip() for l in lines if l.startswith("# ")), "")
    rep = ""
    for n, l in enumerate(lines):
        if l.strip() == "### **You**":
            for m in range(n + 1, len(lines)):
                if lines[m].strip():
                    rep = lines[m].strip()
                    break
            break
    return head, rep


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "C:/Projects/Strata-3060Ti/docs"
    all_md, A, H6 = [], [], []
    for d in rows(root):
        path = d.get("path") or ""
        if not path.endswith(".md"):
            continue
        all_md.append(path)
        stem = path.rsplit("/", 1)[-1][:-3]
        head, rep = head_replica(root, path)
        h, r = norm(head), norm(rep or "")
        in_class = bool(r) and len(h) >= 12 and (r.startswith(h) or h.startswith(r))
        hex_tail = RE_HEX_TAIL.search(stem)
        if in_class:
            A.append(path)
        if hex_tail:
            H6.append((path, hex_tail.group(1), bool(r)))
    set_a, set_h6 = set(A), {p for p, _t, _r in H6}
    # Узкая ось - ровно шесть знаков хвоста и только разделы витрины (без archive и issues): этим
    # срезом была снята прежняя пара 302/66, её надо воспроизводить, а не подменять широкой меркой,
    # где числом вроде `1003` или словом `face` хвост выглядит hex-подобным.
    showcase = ("imported", "measurements", "scripts", "research", "upstream")
    narrow = [p for p, t, _r in H6 if len(t) == 6 and p.split("/")[0] in showcase]
    set_narrow = set(narrow)
    reasons_narrow = Counter()
    for path in narrow:
        if path in set_a:
            continue
        head, rep = head_replica(root, path)
        if not (rep or "").strip():
            reasons_narrow["нет реплики человека"] += 1
        else:
            reasons_narrow["имя короче 12 знаков" if len(norm(head)) < 12
                          else "имя не является началом реплики"] += 1
    reasons = Counter()
    sections = Counter()
    for path, _tail, has_replica in H6:
        if path in set_a:
            continue
        if not has_replica:
            reasons["нет реплики человека"] += 1
        else:
            head, rep = head_replica(root, path)
            reasons["имя короче 12 знаков" if len(norm(head)) < 12
                    else "имя не является началом реплики"] += 1
        sections[path.split("/")[0]] += 1
    print("корень: %s" % root)
    print("md-записей %d | класс A %d | хвост hex H6 %d | A без H6 %d | H6 без A %d"
          % (len(all_md), len(A), len(H6), len(set_a - set_h6), len(set_h6 - set_a)))
    print("H6 без A по причине: %s" % sorted(reasons.items(), key=lambda x: -x[1]))
    print("H6 без A по разделам: %s" % sorted(sections.items(), key=lambda x: -x[1]))
    sec_a = Counter(p.split("/")[0] for p in A)
    print("класс A по разделам: %s" % sorted(sec_a.items(), key=lambda x: -x[1]))
    print("узка (ровно 6 знаков, разделы витрины): H6 %d | H6 без A %d | по причине %s"
          % (len(narrow), len(set_narrow - set_a),
             sorted(reasons_narrow.items(), key=lambda x: -x[1])))
    if set_a - set_h6:
        print("ПРИМЕРЫ A вне оси hex: %s" % sorted(set_a - set_h6)[:5])
    if "--show" in sys.argv[2:]:
        for path, tail, _r in sorted(H6):
            if path not in set_a:
                print("H6 без A: %s#%s" % (path, tail))


if __name__ == "__main__":
    main()
