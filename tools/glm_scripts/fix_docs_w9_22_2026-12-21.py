#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правки документов 2026-12-21: находка W9-22 (кодировка ini зависит от оболочки),
пересчёт реестра на 145, решение хозяина про G:/tmp/physx вместо SSD.
Каждая замена обязательна ровно один раз; иначе скрипт падает и ничего не пишет."""
import io
import os
import sys

ROOT = r'E:\eXample\Documents\Source\Github\Fork\PhysX\UnhobbleX'
DOC = os.path.join(ROOT, 'docs', 'ru')

W9_22_ROW = ('| W9-22 | Хелпер правки ini берёт кодировку из `[Text.Encoding]::Default`: в PowerShell 5.1 это '
             'системная страница windows-1251, в pwsh 7 — utf-8, поэтому под pwsh 7 не-ASCII байты в ini игры '
             'заменяются на replacement-символы | `tools/SceneDisplay.ps1:89`, `scripts/ArkhamCity_Benchmark.ps1:253` '
             '| высокая | замером оболочек |')

FIND_ROW = ('| Ini игры правится в кодировке, которая зависит от оболочки: под pwsh 7 не-ASCII байты становятся '
            'replacement-символами | W9-22 | `tools/SceneDisplay.ps1:89` | высокая | замером оболочек |')

MATRIX_ROW = ('| W9-22 | явная кодировка вместо `[Text.Encoding]::Default` в хелпере ini и в правке `BmEngine.ini` '
              '| запуск сценария под pwsh 7 на ini с не-ASCII байтами | сравнение байтов файла до и после правки |')

TABLE_ROW = ('| `docs/ru/12-hardware-4790k.md` | добавлен замер `Encoding.Default` в двух оболочках, исправлен совет '
             'складывать артефакты на SSD, исправлена опечатка `-DUUX_NATIVE` | замер подтвердил находку W9-22, '
             'а совет противоречил решению хозяина о `G:/tmp/physx` |')


def read(path):
    with io.open(path, 'r', encoding='utf-8') as f:
        return f.read()


def write(path, text):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def rep(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit('ОШИБКА %s: найдено вхождений %d, ожидалось 1' % (tag, n))
    return text.replace(old, new)


def insert_after(lines, prefix, new_line, tag):
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    if len(idx) != 1:
        raise SystemExit('ОШИБКА %s: строк с префиксом %r найдено %d' % (tag, prefix, len(idx)))
    lines.insert(idx[0] + 1, new_line)
    return lines


def main():
    report = []

    # --- 09-scripts-and-scenes.md
    p = os.path.join(DOC, '09-scripts-and-scenes.md')
    text = read(p)
    lines = insert_after(text.split('\n'), '| W9-21 |', W9_22_ROW, '09/W9-22')
    text = '\n'.join(lines)
    text = rep(text, 'Пункт D2 получает два факта:', 'Пункт D2 получает три факта:', '09/три факта')
    text = rep(text, 'требует явного пути. Пункт D5 получает',
               'требует явного пути; и замер двух оболочек стенда показал, что `[Text.Encoding]::Default` в\n'
               'PowerShell 5.1 — `windows-1251`, а в pwsh 7 — `utf-8`, поэтому запуск сценариев под pwsh 7 меняет\n'
               'байты ini игры (находка W9-22). Пункт D5 получает', '09/третий факт')
    text = rep(text, 'требует `FFMPEG`, его нет, и единственный работающий способ',
               'требует `FFMPEG`, в PATH его нет, и единственный работающий способ', '09/ffmpeg в PATH')
    text = rep(text, 'находки W9-01…W9-21', 'находки W9-01…W9-22', '09/диапазон')
    write(p, text)
    report.append('09-scripts-and-scenes.md: строка W9-22, три факта для D2, «в PATH его нет», диапазон W9-01…W9-22')

    # --- 11-findings.md
    p = os.path.join(DOC, '11-findings.md')
    text = read(p)
    text = rep(text, '| W9 | `09-scripts-and-scenes.md` | 21 | 6 |',
               '| W9 | `09-scripts-and-scenes.md` | 22 | 6 |', '11/W9 22')
    text = rep(text, 'Итого **144 находки**', 'Итого **145 находок**', '11/итого')
    text = rep(text, 'ALL["144 находки десяти волн"]', 'ALL["145 находок десяти волн"]', '11/узел ALL')
    text = rep(text, 'ALL --> G3["файлы игр - 9"]', 'ALL --> G3["файлы игр - 10"]', '11/группа G3')
    lines = insert_after(text.split('\n'), '| Конфиг оверлея читается как низшие байты UTF-16', FIND_ROW, '11/строка раздела 6')
    text = '\n'.join(lines)
    lines = insert_after(text.split('\n'), '| W9-21 | общий поиск', MATRIX_ROW, '11/строка матрицы')
    text = '\n'.join(lines)
    write(p, text)
    report.append('11-findings.md: W9 — 22, итого 145, группа «файлы игр» — 10, строки в разделе 6 и в матрице')

    # --- 12-hardware-4790k.md
    p = os.path.join(DOC, '12-hardware-4790k.md')
    text = read(p)
    text = rep(text, '- D2 — сборка и запуск на стенде: подтверждение, что панель резолвит `powershell.exe` полным путём, и что pwsh 7 не\n'
                     '  ломает сценарии, рассчитанные на 5.1.',
               '- D2 — сборка и запуск на стенде: закрыто чтением и замером, отложена правка хелпера. Панель зовёт\n'
               '  `powershell.exe` полным путём (`tools/UnhobbleX/Scenes.cs:181`), ни один сценарий не проверяет версию\n'
               '  оболочки и не зовёт pwsh, а замер двух оболочек показал `windows-1251` против `utf-8` у\n'
               '  `[Text.Encoding]::Default` — то есть под pwsh 7 ломается кодировка ini игры (находка W9-22).\n'
               '  Правка — явная кодировка в `tools/SceneDisplay.ps1:89` и в `scripts/ArkhamCity_Benchmark.ps1:253`.',
               '12/D2')
    text = rep(text, '`-DUUX_NATIVE=ON`', '`-DUX_NATIVE=ON`', '12/опечатка пресета')
    text = rep(text, '  артефакты стоит складывать на SSD-диск.',
               '  По решению хозяина 2026-12-21 сборки, журналы и черновые файлы складываются в `G:/tmp/physx/`\n'
               '  (HDD, свободно 97 ГиБ), SSD-диски C: и D: для вывода проекта не используются; рабочий журнал\n'
               '  замера кодировок лежит там же (`enc_probe_out.txt`).', '12/место артефактов')
    lines = insert_after(text.split('\n'), '| `docs/ru/README.md` |', TABLE_ROW, '12/строка таблицы')
    text = '\n'.join(lines)
    write(p, text)
    report.append('12-hardware-4790k.md: пункт D2, опечатка `-DUX_NATIVE`, место артефактов `G:/tmp/physx`, строка таблицы')

    # --- 00-build-on-4790k.md
    p = os.path.join(DOC, '00-build-on-4790k.md')
    text = read(p)
    text = rep(text, 'журнал `build-loader.log` насчитал',
               'журнал `build-loader.log` (с 2026-12-21 в `G:/tmp/physx/`) насчитал', '00/место журнала')
    text = rep(text, '  они нечитаемы. Цифры в этом документе взяты из кодов предупреждений и путей, которые не зависят от кодировки.',
               '  они нечитаемы. Цифры в этом документе взяты из кодов предупреждений и путей, которые не зависят от\n'
               '  кодировки. По решению хозяина 2026-12-21 журналы сборок и любые черновые файлы держатся в\n'
               '  `G:/tmp/physx/`, SSD-диски для вывода проекта не используются.', '00/место журналов')
    write(p, text)
    report.append('00-build-on-4790k.md: место журналов `G:/tmp/physx` в двух местах')

    for r in report:
        print('OK', r)
    return 0


if __name__ == '__main__':
    sys.exit(main())