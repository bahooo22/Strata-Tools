#!/usr/bin/env bash
# Живой прогон install_cuda_redist.ps1 на стенде: собирает тулчейн 13.3.1 из redist-архивов
# в scratch на C: (не в стендовый F:\CUDA), чтобы повторить ровно тот путь, которым пойдёт CI.
#
# Зачем это нужно именно сейчас: мерой 47914 Б против прежнего порога доказано, что шаг
# "Тулчейн CUDA" падал ДО первого скачивания, но скачивание и распаковка ни разу не выполнялись
# целиком (мерного отчёта cuda-redist-measure.json нет нигде на диске). 474 MiB архивов,
# сверка sha256 и "подъём" DLL из bin/x64 остаются непроверенными.
#
# Диск: C: (43 GiB свободно на момент замера 12.11), E: имеет 18 GiB - не годится.
# Выход: rc скрипта красиста + список обязательных файлов + версии nvcc/cuobjdump.
set -u

ROOT="${1:-C:\\tmp\\kit-ci-dry\\cuda}"
CACHE="${2:-C:\\tmp\\kit-ci-dry\\dl}"
PS1="C:\\Projects\\Strata-3060Ti\\engine\\packaging\\kit\\ci\\install_cuda_redist.ps1"
LOG="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session/redist-live-run.log"

mkdir -p /c/tmp/kit-ci-dry/dl
mkdir -p "/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"

if command -v pwsh >/dev/null 2>&1; then
  SHELL_BIN="$(command -v pwsh)"; SHELL_NAME="pwsh"
elif command -v powershell >/dev/null 2>&1; then
  SHELL_BIN="$(command -v powershell)"; SHELL_NAME="powershell"
else
  echo "ОТКАЗ: ни pwsh, ни powershell не найдены - прогон состояться не мог"; exit 2
fi
echo "интерпретатор: $SHELL_NAME -> $SHELL_BIN"
"$SHELL_BIN" -NoProfile -Command '$PSVersionTable.PSVersion.ToString()' 2>&1 | head -3

echo "--- свободное место до прогона ---"
powershell.exe -NoProfile -Command "Get-PSDrive -Name C | ForEach-Object { 'C: free {0:N1} GiB' -f (\$_.Free/1GB) }" 2>&1 | tail -2

# Root пересоздаётся с нуля: прошлый прогон оставил дерево с bin/bin, и в нём проверки
# «слоя нет» были бы зелёными за счёт прежних файлов. Сносим ТОЛЬКО scratch под C:\tmp\kit-ci-dry.
case "$ROOT" in
  C:\\tmp\\kit-ci-dry\\*)
    if [ -d "/c/tmp/kit-ci-dry/cuda" ]; then
      echo "--- снос прежнего scratch-тулчейна $ROOT ---"
      rm -rf "/c/tmp/kit-ci-dry/cuda" && echo "снято"
    fi
    ;;
  *)
    echo "ОТКАЗ: -Root '$ROOT' вне C:\\tmp\\kit-ci-dry - чужой тулчейн сносить нельзя"; exit 2
    ;;
esac

echo "--- прогон красиста (474 MiB архивов, кэш уже скачан) ---"
"$SHELL_BIN" -NoProfile -ExecutionPolicy Bypass -File "$PS1" -Root "$ROOT" -CacheDir "$CACHE" 2>&1 |
  tee "$LOG"
rc=${PIPESTATUS[0]}
echo "rc красиста = $rc"

echo "--- обязательные файлы тулчейна ---"
for f in bin/nvcc.exe bin/cuobjdump.exe nvvm/libdevice/libdevice.10.bc include/cuda_runtime.h \
         bin/cublas64_13.dll bin/cublasLt64_13.dll bin/x64/cublas64_13.dll; do
  p="/c/tmp/kit-ci-dry/cuda/$f"
  if [ -f "$p" ]; then
    printf 'есть  %-40s %10d Б\n' "$f" "$(stat -c %s "$p")"
  else
    printf 'НЕТ   %s\n' "$f"
  fi
done

echo "--- мерка на ложную вложенность (живой дефект 12.11: бин внутри бина) ---"
DUP=$(find /c/tmp/kit-ci-dry/cuda -type d \( -name bin -path '*/bin/bin' -o -name include -path '*/include/include' -o -name lib -path '*/lib/lib' \) 2>/dev/null)
if [ -n "$DUP" ]; then
  echo "ПРОВАЛ: нашёлся вложенный слой:"; echo "$DUP"
else
  echo "ok: каталогов bin/bin, include/include, lib/lib нет"
fi
echo "файлов в тулчейне: $(find /c/tmp/kit-ci-dry/cuda -type f 2>/dev/null | wc -l)"

echo "--- версии компилятора и proof-утилиты ---"
[ -f "/c/tmp/kit-ci-dry/cuda/bin/nvcc.exe" ] && "/c/tmp/kit-ci-dry/cuda/bin/nvcc.exe" --version 2>&1 | tail -2
[ -f "/c/tmp/kit-ci-dry/cuda/bin/cuobjdump.exe" ] && "/c/tmp/kit-ci-dry/cuda/bin/cuobjdump.exe" --version 2>&1 | tail -2

echo "--- мерный отчёт красиста ---"
if [ -f /c/tmp/kit-ci-dry/cuda/cuda-redist-measure.json ]; then
  wc -c < /c/tmp/kit-ci-dry/cuda/cuda-redist-measure.json
  grep -o '"result"[^,]*' /c/tmp/kit-ci-dry/cuda/cuda-redist-measure.json | head -2
else
  echo "НЕТ cuda-redist-measure.json"
fi
echo "--- место после прогона ---"
du -sk /c/tmp/kit-ci-dry/cuda 2>/dev/null | awk '{printf "тулчейн: %.2f GiB\n", $1/1048576}'
du -sk /c/tmp/kit-ci-dry/dl 2>/dev/null | awk '{printf "кэш архивов: %.2f GiB\n", $1/1048576}'
echo "итог: rc=$rc"
exit "$rc"
