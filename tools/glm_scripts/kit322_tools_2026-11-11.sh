#!/usr/bin/env bash
# Инструменты хвоста #322: чем упаковывать, чем сливать замеры, как гонять тесты, что лежит в dist.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'
E='C:/Projects/Strata-3060Ti/engine'
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'

echo "=== dist: что уже есть ==="
ls -1 /c/Projects/Strata-3060Ti/dist 2>/dev/null | sed 's/^/  /' | head -12
for d in /c/Projects/Strata-3060Ti/dist/gpu-infer-kit-kitall; do
  echo "  --- $d ---"
  find "$d" -maxdepth 2 -printf '    %y %s %p\n' 2>/dev/null | head -30
done

echo
echo "=== pack_kit: где и как вызывается ==="
find "$E" "$L" /c/Projects/Strata-3060Ti/harness -maxdepth 4 -iname "pack_kit*" -printf '  %p\n' 2>/dev/null | head
echo
echo "=== build_kit: где и как вызывается ==="
find "$E" /c/Projects/Strata-3060Ti/harness -maxdepth 4 -iname "build_kit*" -printf '  %p\n' 2>/dev/null | head

echo
echo "=== merge_kit_measures: назначение и аргументы ==="
head -30 "$S/merge_kit_measures_2026-11-11.py" 2>/dev/null | sed 's/^/  /'

echo
echo "=== как гонялись паритет-тесты (ищем сохранённые вызовы в логах) ==="
grep -l "ctest\|parity" /c/Projects/Strata-3060Ti/dist/*.log /c/Projects/Strata-3060Ti/dist/**/*.log 2>/dev/null | head -5 | sed 's/^/  /'
grep -h "ctest" "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/"*.log 2>/dev/null | tail -8 | sed 's/^/  /'

echo
echo "=== тесты в build-kit: есть ли CTest-файлы ==="
echo "  CTestTestfile: $(find "$L/build-kit" -maxdepth 2 -name 'CTestTestfile.cmake' 2>/dev/null | wc -l)"
ls "$L/build-kit/bin" 2>/dev/null | grep -ci "test" | sed 's/^/  файлов test в bin: /'
ls "$L/build-kit/bin" 2>/dev/null | grep -i "upload\|parity" | head -10 | sed 's/^/    /'
