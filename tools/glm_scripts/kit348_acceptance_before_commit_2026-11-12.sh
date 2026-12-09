#!/usr/bin/env bash
# Приёмка #348 перед коммитом: (1) не осталось ли временных зондов в скрипте, (2) что реально
# изменено в двух репозиториях (engine и llama-kit - отдельные .git), (3) скан утечек единой
# мерой по каждому файлу правки, (4) numstat для цифр в теле коммита. Коды возврата снимаем
# сразу после меры, для пайпа - PIPESTATUS.
set -u
ENGINE="/c/Projects/Strata-3060Ti/engine"
LLAMA="/c/Projects/Strata-3060Ti/llama-kit"
LEAK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== 1. остатки диагностики в скрипте =="
z=$(grep -n 'ЗОНД\|probe348\|dbg348' "$ENGINE/packaging/kit/ci/build_kit.ps1")
if [ -z "$z" ]; then echo "чисто: строк зонда нет"; else echo "НАЙДЕНО:"; echo "$z"; fi
echo "число строк build_kit.ps1: $(wc -l < "$ENGINE/packaging/kit/ci/build_kit.ps1")"

echo
echo "== 2. git-состояние двух репозиториев =="
for r in "$ENGINE" "$LLAMA"; do
  echo "--- $r"
  git -C "$r" rev-parse --abbrev-ref HEAD
  echo "HEAD: $(git -C "$r" rev-parse --short HEAD)"
  echo "ahead/behind против @{u}: $(git -C "$r" status -sb | head -1)"
  git -C "$r" status --porcelain | sed 's/^/  /'
done

echo
echo "== 3. скан утечек (канон, --prose) =="
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
files=(
  "$ENGINE/packaging/kit/ci/build_kit.ps1"
  "$ENGINE/packaging/kit/README.ru.md"
  "$ENGINE/packaging/kit/README.en.md"
  "$ENGINE/.github/workflows/kit-build.yml"
  "$ENGINE/.github/workflows/kit-release.yml"
  "$LLAMA/.github/workflows/kit-build-cuda.yml"
)
for f in "${files[@]}"; do
  win=$(python -c "import sys;print(sys.argv[1].replace('/','\\\\'))" "$f")
  out=$(python -X utf8 "$LEAK" --prose "$win" 2>&1); rc=$?
  n=$(printf '%s\n' "$out" | wc -l)
  echo "rc=$rc строк вывода=$n  $(basename "$(dirname "$(dirname "$f")")")/$(basename "$f")"
  if [ "$rc" -ne 0 ]; then printf '%s\n' "$out" | sed 's/^/    /'; fi
done

echo
echo "== 4. numstat (engine) =="
git -C "$ENGINE" diff --numstat -- packaging/kit/ci/build_kit.ps1 packaging/kit/README.ru.md packaging/kit/README.en.md .github/workflows/kit-build.yml .github/workflows/kit-release.yml
echo "== numstat (llama-kit) =="
git -C "$LLAMA" diff --numstat -- .github/workflows/kit-build-cuda.yml
