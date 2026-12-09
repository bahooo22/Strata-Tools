#!/usr/bin/env bash
# Маршрут JSONL, пункт 3: план автоматики docs/ без записи (--adopt не запускается).
# Вход — свалка docs/inbox/, выход — таблица «было -> станет» в лог.
set -u
cd /c/Projects/Strata-3060Ti || exit 2

echo "=== selftest автоматики ($(date +%H:%M:%S)) ==="
python -X utf8 docs/inbox_autopilot.py --selftest
echo "rc=$?"

echo "=== scan|parse|classify|plan ($(date +%H:%M:%S)) ==="
python -X utf8 docs/inbox_autopilot.py --scan --parse --classify --plan
echo "rc=$?"

echo "готово $(date +%H:%M:%S)"
