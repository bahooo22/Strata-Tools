#!/bin/bash
# Проверка README-индексов: упоминают ли они разделы profiles.md и сетку 08.11.
set -u
P=/c/Projects/Strata-3060Ti
echo "== файлы README в harness =="
ls "$P"/harness/README*.md 2>/dev/null
echo "== ссылки на profiles.md в harness/README* =="
grep -n -F "profiles.md" "$P"/harness/README*.md 2>/dev/null | cut -c1-170
echo "== ссылки на grid-2026-11-08 в docs/README* и harness =="
grep -rn -F "grid-2026-11-08" "$P"/docs/README*.md "$P"/harness/README*.md 2>/dev/null | cut -c1-170
echo "== упоминания 08.11 в индексах =="
grep -n -E "08\.11|2026-11-08" "$P"/harness/README*.md 2>/dev/null | cut -c1-170
echo "== leftovers .git/MSG_* (кто и когда) =="
ls -l "$P"/harness/.git/MSG_* 2>/dev/null | awk '{print $6, $7, $8, $9}' | head -8
ls "$P"/harness/.git/MSG_* 2>/dev/null | wc -l
