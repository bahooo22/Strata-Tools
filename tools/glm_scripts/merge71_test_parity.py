# -*- coding: utf-8 -*-
# Паритет падений pytest между деревом кандидата и его родителями (ours, upstream).
# Собирает два носителя: пофайловую сводку с сырыми строками FAILED и разбор паритета.
# Использование:
#   python merge71_test_parity.py --tree НАЗВАНИЕ=ПУТЬ_ЛОГА=АРГВ [ещё ...] --out НОВАЯ_ПАПКА [--sha ПУТЬ]
# where НАЗВАНИЕ is printed verbatim, ПУТЬ_ЛОГА is the raw pytest output, АРГВ is the command line
# that produced it (printed in the carrier so the shot is reproducible).
# Выход: пересечение/разность множеств id тестов, число падений уникальных для последней trees,
# и файлы pytest-failures-by-tree.txt, pytest-parity.txt в --out.

import argparse
import hashlib
import pathlib
import re

FAILED = re.compile(r"^FAILED (\S+?)::(.+)$")
SUMMARY = re.compile(r"^\s*\d+ failed.*in [\d.,]+s")


def parse(path):
    text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    ids, summary, lines = [], "", []
    for raw in text.splitlines():
        m = FAILED.match(raw)
        if m:
            ids.append(m.group(1) + "::" + m.group(2))
            lines.append(raw)
        elif SUMMARY.match(raw):
            summary = raw.strip()
    return ids, summary, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", action="append", default=[], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pin", default="")
    ap.add_argument("--note", action="append", default=[])
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    trees, argvs = [], {}
    for item in a.tree:
        head, rest = item.split("=", 1)
        head = head.strip()
        # rest = ПУТЬ=АРГВ: путь заканчивается на .out, всё после него считаем argv
        path, _, cmd = rest.strip().rpartition(".out")
        path = (path.strip() + ".out") if path.strip() else rest.strip()
        argvs[head] = (cmd or "").lstrip("= ").strip()
        trees.append((head, path))

    blocks, sets = [], {}
    for name, path in trees:
        ids, summary, lines = parse(path)
        sets[name] = set(ids)
        blocks.append("### %s\nфайл: %s\nargv: %s\nитог: %s\nпадений: %d\n\n%s" % (
            name, path, argvs[name] or "(не записан)", summary or "(строка итога не найдена)",
            len(ids), "\n".join(lines)))
        print("%-34s падений %3d | %s" % (name, len(ids), summary))

    last = trees[-1][0]
    others = set().union(*[sets[n] for n, _ in trees[:-1]]) if len(trees) > 1 else set()
    unique = sorted(sets[last] - others)
    print("уникальных для «%s»: %d" % (last, len(unique)))
    for u in unique:
        print("   ", u)

    parity = ["Паритет падений pytest между деревьями (наш разбор, не вывод инструмента).", ""]
    if a.pin:
        parity.append("Пин кандидата: %s" % a.pin)
    parity.append("")
    for name, path in trees:
        parity.append("- %s: %d падений, argv: %s" % (name, len(sets[name]), argvs[name] or "(не записан)"))
    parity += ["", "Множества:", "  пересечение всех деревьев: %d id" % len(set.intersection(*sets.values()) if len(sets) > 1 else (list(sets.values())[0] if sets else set()))]
    for name, _ in trees[:-1]:
        parity.append("  %s ∩ %s: %d id" % (name, last, len(sets[name] & sets[last])))
        only = sorted(sets[name] - sets[last])
        parity.append("  только в %s (нет в %s): %d id%s" % (name, last, len(only),
                        (" -> " + ", ".join(only[:6])) if only else ""))
    parity.append("  в %s, которых нет ни в одном родителе: %d id" % (last, len(unique)))
    parity.append("")
    parity.append("Правило вывода: падение считается внесённым мержем, только если оно есть в %s"
                  " и отсутствует и в ours, и в upstream." % last)
    if a.note:
        parity.append("")
        parity.append("Границы и оговорки:")
        parity.extend("- %s" % n for n in a.note)

    (out / "pytest-failures-by-tree.txt").write_text("\n\n".join(blocks) + "\n", encoding="utf-8", newline="\n")
    (out / "pytest-parity.txt").write_text("\n".join(parity) + "\n", encoding="utf-8", newline="\n")
    for f in sorted(out.glob("pytest-*.txt")):
        b = f.read_bytes()
        print("носитель: %s | %d Б | sha256 %s | CR %d" % (f, len(b), hashlib.sha256(b).hexdigest()[:12], b.count(b"\r")))
    return 1 if unique else 0


if __name__ == "__main__":
    raise SystemExit(main())
