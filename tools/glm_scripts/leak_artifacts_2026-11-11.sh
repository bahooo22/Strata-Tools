#!/bin/bash
# Мерка чистоты текстов, добавленных и исправленных в этом отрезке.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
LEAK='/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
cd /c/Projects/Strata-3060Ti || exit 9
python -X utf8 "$LEAK" --prose \
  "docs/reports/llamastrata-3060ti-2026-11-04-13-23md-0207.md" \
  "docs/upstream/llamastrata-3060ti-2026-11-04-13-23md-0072.md" \
  "$SESS/accept-inbox-ui-2026-11-11.md"
rc=$?
echo "rc(leakcheck-artifacts)=$rc"
wc -c "docs/reports/llamastrata-3060ti-2026-11-04-13-23md-0207.md" \
      "docs/upstream/llamastrata-3060ti-2026-11-04-13-23md-0072.md" \
      "$SESS/accept-inbox-ui-2026-11-11.md"
