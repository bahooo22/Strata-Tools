#!/usr/bin/env bash
# Третий срез: развести два разных docs. В контейнере есть вне-git витрина
# C:/Projects/Strata-3060Ti/docs и git-дерево C:/Projects/Strata-3060Ti/engine/docs.
# Меряем: что реально лежит в engine/docs, где build_manifest.py, и какие из этих
# путей в индексе. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'
E="$R/engine"

echo "=== engine/docs: верхний уровень на диске ==="
ls -1 "$E/docs" 2>/dev/null | sed 's/^/  /'

echo
echo "=== engine/docs/upstream на диске ==="
ls -1 "$E/docs/upstream" 2>/dev/null | sed 's/^/  /' || echo "  каталога нет"

echo
echo "=== engine/docs/reports на диске ==="
ls -1 "$E/docs/reports" 2>/dev/null | sed 's/^/  /' || echo "  каталога нет"

echo
echo "=== engine: всё docs/* в индексе, по подкаталогам ==="
git -C "$E" ls-files 'docs/*' | awk -F/ '{print $2}' | sort | uniq -c | sed 's/^/  /'

echo
echo "=== engine: untracked и игнор в docs ==="
git -C "$E" status --porcelain --untracked-files=all -- docs | head -30 | sed 's/^/  /'
echo "  проверено игнорирование docs/upstream: $(git -C "$E" check-ignore -v docs/upstream 2>/dev/null || echo нет)"
echo "  проверено игнорирование docs/reports:  $(git -C "$E" check-ignore -v docs/reports 2>/dev/null || echo нет)"

echo
echo "=== где живёт build_manifest.py ==="
find "$R" -maxdepth 3 -name build_manifest.py -printf '  %p\n' 2>/dev/null

echo
echo "=== витрина vs engine: один ли файл (размер/хеш) для sync-audit ==="
for f in "$R/docs/upstream/2026-11-11-sync-audit.md" "$E/docs/upstream/2026-11-11-sync-audit.md"; do
  if [ -e "$f" ]; then
    printf '  %s  %s байт  %s\n' "$f" "$(stat -c %s "$f")" "$(md5sum "$f" | cut -c1-12)"
  else
    echo "  нет   $f"
  fi
done
