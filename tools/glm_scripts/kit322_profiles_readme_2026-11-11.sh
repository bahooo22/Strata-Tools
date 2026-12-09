#!/usr/bin/env bash
# Компаньон-разведка перед коммитом профилей: стиль заголовков истории harness,
# есть ли в README/reports перечень профилей, куда должны войти четыре kitall-имени,
# и кто такие профили в kit/recommend.py. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H='C:/Projects/Strata-3060Ti/harness'

echo "=== история harness: стиль заголовков ==="
git -C "$H" log -6 --format='  %h %s' | sed 's/^/  /'

echo
echo "=== README.md: раздел про профили (контекст строк 240-285) ==="
sed -n '236,290p' "$H/README.md" | cat -n | sed 's/^/  /'

echo
echo "=== reports/profiles.md: структура (заголовки и первое вхождение профилей) ==="
grep -n '^#\{1,3\} ' "$H/reports/profiles.md" | head -25 | sed 's/^/  /'
echo
echo "=== упоминание imen profili v reports/profiles.md ==="
grep -n 'kitall\|strata-coder-96k\|96k-super\|config/' "$H/reports/profiles.md" | head -20 | sed 's/^/  /'

echo
echo "=== kit/recommend.py: как перечислены профили ==="
grep -n 'strata-coder\|kitall\|PROFILE' "$H/kit/recommend.py" | head -20 | sed 's/^/  /'
