#!/bin/bash
# Шаг 2 ритуала: сверка пар (+N/-M) тела с numstat HEAD..worktree+index.
set -u
PY=/c/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe
CK="/c/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
cd /c/Projects/Strata-3060Ti/harness || exit 1
"$PY" -X utf8 "$CK" .git/MSG_profiles-cdh-0811 -- reports/profiles.md
echo "rc_check=$?"
echo "== контрольная сумма тела (меняется = пересканировать) =="
certutil -hashfile .git/MSG_profiles-cdh-0811 SHA256 2>/dev/null | sed -n 2p
wc -l -c .git/MSG_profiles-cdh-0811
