#!/usr/bin/env bash
# Сопроводительные поверхности для коммита четырёх kitall-профилей: перечислены ли
# профили в README/reports harness и есть ли там строки, которые надо обновить.
# Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H='C:/Projects/Strata-3060Ti/harness'

echo "=== где в harness упоминаются профили (cat/таблицы) ==="
grep -rIl --exclude-dir=.git --exclude-dir=__pycache__ -e 'strata-coder-96k' "$H" | sed 's/^/  /'

echo
echo "=== упоминания kitall / kit-all в документации harness ==="
grep -rIn --exclude-dir=.git --exclude-dir=__pycache__ -e 'kitall' -e 'kit-all' \
  "$H"/README*.md "$H"/reports/*.md "$H"/docs/*.md 2>/dev/null | head -20 | sed 's/^/  /'
echo "  (всего строк: $(grep -rIn --exclude-dir=.git --exclude-dir=__pycache__ -e kitall -e 'kit-all' "$H"/README*.md "$H"/reports/*.md "$H"/docs/*.md 2>/dev/null | wc -l))"

echo
echo "=== как выглядит строка профиля в reports/profiles.md (образец) ==="
grep -n 'strata-coder-96k\|strata-coder-128k' "$H/reports/profiles.md" 2>/dev/null | head -6 | sed 's/^/  /'
echo
echo "--- контекст таблицы профилей Страты ---"
grep -n '^|' "$H/reports/profiles.md" 2>/dev/null | sed -n '1,14p' | sed 's/^/  /'

echo
echo "=== numstat четырёх профилей после временного add (только чтобы снять цифры) ==="
git -C "$H" add --intent-to-add -- config/strata-kitall-96k-super.json \
  config/strata-kitall-96k-fa-super.json config/strata-kitall-128k-super.json \
  config/strata-kitall-128k-fa-super.json 2>&1 | sed 's/^/  /'
git -C "$H" diff --numstat -- config/strata-kitall-96k-super.json \
  config/strata-kitall-96k-fa-super.json config/strata-kitall-128k-super.json \
  config/strata-kitall-128k-fa-super.json | sed 's/^/  /'
echo "  индекс сейчас:"
git -C "$H" status --short | sed 's/^/    /'
