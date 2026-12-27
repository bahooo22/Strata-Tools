"""Статическая сверка имён ledger-баннеров в коде с записями FEATURE-REGISTRY.json.

Зачем: мера `w25_g4_ledger.py` сравнивает реестр со СНЯТЫМ stderr-логом, то есть требует прогона
движка.  Пока GPU занят, проверить «генератор реестра ничего не пропустил» нельзя, а половину
расхождений видно и без исполнения: вызов `strata::core::feature("<имя>", ...)` в исходниках — это
ровно то место, откуда баннер `[feature] <имя>: on|off|degraded` появится в логе.  Отсюда две
находки без GPU: имя в коде, но не в реестре (генератор пропустил место регистрации), и запись в
реестре без единого вызова в коде (адрес уехал или правка откатилась).

usage: w25_static_ledger_gap.py <WORKTREE> [--quiet]
RC 0 = расхождений нет, 1 = есть находки, 2 = проверка не состоялась (нет реестра/записей).
"""
import json
import os
import re
import sys

CALL = re.compile(r'core::feature\(\s*"([a-z0-9._-]+)"')
SRC_EXT = ('.cpp', '.cu', '.cuh', '.hpp', '.cc', '.cxx')
SKIP_DIRS = {'build', 'out', '.git', '__pycache__'}


def collect(worktree):
    """имя -> список файлов, где стоит вызов; путь нормализован к слэшам."""
    found = {}
    root_dir = os.path.join(worktree, 'engine', 'src')
    for root, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if not name.endswith(SRC_EXT):
                continue
            path = os.path.join(root, name).replace(os.sep, '/')
            try:
                with open(path, encoding='utf-8', errors='ignore') as fh:
                    text = fh.read()
            except OSError:
                continue
            for match in CALL.finditer(text):
                found.setdefault(match.group(1), []).append(path)
    return found


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    worktree = sys.argv[1]
    quiet = '--quiet' in sys.argv
    reg_path = os.path.join(worktree, 'docs', 'FEATURE-REGISTRY.json')
    if not os.path.isfile(reg_path):
        print('STATIC-LEDGER FAIL: нет %s' % reg_path)
        return 2
    with open(reg_path, encoding='utf-8') as fh:
        reg = json.load(fh)
    records = reg.get('records') or []
    names = {r.get('name') for r in records if r.get('name')}
    if not names:
        print('STATIC-LEDGER FAIL: реестр пуст (записей 0) - проверка не состоялась')
        return 2
    found = collect(worktree)
    in_code_only = sorted(set(found) - names)
    in_reg_only = sorted(names - set(found))
    print('STATIC-LEDGER: записей=%d имён_в_коде=%d вызовов=%d в_коде_нет_в_реестре=%d в_реестре_нет_вызова=%d'
          % (len(names), len(found), sum(len(v) for v in found.values()),
             len(in_code_only), len(in_reg_only)))
    for name in in_code_only:
        print('EXTRA  %s: вызов есть (%s), в реестре имени нет' % (name, sorted(set(found[name]))[0]))
    for name in in_reg_only:
        print('MISSING %s: запись в реестре есть, вызова core::feature() в дереве не найдено' % name)
    if not quiet:
        for name in sorted(names & set(found)):
            sites = sorted(set(found[name]))
            print('OK     %-34s %d вызов(а) в %d файл(ах)' % (name, len(found[name]), len(sites)))
    if in_code_only or in_reg_only:
        print('STATIC-LEDGER FAIL')
        return 1
    print('STATIC-LEDGER OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
