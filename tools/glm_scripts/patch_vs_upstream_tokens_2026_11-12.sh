#!/usr/bin/env bash
# Мерка #2: по всем нашим коммитам позже базы upstream — сверка по САМОМУ ДЛИННОМУ
# идентификатору-токену из добавленных строк (не по всей строке, чтобы markdown-
# разделители и переносы не давали ложных вердиктов).
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"
PYTHONUTF8=1 python - "$E" "$UP" <<'PY'
import subprocess, sys, re
from collections import Counter
repo, up = sys.argv[1], sys.argv[2]
def git(*a):
    p = subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.stdout
def head_grep(tok, rev):
    out = subprocess.run(['git', '-C', repo, 'grep', '-l', '-w', '-E', '--', tok, rev],
                         capture_output=True, text=True, encoding='utf-8', errors='replace')
    return [l.split(':', 2)[1] for l in out.stdout.split() if l.count(':') >= 2] or \
           [l.split(':', 2)[1] for l in out.stdout.splitlines() if l]
ident = re.compile(r'[A-Za-z_][A-Za-z0-9_]{5,}')
rows = []
for line in git('log', '--no-merges', '--format=%h\x1f%an\x1f%ad\x1f%s', '--date=short',
                f'{up}..HEAD').strip().splitlines():
    h, an, ad, sub = line.split('\x1f', 3)
    if an.strip().lower() == 'niko1221':
        continue
    diff = git('show', '--format=', '--unified=0', h)
    toks, files = [], sorted({p for p in git('show', '--format=', '--name-only', h).split() if p})
    for ln in diff.splitlines():
        if ln.startswith('+') and not ln.startswith('+++'):
            for t in ident.findall(ln):
                if t not in toks:
                    toks.append(t)
    toks.sort(key=len, reverse=True)
    pick = [t for t in toks[:6]]
    if not pick:
        rows.append((h, ad, sub, 'НЕТ ТОКЕНОВ', '', files)); continue
    in_head = [t for t in pick if head_grep(t, 'HEAD')]
    in_up = [t for t in pick if head_grep(t, up)]
    if not in_head:
        v = 'В HEAD НЕ НАЙДЕНО'
    elif len(in_up) >= max(1, len(in_head) // 2) and in_up:
        v = 'ЕСТЬ У АПСТРИМА'
    else:
        v = 'наш живой, у апстрима нет'
    rows.append((h, ad, sub, v, ' '.join(in_head or pick[:2]), files))
c = Counter(r[3] for r in rows)
print('всего наших коммитов позже базы:', len(rows))
for k, v in c.most_common():
    print(f'  {v:3d}  {k}')
for want in ('В HEAD НЕ НАЙДЕНО', 'ЕСТЬ У АПСТРИМА'):
    print()
    print(f'== {want} ==')
    for h, ad, sub, v, tok, files in rows:
        if v != want:
            continue
        print(f'  {h} {ad}  {sub[:70]}')
        print(f'      токены: {tok[:90]}')
        print(f'      файлы : {", ".join(files[:6])}{" ..." if len(files) > 6 else ""}')
PY
echo "rc=$?"
