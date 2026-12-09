#!/usr/bin/env bash
# staging и пересъём numstat для коммита двузначного вердикта super-chunk N=8.
# add строго по именам: в общее дерево пишет параллельный диалог, `git add -A` сюда запрещён.
set -u
P='C:/Projects/Strata-3060Ti'
for r in engine engine-kit-kitall llama.cpp; do
  case "$r" in
    llama.cpp) paths=(bench-3060ti/full-measurement-report.md bench-3060ti/full-measurement-report.ru.md \
                        bench-3060ti/llama-fork-report.md bench-3060ti/llama-fork-report.ru.md \
                        bench-3060ti/strata-fork-report.md bench-3060ti/strata-fork-report.ru.md) ;;
    *)         paths=(docs/research/full-measurement-report.md docs/research/full-measurement-report.ru.md \
                        docs/research/llama-fork-report.md docs/research/llama-fork-report.ru.md \
                        docs/research/strata-fork-report.md docs/research/strata-fork-report.ru.md) ;;
  esac
  echo "=== $r ==="
  git -C "$P/$r" add -- "${paths[@]}" || { echo "ADD FAILED $r"; exit 1; }
  echo "-- индекс (что реально staged):"
  git -C "$P/$r" diff --cached --numstat
  echo "-- не staged (чужое / незакрытое):"
  git -C "$P/$r" status --porcelain | grep -v '^M ' || true
done
