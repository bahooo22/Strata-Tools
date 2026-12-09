#!/usr/bin/env bash
# Профили harness: какой префикс пути стенда используют ТРЕКАЕМЫЕ профили и есть ли
# среди них такие же ссылки на E:\...\Github\Strata-3060Ti. Мерка решает, коммитить
# ли четыре kitall-профиля как есть или сначала перевести путь. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H='C:/Projects/Strata-3060Ti/harness'

echo "=== трекаемые config/*.json: сколько и с каким префиксом стенда ==="
python - "$H" <<'PY'
import json, os, re, subprocess, sys, collections
h = sys.argv[1]
tracked = subprocess.run(['git', '-C', h, 'ls-files', 'config'],
                         capture_output=True, text=True).stdout.split()
c = collections.Counter()
gate = []
for rel in tracked:
    p = os.path.join(h, rel.replace('/', os.sep))
    if not rel.endswith('.json') or not os.path.isfile(p):
        continue
    t = open(p, encoding='utf-8', errors='replace').read()
    m = re.findall(r'([A-Za-z]):[\\/]{1,2}(?:Users|Projects|eXample)', t)
    c[tuple(sorted(set(x.upper() for x in m)))] += 1
    if 'gate_ram' in t:
        pre = re.findall(r'"[^"]*gate_ram\.ps1"', t)
        gate.append((rel, pre[:1]))
print('  трекаемых json в config/:', sum(1 for r in tracked if r.endswith('.json')))
for k, v in c.most_common():
    print('   диск%s -> %d профилей' % (list(k) if k else '(нет путей)', v))
print('  профилей с gate_ram:', len(gate))
for rel, pre in gate[:8]:
    print('    %s  %s' % (rel, pre))
PY

echo
echo "=== четыре kitall-профиля: все ссылки на путь стенда ==="
for f in "$H"/config/strata-kitall-*.json; do
  echo "  --- $(basename "$f")"
  grep -o '"[^"]*Strata-3060Ti[^"]*"' "$f" | sed 's/^/      /'
done

echo
echo "=== есть ли вообще на диске старый путь E:\\...\\Github\\Strata-3060Ti ==="
for p in "E:/eXample/Documents/Source/Github/Strata-3060Ti" \
         "E:/eXample/Documents/Source/Github/Strata-3060Ti/harness/scripts/gate_ram.ps1"; do
  [ -e "$p" ] && echo "  ЕСТЬ $p" || echo "  нет   $p"
done

echo
echo "=== где реально лежит gate_ram.ps1 ==="
find C:/Projects/Strata-3060Ti -maxdepth 3 -name gate_ram.ps1 -printf '  %p\n' 2>/dev/null
