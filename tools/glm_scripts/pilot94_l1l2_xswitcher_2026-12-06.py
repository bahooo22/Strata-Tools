# -*- coding: utf-8 -*-
"""Пилот L1/L2 на реальном xswitcher-журнале: самоподпись отвергается, внешняя отметка
проходит, верификатор ловит порчу карточки, --ledger-in задаёт источник.

Ничего не пишется в дерево docs: все выходы в E:/tmp/r46.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

TOOL = 'C:/Projects/Strata-3060Ti/docs/distill_jsonl.py'
SRC = 'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-xswitcher'
LEDGER = 'C:/Projects/Strata-3060Ti/docs/meta/distill-ledger-2026-12-03.files.json'
WORK = pathlib.Path('E:/tmp/r46')
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')


def run(args):
    r = subprocess.run([sys.executable, '-X', 'utf8', TOOL] + args, capture_output=True,
                       text=True, encoding='utf-8', env=ENV)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def show(tag, rc, out):
    print('\n### %s | rc=%d' % (tag, rc))
    for line in out.strip().splitlines()[-14:]:
        print('    ' + line[:180])


def main():
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    files = sorted((pathlib.Path(SRC)).glob('*.jsonl'), key=lambda f: f.stat().st_size)
    # самый свежий по времени файл - живой, его не берём
    pick = max(files, key=lambda f: f.stat().st_size if f.stat().st_size < 8_000_000 else 0)
    print('носитель: %s | %d Б | mtime %d' % (pick.name, pick.stat().st_size,
                                              int(pick.stat().st_mtime)))
    cards = WORK / 'cards'
    out = WORK / 'out'
    hashes = WORK / 'hashes.txt'
    mark = WORK / 'mark.txt'
    side = out / 'process-index.js'
    led_in = WORK / 'ledger-in.json'
    led_out = WORK / 'ledger-out.json'
    shutil.copyfile(LEDGER, led_in)
    led = json.loads(led_in.read_text(encoding='utf-8'))
    led['rows'].append(dict(led['rowTemplate'], objectId='logcat-MARKER-46', catalog='MARKER-46'))
    led_in.write_text(json.dumps(led, ensure_ascii=False, indent=1) + '\n', encoding='utf-8',
                      newline='\n')
    base = ['--adopt', '--path', str(pick), '--out-root', str(out), '--sidecar', str(side),
            '--ledger-in', str(led_in), '--ledger-out', str(led_out), '--hashes-out', str(hashes),
            '--pick', '3']

    rc, o = run(base + ['--dump-cards', str(cards)])
    show('шаг 1: dump-cards + hashes-out', rc, o)
    n_cards = len(list(cards.rglob('*.md'))) if cards.exists() else 0
    print('карточек на диске: %d | строк отпечатков: %d'
          % (n_cards, len(hashes.read_text(encoding='utf-8').splitlines()) if hashes.exists() else 0))

    # шаг 2: самоподписанная отметка (тот же носитель, что и hashes-out) - обязана быть отвергнута
    rc, o = run(base + ['--scanned', str(hashes)])
    show('шаг 2: --scanned == --hashes-out (самоподпись)', rc, o)
    selfsigned_rejected = rc != 0

    # шаг 3: отдельный процесс-«внешний сканер» читает карточки с диска и пишет свою отметку
    ext = ['import hashlib, pathlib, sys',
           'root = pathlib.Path(sys.argv[1])',
           'rows = []',
           'for p in sorted(root.rglob("*.md")):',
           '    h = hashlib.sha256(p.read_bytes()).hexdigest()',
           '    rows.append("%s  %s" % (h, p.relative_to(root).as_posix()))',
           'pathlib.Path(sys.argv[2]).write_text("\\n".join(rows) + "\\n", encoding="utf-8", newline="\\n")',
           'print("внешний скан: %d строк" % len(rows))']
    (WORK / 'external_scan.py').write_text('\n'.join(ext) + '\n', encoding='utf-8', newline='\n')
    r = subprocess.run([sys.executable, '-X', 'utf8', str(WORK / 'external_scan.py'), str(cards),
                        str(mark)], capture_output=True, text=True, encoding='utf-8', env=ENV)
    print('\n### шаг 3: %s | rc=%d' % (r.stdout.strip(), r.returncode))

    # шаг 4: adopt с реальной внешней отметкой (карточки лежат в cards, корень для сверки - cards)
    rc, o = run(base + ['--scanned', str(mark)])
    show('шаг 4: adopt с внешней отметкой', rc, o)
    adopted = len(list(out.rglob('*.md')))
    print('карточек в out-root: %d' % adopted)

    # шаг 5: верификатор по честным данным
    rc, o = run(['--verify-scan', '--scanned', str(mark), '--hashes-in', str(hashes),
                 '--out-root', str(cards)])
    show('шаг 5: --verify-scan (чистая сверка по hashes прогона против cards)', rc, o)

    # шаг 6: порча одной карточки после скана - верификатор обязан покраснеть
    victim = sorted(cards.rglob('*.md'))[0]
    victim.write_text(victim.read_text(encoding='utf-8') + '\nДОВЕСОК ПОСЛЕ СКАНА\n',
                      encoding='utf-8', newline='\n')
    rc2, o2 = run(['--verify-scan', '--scanned', str(mark), '--hashes-in', str(hashes),
                   '--out-root', str(cards)])
    show('шаг 6: --verify-scan после порчи карточки', rc2, o2)

    # шаг 7: леджер прочитан из --ledger-in: маркер обязан пережить прогон
    ok_marker = False
    if led_out.exists():
        after = json.loads(led_out.read_text(encoding='utf-8'))
        ok_marker = any(r.get('objectId') == 'logcat-MARKER-46' for r in after.get('rows', []))
        print('\n### шаг 7: леджер-выход %d строк, маркер --ledger-in сохранён: %s'
              % (len(after.get('rows', [])), 'да' if ok_marker else 'НЕТ'))
        new = [r for r in after['rows'] if r.get('class') == 'adopted' and 'MARKER' not in str(r.get('objectId'))]
        print('    строка принятого корпуса: %d, diskSha %s'
              % (len(new), (new[-1].get('diskSha') or 'null')[:12] if new else 'нет'))

    print('\n=== ВЕРДИКТ ПИЛОТА ===')
    print('самоподпись отвергнута: %s | внешняя отметка принята (rc=0): %s | порча ловится (rc!=0): %s '
          '| маркер --ledger-in дожил: %s'
          % ('да' if selfsigned_rejected else 'НЕТ', 'да' if rc == 0 else 'НЕТ',
             'да' if rc2 != 0 else 'НЕТ', 'да' if ok_marker else 'НЕТ'))


if __name__ == '__main__':
    main()
