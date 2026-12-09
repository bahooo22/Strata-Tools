#!/bin/bash
# Финальный контроль: нигде в docs/ и в черновиках не осталось ложной привязки 64k к MTP 2.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
echo "===== все упоминания MTP 2 / mtp 2 в docs/ и черновиках ====="
grep -rn -i "mtp 2\|mtp=2\|mtp 2 " \
  "C:/Projects/Strata-3060Ti/docs/measurements" \
  "C:/Projects/Strata-3060Ti/docs/reports" \
  "C:/Users/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/publish-draft-strata-comment.md" \
  2>/dev/null | grep -v "^Binary"
echo
echo "===== строки, где 64k стоит рядом с MTP 2 ====="
grep -rn -i "64k" \
  "C:/Projects/Strata-3060Ti/docs/measurements" \
  "C:/Projects/Strata-3060Ti/docs/reports" \
  "C:/Users/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/publish-draft-strata-comment.md" \
  2>/dev/null | grep -i "mtp"
