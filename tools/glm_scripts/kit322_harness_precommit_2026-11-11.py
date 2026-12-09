#!/usr/bin/env python3
"""Три мерки перед коммитом harness.

1. junction E: против C: - тот ли это носитель (тогда E:-пути в профилях не битые);
2. gate_ram.ps1 - BOM и есть ли кириллица вне комментариев (тогда BOM обязателен
   для Windows PowerShell 5.1, и правка не косметическая);
3. четыре kitall-профиля - валидный JSON и резолвятся ли пути внутри.

Только чтение. rc=1 если есть профили с отсутствующими путями или битый JSON.
"""
import hashlib
import json
import os
import re
import sys

C = 'C:/Projects/Strata-3060Ti/harness'
E = 'E:/eXample/Documents/Source/Github/Strata-3060Ti/harness'
CYR = re.compile(r'[Ѐ-ӿ]')


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()[:12]


print('=== 1. junction E: против C: ===')
for rel in ['scripts/gate_ram.ps1', 'config/strata-kitall-96k-super.json', 'README.md']:
    a, b = os.path.join(C, rel), os.path.join(E, rel)
    ea, eb = os.path.isfile(a), os.path.isfile(b)
    same = bool(ea and eb and md5(a) == md5(b))
    print('  %-42s C:%-4s E:%-4s совпадает=%s' % (rel, 'есть' if ea else 'нет',
                                                  'есть' if eb else 'нет', same))
print('  один и тот же узел дерева: %s' % (os.path.samefile(C, E) if os.path.isdir(E) else 'каталога E: нет'))

print()
print('=== 2. gate_ram.ps1: BOM и кириллица в выводимых строках ===')
raw = open(os.path.join(C, 'scripts', 'gate_ram.ps1'), 'rb').read()
print('  байт=%d  BOM=%s' % (len(raw), raw[:3] == b'\xef\xbb\xbf'))
txt = raw.decode('utf-8-sig', errors='replace')
lines = [l for l in txt.splitlines() if l.strip()]
out_cyr = [l.strip() for l in lines if CYR.search(l) and not l.strip().startswith('#')]
print('  непустых строк=%d  строк с кириллицей вне комментариев=%d' % (len(lines), len(out_cyr)))
for l in out_cyr[:6]:
    print('    | %s' % l[:110])

print()
print('=== 3. профили strata-kitall-*.json: JSON и резолв путей ===')
bad = 0
cfg = os.path.join(C, 'config')
for name in sorted(os.listdir(cfg)):
    if not (name.startswith('strata-kitall-') and name.endswith('.json')):
        continue
    p = os.path.join(cfg, name)
    try:
        d = json.load(open(p, encoding='utf-8'))
    except Exception as ex:
        print('  %s: JSON битый - %s' % (name, ex))
        bad += 1
        continue
    miss = []
    for key in ('exe', 'cwd', 'tokenizer'):
        v = d.get(key)
        if isinstance(v, str) and not os.path.exists(v.replace('\\', '/')):
            miss.append('%s=%s' % (key, v))
    for v in d.get('lib_dirs', []):
        if not os.path.isdir(v.replace('\\', '/')):
            miss.append('lib_dirs=%s' % v)
    m = re.search(r'-File "?([^"]+?\.ps1)"?', d.get('before_load', ''))
    if m and not os.path.isfile(m.group(1).replace('\\', '/')):
        miss.append('before_load=%s' % m.group(1))
    print('  %-36s json=ок  %s' % (name, 'все пути на месте' if not miss else 'НЕТ: ' + '; '.join(miss)))
    bad += bool(miss)
print('  профилей с отсутствующими путями: %d' % bad)
sys.exit(1 if bad else 0)
