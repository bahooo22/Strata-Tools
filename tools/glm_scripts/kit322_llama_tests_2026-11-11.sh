#!/usr/bin/env bash
# Из какого дерева лог тестов сборки и как запускается тест upload-stream на llama. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
L='C:/Projects/Strata-3060Ti/llama-kit'

echo "=== build-kit-tests.log: дерево и итог ==="
head -3 "$G/build-kit-tests.log" 2>/dev/null | sed 's/^/  /'
grep -n "LLAMA_BUILD_TESTS\|STRATA_BUILD_TESTS\|Source dir\|Binary dir\|Generator" "$G/build-kit-tests.log" 2>/dev/null | head -8 | sed 's/^/  /'
echo "  строк лога: $(wc -l < "$G/build-kit-tests.log" 2>/dev/null)"
tail -4 "$G/build-kit-tests.log" 2>/dev/null | sed 's/^/  /'

echo
echo "=== тесты в llama-kit: файл upload-stream ==="
ls -1 "$L/tests" 2>/dev/null | grep -i "upload\|stream" | sed 's/^/  /'
grep -rn "GGML_CUDA_UPLOAD\|upload_stream\|upload-stream" "$L/tests/CMakeLists.txt" 2>/dev/null | head -8 | sed 's/^/  /'

echo
echo "=== какие цели-тесты объявлены в tests/CMakeLists.txt ==="
grep -n "^llama_build_and_test\|^set_tests_properties\|add_test" "$L/tests/CMakeLists.txt" 2>/dev/null | head -25 | sed 's/^/  /'

echo
echo "=== есть ли в build-kit цели тестов (configured with tests OFF) ==="
grep -n "LLAMA_BUILD_TESTS\|BUILD_TESTING" "$L/build-kit/CMakeCache.txt" 2>/dev/null | head -5 | sed 's/^/  /'
grep -n "LLAMA_BUILD_TESTS\|BUILD_TESTING" "$L/build-kit-portable/CMakeCache.txt" 2>/dev/null | head -5 | sed 's/^/  /'

echo
echo "=== pack_kit.ps1: параметры и что копирует ==="
grep -n "param\|\[switch\]\|Copy-Item\|llama-kit\|build-kit\|-Out\|-Zip" /c/Projects/Strata-3060Ti/harness/scripts/pack_kit.ps1 | head -30 | sed 's/^/  /'
