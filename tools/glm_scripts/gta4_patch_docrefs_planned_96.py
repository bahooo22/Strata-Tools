# -*- coding: utf-8 -*-
"""Правка меры ссылок: имя, созданное перенаправлением `>`, - планируемый выход, а не поломка.

Находка 96: RUNBOOK предписывает `python ... > ..\\gta4_imny_todo_after.txt`, и грядущий утренний
 съём читал rc=1 как две сломанные ссылки, хотя файлов не могло быть до работы. Класс границы уже
описан в находке 87 («НЕТ НИГДЕ» для системных dll и фикстур не поломка); здесь носитель тот же -
имя выхода. Исключение печатается, а не прячется.
"""
import os
import sys

BS = chr(92)
TARGET = ("E:" + BS + "eXample" + BS + "Documents" + BS + "Source" + BS + "Github" + BS
          + "_work_with_llm" + BS + "glm" + BS + "scripts" + BS + "gta4_doc_refs.py")
WIDTH = 112

P_RE_OLD = 'CMD = re.compile("([A-Za-z0-9_]+[.]py)((?:[ ]+--[A-Za-z0-9-]+)+)")\n'
P_RE_NEW = (
    'CMD = re.compile("([A-Za-z0-9_]+[.]py)((?:[ ]+--[A-Za-z0-9-]+)+)")\n'
    "# Выход команды по перенаправлению `>`: файл появится после работы, его отсутствие - не\n"
    "# сломанная ссылка (находка 96). Стрелки `->` в тексте исключены отрицательным просмотром.\n"
    'OUT = re.compile(r"(?<![-=])>\\s*([A-Za-z0-9_.-]+[.](?:txt|json|log|csv)(?![A-Za-z0-9]))")\n'
)

P_FUNC_OLD = "def check(text):\n    bad = []\n    for name in sorted(set(NAME.findall(text))):\n        if locate(name) is None:\n"
P_FUNC_NEW = (
    "def planned_outputs(text):\n"
    '    """Имена, которые документ обещает создать перенаправлением `>` (находка 96)."""\n'
    "    return set(m.group(1) for m in OUT.finditer(text))\n"
    "\n"
    "\n"
    "def check(text):\n"
    "    out = planned_outputs(text)\n"
    "    bad = []\n"
    "    for name in sorted(set(NAME.findall(text))):\n"
    "        if locate(name) is None and name not in out:\n"
)

P_LOOP_OLD = '            where = "НЕТ НИГДЕ"\n'
P_LOOP_NEW = ('            where = ("ПЛАНИРУЕМЫЙ ВЫХОД (перенаправление)"\n'
              '                       if name in planned_outputs(text) else "НЕТ НИГДЕ")\n')

P_HEAD_OLD = '    print("файловых имён: %d | сломанных ссылок: %d" % (len(names), len(bad)))\n'
P_HEAD_NEW = (
    '    out = planned_outputs(text)\n'
    '    print("файловых имён: %d | сломанных ссылок: %d | планируемых выходов: %d"\n'
    '          % (len(names), len(bad), len(out)))\n'
)

P_TEST_OLD = (
    '        ("iMMERSE_D3D9_Safe.ini", 0, "носитель на уровне 2: пресет в reshade-shaders"),\n'
    '        ("gta4_such_file_never_written.py", 1, "имени нет нигде"),\n'
)
P_TEST_NEW = (
    '        ("iMMERSE_D3D9_Safe.ini", 0, "носитель на уровне 2: пресет в reshade-shaders"),\n'
    '        ("gta4_such_file_never_written.py", 1, "имени нет нигде"),\n'
    '        ("python gta4_acceptance.py --post > ..\\\\gta4_planned_out.txt", 0,\n'
    '         "выход по перенаправлению ещё не создан - не поломка"),\n'
    '        ("gta4_planned_out.txt", 1, "то же имя без перенаправления остаётся поломкой"),\n'
    '        ("шаг 1 -> шаг 2, файл gta4_planned_out.txt", 1,\n'
    '         "стрелка `->` не считается перенаправлением"),\n'
)

PAIRS = [("OUT + planned_outputs", P_RE_OLD, P_RE_NEW),
         ("check: исключение выходов", P_FUNC_OLD, P_FUNC_NEW),
         ("печать: классификация имени", P_LOOP_OLD, P_LOOP_NEW),
         ("шапка: счётчик выходов", P_HEAD_OLD, P_HEAD_NEW),
         ("самопроверка: 3 новые формы", P_TEST_OLD, P_TEST_NEW)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = open(TARGET, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    out = text
    for name, old, new in PAIRS:
        n = out.count(old)
        if n != 1:
            print("  БЛОК %s: якорей %d, жду 1 - не применено" % (name, n))
            return 1
        out = out.replace(old, new, 1)
    ins = [l for l in out.split("\n") if l not in text.split("\n")]
    wide = [l for l in ins if len(l) > WIDTH]
    for l in wide:
        print("  ШИРИНА %d: %s" % (len(l), l[:70]))
    if wide:
        return 1
    if len(out) <= len(text):
        print("  РОСТ: вывод не вырос - остановка")
        return 1
    data = out.replace("\n", nl) if nl == "\r\n" else out
    payload = data.encode("utf-8")
    with open(TARGET, "wb") as fh:
        fh.write(payload)
    print("  применено пар %d | вставленных строк %d | %d -> %d Б"
          % (len(PAIRS), len(ins), len(text), len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
