#!/usr/bin/env bash
# Мерка: не мешаются ли наши патчи с кодом HEAD апстримов.
#  A. сколько наших уникальных коммитов в main против upstream и в каких путях
#  B. по маркерной строке каждого коммита: есть ли она в HEAD и есть ли в upstream/main
#     (в HEAD нет = правку затёрли синком; в upstream/main есть = апстрим сам принёс то же)
#  C. горячие пересечения: наши пути против путей последних 40 коммитов апстрима
#  D. соседство гейтов в q36_engine.cu (наш квант-фик против их context-fit)
set -u
E="/c/Projects/Strata-3060Ti/engine"
git -C "$E" rev-parse --verify HEAD >/dev/null 2>&1 || { echo "НЕТ репы $E"; exit 2; }

echo "== ref'ы =="
git -C "$E" for-each-ref --format='%(refname:short) %(objectname:short)' | grep -i -E "upstream|origin|main" | head -12
UP=$(git -C "$E" for-each-ref --format='%(refname:short)' | grep -m1 -E '^upstream/main$' || true)
[ -n "$UP" ] || UP=$(git -C "$E" for-each-ref --format='%(refname:short)' | grep -m1 -i 'upstream' || true)
echo "база сравнения: ${UP:-НЕ НАЙДЕНА}"
[ -n "$UP" ] || exit 2
MB=$(git -C "$E" merge-base HEAD "$UP")
echo "merge-base HEAD/$UP: ${MB:0:9}  ($(git -C "$E" log -1 --format=%ad --date=short "$MB"))"
echo "наших коммитов позже базы: $(git -C "$E" rev-list --no-merges --count "$UP"..HEAD)"
echo "коммитов апстрима позже базы: $(git -C "$E" rev-list --no-merges --count HEAD.."$UP")"

echo
echo "== B. маркеры наших коммитов: HEAD против $UP =="
python - "$E" "$UP" <<'PY'
import subprocess, sys, os, re
repo, up = sys.argv[1], sys.argv[2]
def git(*a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True,
                          encoding='utf-8', errors='replace').stdout
rows = []
log = git('log', '--no-merges', '--format=%h\x1f%an\x1f%ad\x1f%s', '--date=short', f'{up}..HEAD').strip()
for line in log.splitlines():
    h, an, ad, sub = line.split('\x1f', 3)
    if an.strip().lower() in ('niko1221',):
        continue
    diff = git('show', '--format=', '--unified=0', h)
    marker = ''
    for ln in diff.splitlines():
        if ln.startswith('+') and not ln.startswith('+++'):
            t = ln[1:].strip()
            if len(t) >= 24 and t.isascii() and not t.startswith(('//', '*')):
                marker = t
                break
    if not marker:
        rows.append((h, ad, sub, '', 'НЕТ МАРКЕРА', ''))
        continue
    def cnt(rev):
        out = subprocess.run(['git', '-C', repo, 'grep', '-c', '-F', '--', marker, rev],
                             capture_output=True, text=True, encoding='utf-8', errors='replace')
        return out.stdout.strip() or ''
    head_hit, up_hit = cnt('HEAD'), cnt(up)
    if not head_hit and not up_hit:
        verdict = 'ЗАТЕРТ В HEAD'
    elif head_hit and not up_hit:
        verdict = 'наш живой, у апстрима нет'
    elif head_hit and up_hit:
        verdict = 'ЕСТЬ У АПСТРИМА'
    else:
        verdict = 'только у апстрима'
    rows.append((h, ad, sub, verdict, marker[:60], ''))
from collections import Counter
c = Counter(r[3] for r in rows)
for k, v in c.most_common():
    print(f'  {v:3d}  {k}')
print()
for h, ad, sub, verdict, marker, _ in rows:
    if verdict != 'наш живой, у апстрима нет':
        print(f'  {h} {ad} [{verdict}] {sub[:64]}')
        print(f'      {marker[:80]}')
PY

echo
echo "== C. пересечение наших путей с последними 40 коммитами апстрима =="
python - "$E" "$UP" <<'PY'
import subprocess, sys
repo, up = sys.argv[1], sys.argv[2]
def git(*a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True,
                          encoding='utf-8', errors='replace').stdout
mine = set()
for h in git('log', '--no-merges', '--format=%h', f'{up}..HEAD').split():
    an = git('show', '-s', '--format=%an', h).strip()
    if an.lower() == 'niko1221':
        continue
    mine |= {p for p in git('show', '--format=', '--name-only', h).split() if p}
theirs = set()
for h in git('log', '--no-merges', '--format=%h', '-40', up).split():
    theirs |= {p for p in git('show', '--format=', '--name-only', h).split() if p}
inter = sorted(mine & theirs)
print(f'наши пути: {len(mine)}   пути апстрима (40 комм.): {len(theirs)}   пересечение: {len(inter)}')
for p in inter[:25]:
    print('  ', p)
PY

echo
echo "== D. гейты в q36_engine.cu рядом =="
grep -n 'does not fit on this graphics card\|tokens fit here\|kv_tok_f32\|need %.1f MiB\|one_session_fit' \
  "$E/include/strata/qwen35/context_fit.hpp" "$E/src/q36_engine.cu" 2>/dev/null | head -20
rc=$?
echo "rc=$rc"
