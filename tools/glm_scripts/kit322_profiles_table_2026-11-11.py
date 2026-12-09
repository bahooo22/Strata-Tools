#!/usr/bin/env python3
"""Таблица четырёх kitall-профилей и их отличий от парных strata-coder-*.json.

Нужно, чтобы тело коммита описывало фактические различия (окно, reserve, env, порт),
а не пересказывало имена файлов. Только чтение.
"""
import json
import os

C = 'C:/Projects/Strata-3060Ti/harness/config'
KEYS = ('--max-context', '--chunk', '--batch', '--prefill', '--mtp', '--kv-type',
        '--vram-reserve-mib', '--draft-vocab', '--n-cpu-moe', '--att-mb', '--native')


def args_map(d):
    a = d.get('args', [])
    out = {}
    i = 0
    while i < len(a):
        if str(a[i]).startswith('--'):
            val = a[i + 1] if i + 1 < len(a) and not str(a[i + 1]).startswith('--') else True
            out[a[i]] = val
            i += 2 if val is not True else 1
        else:
            i += 1
    return out


def brief(name):
    d = json.load(open(os.path.join(C, name), encoding='utf-8'))
    m = args_map(d)
    row = {
        'name': name,
        'exe': d.get('exe', '').replace('C:\\Projects\\Strata-3060Ti\\', ''),
        'port': d.get('port'),
        'ctx': m.get('--max-context'),
        'chunk': m.get('--chunk'),
        'prefill': m.get('--prefill'),
        'mtp': m.get('--mtp'),
        'kv': m.get('--kv-type'),
        'reserve': m.get('--vram-reserve-mib'),
        'dvocab': m.get('--draft-vocab'),
        'ncmoe': m.get('--n-cpu-moe'),
        'no-graph': '--no-graph' in d.get('args', []),
        'env': d.get('env') or {},
        'minvram': d.get('min_free_vram_mib'),
        'model': os.path.basename(str(m.get('--native', ''))),
    }
    return row, d


rows = []
for n in ('strata-kitall-96k-super.json', 'strata-kitall-96k-fa-super.json',
          'strata-kitall-128k-super.json', 'strata-kitall-128k-fa-super.json'):
    r, _ = brief(n)
    rows.append(r)

cols = ('name', 'ctx', 'chunk', 'prefill', 'mtp', 'kv', 'reserve', 'dvocab', 'ncmoe',
        'no-graph', 'port', 'minvram')
print('=== четыре kitall-профиля ===')
for r in rows:
    print('  ' + '  '.join('%s=%s' % (c, r[c]) for c in cols))
    print('      env=%s' % (r['env'] or 'нет'))
    print('      exe=%s  модель=%s' % (r['exe'], r['model']))

print()
print('=== чем kitall-профиль отличается от парного strata-coder-* ===')
pairs = [('strata-kitall-96k-super.json', 'strata-coder-96k.json'),
         ('strata-kitall-128k-super.json', 'strata-coder-128k.json')]
for kit, coder in pairs:
    if not os.path.isfile(os.path.join(C, coder)):
        print('  %s: партнёра %s нет в config/' % (kit, coder))
        continue
    _, a = brief(kit)
    _, b = brief(coder)
    diffs = []
    for k in sorted(set(a) | set(b)):
        if k == 'model_name':
            continue
        if a.get(k) != b.get(k):
            diffs.append('%s: kitall=%r coder=%r' % (k, a.get(k), b.get(k)))
    print('  %s  против  %s' % (kit, coder))
    for x in diffs:
        print('      %s' % x[:150])
