#!/bin/bash
# Ищем ложные числа Q5 (703.8 / 663.0) и следы llmfan Q5 в отчёте помощницы и в profiles.md.
DOC="C:/Projects/Strata-3060Ti/docs"
HAR="C:/Projects/Strata-3060Ti/harness"

echo "== ложные числа во всём docs/ и harness/reports =="
grep -rn "703\.8\|663\.0" "$DOC" "$HAR/reports" 2>/dev/null | grep -v "grid-2026-11-07"
echo "grep rc=$? (1 = кроме сетки 07.11 чисто)"

echo
echo "== llmfan Q5 в отчёте stock-vs-fork =="
grep -n "Q5_K_S\|llmfan" "$DOC/reports/2026-11-08-stock-vs-fork.md" "$DOC/reports/2026-11-08-stock-vs-fork.ru.md" | head -30

echo
echo "== llmfan Q5 в profiles.md =="
grep -n "Q5_K_S\|llmfan" "$HAR/reports/profiles.md" | head -30

echo
echo "== размеры отчёта и profiles =="
for f in "$DOC/reports/2026-11-08-stock-vs-fork.md" "$DOC/reports/2026-11-08-stock-vs-fork.ru.md" "$HAR/reports/profiles.md"; do
  printf '%-60s lines=%s bytes=%s\n' "$(basename "$f")" "$(wc -l < "$f")" "$(wc -c < "$f")"
done
