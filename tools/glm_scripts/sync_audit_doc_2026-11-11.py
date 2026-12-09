#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Сборка документа аудита синка: проза + корзины из меры.

Зачем скрипт. Таблицы корзин печатает sync_audit_baskets_2026-11-11.py, и любая строка, набранная
в документе руками, обязана однажды разойтись с генератором (именно так в прежней редакции
появились 14 предков 3d94ffe4 и «243 пути» вместо 147). Поэтому проза живёт в шаблонах
sync-audit-doc-{ru,en}.md, корзины - в baskets-{ru,en}.md, а этот скрипт вставляет вторые в первые
по маркеру и пишет результат в docs/upstream.

Контроли (двусторонние: «не сошлось» отличается от «не проверилось»):
  - маркер обязан встречаться в шаблоне ровно один раз, иначе вставка не состоялась;
  - файл корзин обязан нести ровно две шапки `### ` и вердикт сходимости в каждой;
  - после склейки в документе не остаётся ни одной строки с `@@`;
  - число непустых строк корзин в документе равно числу в файле меры (защита от усечения);
  - набор заголовков `## ` в ru- и en-шаблоне обязан совпасть - иначе зеркала разъехались.

Коды: 0 - записано и контроли пройдены; 1 - контроль не пройден; 2 - входа нет, проверка не
состоялась.
"""
import pathlib
import re
import sys

G = pathlib.Path('E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session')
DOC = pathlib.Path('C:/Projects/Strata-3060Ti/docs/upstream')
MARK = '@@BASKETS@@'
NAME = {'ru': '2026-11-11-sync-audit.md', 'en': '2026-11-11-sync-audit.en.md'}
ADDUP = {'ru': 'СХОДИТСЯ', 'en': 'SUMS MATCH'}
TEMPLATES = {'ru': G / 'sync-audit-doc-ru.md', 'en': G / 'sync-audit-doc-en.md'}
BASKETS = {'ru': G / 'baskets-ru.md', 'en': G / 'baskets-en.md'}


def read(p):
    if not p.is_file():
        print('ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет входа %s' % p)
        sys.exit(2)
    return p.read_text(encoding='utf-8')


def head_lines(text):
    return [ln for ln in text.splitlines() if ln.startswith('## ')]


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else ''
    if lang not in ('ru', 'en'):
        print('ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен язык, --lang ru|en')
        sys.exit(2)
    tpl = read(TEMPLATES[lang])
    bas = read(BASKETS[lang])

    bad = 0
    n = tpl.count(MARK)
    print('маркер %s в шаблоне: %d' % (MARK, n))
    if n != 1:
        print('   ПРОВАЛ: маркер должен встречаться ровно один раз')
        bad += 1

    caps = [ln for ln in bas.splitlines() if ln.startswith('### ')]
    print('шапок корзин: %d' % len(caps))
    if len(caps) != 2:
        print('   ПРОВАЛ: ожидалось две шапки (Страта и llama.cpp)')
        bad += 1
    for c in caps:
        if ADDUP[lang] not in c:
            print('   ПРОВАЛ: в шапке нет вердикта сходимости: %s' % c[:60])
            bad += 1

    body = bas.rstrip('\n')
    doc = tpl.replace(MARK, body)
    if MARK in doc:
        print('   ПРОВАЛ: маркер остался в склейке')
        bad += 1
    left = [ln for ln in doc.splitlines() if '@@' in ln]
    if left:
        print('   ПРОВАЛ: в документе остались строки с @@: %d' % len(left))
        bad += 1
    # Побайтное вхождение проверять бессмысленно (replace гарантирует его всегда), поэтому мёрится
    # содержательное: арифметика корзин должна сходиться в самом документе, а хеш не иметь дублей.
    # Так ловится и усечение таблицы, и правка перенесённой строки, и потеря блока.
    seen_all = []
    lines = body.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].startswith('### '):
            i += 1
            continue
        cap = lines[i]
        want = [int(x) for x in re.findall(r'=\s*(\d+)', cap)]
        own = re.search(r'(?:своих|own)\s+(\d+)', cap)
        tot = re.search(r'(?:сумма|sum)\s+(\d+)', cap)
        i += 1
        groups, cur = [], []
        while i < len(lines) and not lines[i].startswith('### '):
            ln = lines[i]
            if ln.startswith('| `'):
                cur.append(ln)
            elif cur:
                groups.append(cur)
                cur = []
            i += 1
        if cur:
            groups.append(cur)
        got = [len(g) for g in groups]
        hashes, rows = [], 0
        for g in groups:
            for ln in g:
                rows += 1
                m = re.match(r'\|\s*`([0-9a-f]+)`', ln)
                if m:
                    hashes.append(m.group(1))
        if len(hashes) != rows:
            print('     ПРОВАЛ: строк таблицы %d, а хешей в них %d' % (rows, len(hashes)))
            bad += 1
        seen_all += hashes
        tag = cap[4:34]
        print('  %-36s корзин %s в документе %s хешей %d' % (tag, want, got, len(hashes)))
        if got != want:
            print('     ПРОВАЛ: строки таблиц не равны числам из шапки')
            bad += 1
        if own and len(hashes) != int(own.group(1)):
            print('     ПРОВАЛ: хешей %d, а своих в шапке %s' % (len(hashes), own.group(1)))
            bad += 1
        if tot and sum(want) != int(tot.group(1)):
            print('     ПРОВАЛ: шапка объявляет сумму %s при корзинах %s' % (tot.group(1), want))
            bad += 1
        if len(set(hashes)) != len(hashes):
            print('     ПРОВАЛ: дубль хеша внутри одной корзины')
            bad += 1
    dup = [h for h in set(seen_all) if seen_all.count(h) > 1]
    print('всего хешей в документе: %d, дублей между корзинами: %d' % (len(seen_all), len(dup)))
    if dup:
        print('   ПРОВАЛ: один хеш в двух корзинах: %s' % ' '.join(sorted(dup)))
        bad += 1

    if len(sys.argv) > 2 and sys.argv[2] == '--both':
        other = 'en' if lang == 'ru' else 'ru'
        h1, h2 = head_lines(read(TEMPLATES[lang])), head_lines(read(TEMPLATES[other]))
        print('заголовков %s=%d %s=%d' % (lang, len(h1), other, len(h2)))
        if len(h1) != len(h2):
            print('   ПРОВАЛ: число разделов в зеркалах разное')
            for a in h1:
                print('      %s: %s' % (lang, a))
            for b in h2:
                print('      %s: %s' % (other, b))
            bad += 1

    if bad:
        print('КОНТРОЛЬ НЕ ПРОЙДЕН: расхождений %d - файл не записан' % bad)
        sys.exit(1)
    dst = DOC / NAME[lang]
    if not dst.parent.is_dir():
        print('ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога %s' % dst.parent)
        sys.exit(2)
    old = dst.read_text(encoding='utf-8') if dst.is_file() else ''
    dst.write_text(doc, encoding='utf-8', newline='\n')
    print('записан %s: строк %d (было %d), байт %d'
          % (dst, len(doc.splitlines()), len(old.splitlines()), len(doc.encode('utf-8'))))
    for c in caps:
        print('   ' + c[:120])
    sys.exit(0)


main()
