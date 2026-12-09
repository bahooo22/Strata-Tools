#!/usr/bin/env bash
# Разбор незакоммиченного в harness: diff gate_ram.ps1 (моя правка или чужая?) и
# содержимое четырёх untracked профилей strata-kitall-*.json. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H='C:/Projects/Strata-3060Ti/harness'

echo "=== diff scripts/gate_ram.ps1 (с numstat) ==="
git -C "$H" diff --numstat -- scripts/gate_ram.ps1 | sed 's/^/  /'
git -C "$H" diff -- scripts/gate_ram.ps1 | head -40 | sed 's/^/  /'

echo
echo "=== BOM в gate_ram.ps1: рабочая копия против HEAD ==="
python - "$H" <<'PY'
import subprocess, sys
h = sys.argv[1]
p = h + '/scripts/gate_ram.ps1'
work = open(p, 'rb').read()
head = subprocess.run(['git', '-C', h, 'show', 'HEAD:scripts/gate_ram.ps1'],
                      capture_output=True).stdout
print('  рабочая: %d байт, BOM=%s' % (len(work), work[:3] == b'\xef\xbb\xbf'))
print('  HEAD:    %d байт, BOM=%s' % (len(head), head[:3] == b'\xef\xbb\xbf'))
PY

echo
echo "=== untracked профили: байты, mtime, содержимое ==="
for f in "$H"/config/strata-kitall-*.json; do
  printf -- '--- %s  %s байт  %s\n' "$(basename "$f")" "$(stat -c %s "$f")" "$(stat -c %y "$f" | cut -c1-16)"
  cat "$f" | sed 's/^/    /'
done

echo
echo "=== с чем сравнивать: трекаемые профили kit-all в индексе ==="
git -C "$H" ls-files config | grep -i kitall | sed 's/^/  /' || echo "  нет трекаемых kitall"
