#!/usr/bin/env bash
# Кто и откуда ссылается на четыре спорных SVG, и где эти файлы реально лежат. Read-only.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
for b in guess-and-check.svg how-it-works.svg strata-lockup-dark.svg strata-lockup-light.svg; do
  echo "===== $b"
  echo "--- где лежит на диске:"
  find "$P" -name "$b" -not -path "*/node_modules/*" 2>/dev/null | sed "s|$P/||" | sed 's/^/    /'
  echo "--- кто ссылается (файл:строка):"
  grep -rn "$b" "$P/engine/docs" "$P/llama.cpp/bench-3060ti" "$P/docs" "$P/README.md" 2>/dev/null \
    | sed "s|$P/||" | cut -d: -f1-2 | sed 's/^/    /' | sort -u | head -n 12
done
echo "===== число SVG в трёх каталогах"
for d in "$P/docs/assets" "$P/engine/docs/assets" "$P/llama.cpp/bench-3060ti/assets"; do
  printf '%-52s %s\n' "${d#$P/}" "$(ls "$d" 2>/dev/null | grep -c '\.svg$')"
done
