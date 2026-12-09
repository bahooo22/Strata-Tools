#!/bin/bash
# Заголовки profiles.md (h1-h3) и текущая ручная запись в manifest.js — чтобы обновить строки/байты/заголовки.
P="C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
echo "== заголовки profiels.md =="
grep -n -E "^#{1,3} " "$P" 2>&1
echo
echo "== wc =="
wc -lc "$P" 2>&1
echo
echo "== md_headings в build_manifest.py =="
sed -n '185,200p' "C:/Projects/Strata-3060Ti/docs/build_manifest.py" 2>&1
