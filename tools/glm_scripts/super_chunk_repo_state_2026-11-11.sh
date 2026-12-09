#!/usr/bin/env bash
# Срез состояния трёх реп перед коммитом двузначного вердикта: полный porcelain (чтобы в индекс
# не попала чужая работа параллельного диалога), tip и отставание от origin.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
for r in engine engine-kit-kitall llama.cpp; do
  echo "=== $r ==="
  git -C "$P/$r" log -1 --format='%h %ad %s' --date=format:'%d.%m %H:%M'
  git -C "$P/$r" status -sb | head -1
  echo "porcelain строк: $(git -C "$P/$r" status --porcelain | wc -l)"
  git -C "$P/$r" status --porcelain | head -20
done
