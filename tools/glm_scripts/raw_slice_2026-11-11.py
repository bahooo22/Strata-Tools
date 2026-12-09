#!/usr/bin/env python3
"""Дословный срез байтов сегмента: заголовки и текст как они лежат в экспорте.

    python -X utf8 glm/scripts/raw_slice_2026-11-11.py <префикс id> [число строк] [от какой строки]

Границы блоков `#### Thinking` / `#### Tool:` режет не по догадке, а по фактической разметке:
без дословных строк нельзя сказать, где кончается вывод инструмента и начинается проза ответа.
"""
import sys

sys.path.insert(0, r"C:\Projects\Strata-3060Ti\docs")
import inbox_autopilot as ap  # noqa: E402


def main(argv):
    if len(argv) < 2:
        print("нет id на входе: проверка не состоялась")
        return 2
    prefix = argv[1]
    n = 120 if len(argv) < 3 or argv[2] == "--find" else int(argv[2])
    root = ap.Root()
    hits = [e for e in ap.iter_inbox(root) if e["id"].startswith(prefix)]
    if not hits:
        print("id %s не найден" % prefix)
        return 1
    if len(hits) > 1:
        print("префикс %s неоднозначен: %d совпадения" % (prefix, len(hits)))
        return 1
    e = hits[0]
    raw = open(e["_file"], "rb").read()[e["start"]:e["end"]]
    lines = raw.decode("utf-8", "replace").splitlines()
    # Поиск по подстроке: карта тела даёт номер строки, а глазам нужен контекст вокруг неё,
    # поэтому окно +-25 строк от первого совпадения.
    if len(argv) > 2 and argv[2] == "--find":
        needle = argv[3]
        at = [i for i, l in enumerate(lines) if needle in l]
        if not at:
            print("подстрока %r не найдена в сегменте" % needle)
            return 1
        frm = max(0, at[0] - 25)
        print("=== id %s | %d совпадений, окно вокруг %d" % (e["id"][:6], len(at), at[0]))
    else:
        frm = int(argv[3]) if len(argv) > 3 else 0
        print("=== id %s | %d..%d | строк %d, печатаю [%d:%d]" %
              (e["id"][:6], e["start"], e["end"], len(lines), frm, frm + n))
    for i, l in enumerate(lines[frm:frm + n], start=frm):
        print("%4d|%s" % (i, l[:150]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
