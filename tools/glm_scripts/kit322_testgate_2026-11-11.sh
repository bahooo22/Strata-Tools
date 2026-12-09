#!/usr/bin/env bash
# Гейт llama-части комплекта на собранном (синхронизированном) дереве: строим цель
# test-cuda-upload-stream в существующей сборке и гоняем её на настоящем GPU.
#
# Почему в том же build-kit, а не в отдельной дири: отдельная дира означала бы полную
# перекомпиляцию ggml-cuda для трёх архитектур (2656 с по замеру) ради одной линковки теста.
# Риск окупается доказательством: девять бинарников, которые уедут в комплект, сверяются
# sha256 до и после - если сборка их тронула, гейт не считается снятым с измеренного дерева.
#
# Честность меры: предыдущий прогон напечатал «гейт снят» при rc=127, потому что вердикт sha
# не зависел от шагов сборки. Теперь каждый шаг поднимает счётчик отказа, а вердикт печатается
# ТОЛЬКО при нулевом счётчике; иначе - «ПРОВЕРКА НЕ СОСТОЯЛАСЬ» и exit 2.
#
# Только сборка и запуск тестовой цели; поставка не меняется, кэш возвращается к OFF.
#
# Какое дерево. По умолчанию - build-kit-cold: именно его берёт упаковщик (-LlamaBuild в
# kit322_pack), и именно его байты лежат в свежей elf-мере. Снимать гейт с тёплого build-kit
# бессмысленно: он собран на прежней вершине, и зелёный результат ничего не говорил бы о том,
# что уезжает пользователю. Каталог передаётся первой позиционной строкой, если нужно снять
# гейт с другого дерева.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'
BD="${1:-$L/build-kit-cold}"
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
V='C:/Projects/Strata-3060Ti/engine/.venv/Scripts'
CMAKE="$V/cmake.exe"
CTEST="$V/ctest.exe"
# cl.exe без INCLUDE не находит stdbool.h: переменные MSVC поднимает только vcvars64.bat,
# и он не наследуется в bash - поэтому окружение вытаскивается прогоном cmd /c set и
# экспортируется, ровно как это делает build_kit.ps1:508-511.
VS='F:/Program Files/Microsoft Visual Studio/18/Professional'
VCVARS="$VS/VC/Auxiliary/Build/vcvars64.bat"
FILES="llama-server.exe llama-server-impl.dll ggml.dll ggml-base.dll ggml-cpu.dll ggml-cuda.dll llama.dll llama-common.dll mtmd.dll"
FAIL=0

[ -x "$CMAKE" ] && [ -x "$CTEST" ] || { echo "ОТКАЗ: cmake/ctest не найдены в $V"; exit 2; }
[ -f "$VCVARS" ] || { echo "ОТКАЗ: не найден $VCVARS"; exit 2; }
VCENV="$G/kit-llama-vcvars-env.txt"
# Вызов vcvars64.bat прямо из Git Bash битый: MSYS добавляет свои кавычки, и cmd получает
# вложенный литерал с кавычками вместо имени файла (rc=1, «не является внутренней командой»).
# Флаги MSYS_NO_PATHCONV и MSYS2_ARG_CONV_EXCL не помогают - работает только bat-обёртка на диске.
WRAP_WIN='C:\\Projects\\Strata-3060Ti\\tmp\\kit-llama-vcvars-wrap.bat'
mkdir -p 'C:/Projects/Strata-3060Ti/tmp'
printf '@echo off\r\ncall "%s" >nul 2>&1\r\nset\r\n' "$(tr '/' '\\' <<< "$VCVARS")" > "$(cygpath -u "$WRAP_WIN")"
cmd //c "$WRAP_WIN" > "$VCENV" 2>&1
rc=$?
if [ $rc -ne 0 ] || [ "$(grep -c '^INCLUDE=' "$VCENV")" -eq 0 ]; then
  echo "ОТКАЗ: vcvars64 через обёртку не дал окружение (rc=$rc, строк=$(grep -c . "$VCENV")) - проверка не состоится"
  exit 2
fi
for k in INCLUDE LIB LIBPATH; do
  v=$(grep -m1 "^$k=" "$VCENV" | cut -d= -f2-)
  [ -n "$v" ] || { echo "ОТКАЗ: vcvars64 не дал $k"; exit 2; }
  export "$k=$v"
done
VCPATH=$(grep -m1 '^PATH=' "$VCENV" | cut -d= -f2-)
# vcvars PATH НЕ заменяет bash PATH: в нём нет /usr/bin, и после замены исчезают grep/sed/sha256sum,
# а мера продолжает печатать «rc=0» на пустых подсчётах. Добавляем к уже имеющемуся.
export PATH="$V:$VCPATH:$PATH"
echo "=== инструменты: $("$CMAKE" --version | head -1) / $("$CTEST" --version | head -1) ==="
echo "=== среда MSVC: каталогов INCLUDE=$(printf %s "$INCLUDE" | tr ';' '\n' | grep -c .), cl=$(command -v cl.exe || echo нет) ==="

sha_list() {  # $1 = куда писать
  : > "$1"
  for f in $FILES; do
    if [ -f "$BD/bin/$f" ]; then
      printf '%s  %s\n' "$(sha256sum "$BD/bin/$f" | cut -d' ' -f1)" "$f" >> "$1"
    else
      printf 'НЕТ  %s\n' "$f" >> "$1"
    fi
  done
}

BEFORE="$G/kit-llama-bin-before-tests.txt"
AFTER="$G/kit-llama-bin-after-tests.txt"
sha_list "$BEFORE"
nb=$(grep -c . "$BEFORE"); nmiss=$(grep -c '^НЕТ' "$BEFORE")
echo "=== до: бинарников $nb, отсутствующих $nmiss ==="
if [ "$nmiss" -ne 0 ] || [ "$nb" -ne 9 ]; then
  echo "ОТКАЗ: поставляемых файлов не 9 - сверять нечего"; exit 2
fi

echo
echo "=== состояние GPU перед прогоном ==="
nvidia-smi --query-gpu=name,memory.used,memory.free --format=csv,noheader 2>&1 | sed 's/^/  /'

echo
echo "=== настройка: тесты ВКЛЮЧИТЬ, остальное из кэша ==="
"$CMAKE" -S "$L" -B "$BD" -DLLAMA_BUILD_TESTS=ON > "$G/llama-tests-configure.log" 2>&1
rc=$?
echo "  rc=$rc  (лог $(wc -c < "$G/llama-tests-configure.log") байт)"
if [ $rc -ne 0 ]; then FAIL=$((FAIL+1)); tail -15 "$G/llama-tests-configure.log" | sed 's/^/    /'; fi

echo
echo "=== тест, объявленный в сборке ==="
"$CTEST" --test-dir "$BD" -N -R '^test-cuda-upload-stream$' > "$G/llama-tests-namelist.log" 2>&1
rc=$?
echo "  rc=$rc  найденных тестов: $(grep -c 'Test #[0-9]*' "$G/llama-tests-namelist.log")"
grep 'Test #[0-9]*' "$G/llama-tests-namelist.log" | sed 's/^/    /'
if [ $rc -ne 0 ]; then FAIL=$((FAIL+1)); echo "    шага нет в CTestList"; fi

echo
echo "=== сборка цели теста ==="
"$CMAKE" --build "$BD" --target test-cuda-upload-stream -j 4 > "$G/llama-tests-build.log" 2>&1
rc=$?
echo "  rc=$rc  компиляций: $(grep -c '^\[[0-9]*/[0-9]*\] Building' "$G/llama-tests-build.log")  линковок: $(grep -c 'Linking' "$G/llama-tests-build.log")"
if [ $rc -ne 0 ]; then FAIL=$((FAIL+1)); tail -25 "$G/llama-tests-build.log" | sed 's/^/    /'; fi
EXE=$(find "$BD/bin" -maxdepth 2 -name 'test-cuda-upload-stream.exe' -printf '%p (%s байт)\n' 2>/dev/null | tr '\n' ' ')
echo "  exe на диске: ${EXE-нет}"
[ -n "$EXE" ] || { echo "    ОТКАЗ: исполняемый файл теста не появился на диске - прогон не состоится"; FAIL=$((FAIL+1)); }

echo
echo "=== запуск теста через ctest (настоящий GPU) ==="
"$CTEST" --test-dir "$BD" -R '^test-cuda-upload-stream$' --output-on-failure > "$G/llama-test-upload-stream.log" 2>&1
rc=$?
echo "  rc=$rc"
tail -20 "$G/llama-test-upload-stream.log" | sed 's/^/    /'
if [ $rc -ne 0 ]; then FAIL=$((FAIL+1)); fi
grep -q 'SKIP: no GPU' "$G/llama-test-upload-stream.log" && { echo "    ОТКАЗ: тест пропустил GPU - прогон не считается"; FAIL=$((FAIL+1)); }

echo
echo "=== возврат кэша к измеренному состоянию (тесты OFF) ==="
"$CMAKE" -S "$L" -B "$BD" -DLLAMA_BUILD_TESTS=OFF > "$G/llama-tests-configure-off.log" 2>&1
rc=$?
echo "  rc=$rc"
if [ $rc -ne 0 ]; then FAIL=$((FAIL+1)); tail -15 "$G/llama-tests-configure-off.log" | sed 's/^/    /'; fi

echo
echo "=== после: сверка sha256 поставляемых бинарников ==="
sha_list "$AFTER"
if [ "$FAIL" -ne 0 ]; then
  echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: шагов с отказом = $FAIL - вердикт по sha не печатается"
  exit 2
fi
if diff -q "$BEFORE" "$AFTER" > /dev/null; then
  echo "  бинарники комплекта НЕ изменились ($(wc -l < "$AFTER") из 9 совпали)"
else
  echo "  ВНИМАНИЕ: сборка тестов тронула поставляемые бинарники:"
  diff "$BEFORE" "$AFTER" | sed 's/^/    /'
  echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: поставка отличается от измеренного дерева"
  exit 2
fi
echo "=== ГЕЙТ СНЯТ: отказов 0, поставка байт-в-байт прежняя ==="
exit 0
