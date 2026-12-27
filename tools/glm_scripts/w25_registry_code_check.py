"""Сверяет каждую запись FEATURE-REGISTRY.json с кодом дерева.

usage: w25_registry_code_check.py <WORKTREE> [--quiet]

Мера отвечает на вопрос, который board_audit не покрывает: тот ли код стоит за
адресом в реестре. Проверяет статикой, без прогонов:

  A. sites `path:line` — путь существует, строка в пределах файла;
  B. тот же адрес подтверждён токеном записи (guard/рычаг/имя) в окне +-12 строк;
  C. рычаги `levers` / `levers_code` встречаются в исходниках дерева;
  D. адреса вида `file.cu:NNN` в default_basis/what/why разрешимы по basename;
  E. `exe` подтверждён в системе сборки (CMake/*.cmake/*.sh/*.py) — только WARN.

FAIL (код выхода 1) — A, B, C, D; E в код не влияет. Пустой реестр — провал меры.
"""
import io
import json
import os
import re
import sys

SRC_EXT = ('.cu', '.cuh', '.cpp', '.hpp', '.h', '.cc')
# generate.cpp в этом дереве — 2.7 МБ (38 989 строк): срез на сотни килобайт даёт ложные
# «строка вне файла», поэтому читает целиком, а не головой.
CAP = 24_000_000
WINDOW = 12
STOP = {'strata', 'core', 'const', 'auto', 'bool', 'void', 'return', 'true', 'false',
         'int', 'size', 'std', 'nullptr', 'else', 'this', 'main', 'value', 'flag'}
SITE = re.compile(r'^(.*):(\d+)$')
BASIS = re.compile(r'([A-Za-z0-9_./-]+\.(?:cu|cuh|cpp|hpp|cc|h)):(\d+)')
IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{3,}')


def rd(path):
    try:
        return io.open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


def load_sources(worktree):
    files = {}
    for root, dirs, names in os.walk(os.path.join(worktree, 'engine')):
        dirs[:] = [d for d in dirs if d not in ('build', '.git', 'third_party')]
        for n in names:
            if n.endswith(SRC_EXT):
                p = os.path.join(root, n)
                files[os.path.relpath(p, worktree).replace('\\', '/')] = rd(p)[:CAP]
    return files


def tokens(rec):
    """Токены, которыми запись обязана быть видна в коде."""
    out = set()
    guard = rec.get('guard') or ''
    out |= {t for t in IDENT.findall(guard) if t.lower() not in STOP}
    for lev in list(rec.get('levers') or []) + list(rec.get('levers_code') or []):
        out.add(lev.strip('-'))
    name = rec.get('name') or ''
    out |= {t for t in re.split(r'[.\-_/]', name) if len(t) > 3 and t.lower() not in STOP}
    return {t for t in out if len(t) > 3}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    wt = sys.argv[1]
    quiet = '--quiet' in sys.argv
    reg_path = os.path.join(wt, 'docs', 'FEATURE-REGISTRY.json')
    if not os.path.isfile(reg_path):
        print('REGISTRY-CODE FAIL: нет %s' % reg_path)
        return 1
    reg = json.loads(rd(reg_path))
    records = reg.get('records') or []
    if not records:
        print('REGISTRY-CODE FAIL: реестр пуст (записей 0) — проверка не состоялась')
        return 1

    sources = load_sources(wt)
    allsrc = '\n'.join(sources.values())
    buildsrc = []
    for root, dirs, names in os.walk(wt):
        dirs[:] = [d for d in dirs if d not in ('.git', 'build', 'out')]
        for n in names:
            if n == 'CMakeLists.txt' or n.endswith('.cmake'):
                buildsrc.append(rd(os.path.join(root, n)))
    buildsrc = '\n'.join(buildsrc) + allsrc
    fails, warns, checks = [], [], 0

    for rec in records:
        nm = rec.get('name', '?')
        # A + B
        for site in rec.get('sites') or []:
            checks += 1
            m = SITE.match(site)
            if not m:
                fails.append('%s: site без номера строки: %s' % (nm, site))
                continue
            path, line = m.group(1), int(m.group(2))
            text = sources.get(path)
            if text is None and not os.path.isfile(os.path.join(wt, path.replace('/', os.sep))):
                fails.append('%s: нет файла %s' % (nm, path))
                continue
            if text is None:
                text = rd(os.path.join(wt, path.replace('/', os.sep)))[:CAP]
            lines = text.split('\n')
            if line > len(lines):
                fails.append('%s: %s вне файла (%d строк)' % (nm, site, len(lines)))
                continue
            lo, hi = max(0, line - 1 - WINDOW), min(len(lines), line + WINDOW)
            window = '\n'.join(lines[lo:hi])
            tk = tokens(rec)
            if tk and not any(t in window for t in tk):
                fails.append('%s: адрес %s не подтверждён ни одним токеном записи' % (nm, site))
        # C
        for lev in list(rec.get('levers') or []) + list(rec.get('levers_code') or []):
            checks += 1
            key = lev.strip()
            if key and key not in allsrc:
                fails.append('%s: рычаг %s не найден в исходниках дерева' % (nm, key))
        # D
        for field in ('default_basis', 'what', 'why', 'why_so'):
            for m in BASIS.finditer(rec.get(field) or ''):
                checks += 1
                base, line = m.group(1), int(m.group(2))
                hit = next((t for p, t in sources.items() if p.endswith('/' + base) or p == base), None)
                if hit is None:
                    hit = next((rd(os.path.join(wt, p.replace('/', os.sep)))
                                for p in [base] if os.path.isfile(os.path.join(wt, base))), None)
                if hit is None:
                    fails.append('%s: %s -> нет файла %s' % (nm, field, base))
                elif line > len(hit.split('\n')):
                    fails.append('%s: %s -> %s:%d вне файла (%d строк)'
                                 % (nm, field, base, line, len(hit.split('\n'))))
        # E: цель сборки пишет имя без суффикса ОС (strata-q36 -> strata-q36.exe),
        # поэтому сравниваем stem по всем сборочным файлам дерева.
        exe = (rec.get('exe') or '').replace('.exe', '')
        if exe and exe not in buildsrc:
            warns.append('%s: exe %s не подтверждён в сборке/коде' % (nm, rec.get('exe')))

    for f in fails:
        print('FAIL %s' % f)
    for w in warns:
        print('WARN %s' % w)
    if not quiet:
        print('REGISTRY-CODE %s (записей=%d, файлов_src=%d, проверок=%d, FAIL=%d, WARN=%d)'
              % ('OK' if not fails else 'FAIL', len(records), len(sources), checks,
                 len(fails), len(warns)))
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
