#!/usr/bin/env bash
# Инвентарь для pre-flight CI-пути: чем CI задаёт -Cuda, жив ли уже распакованный
# redist-тулчейн на стенде, и какие реальные компиляторы записаны в существующих
# build-kit кэшах. Ничего не собирает и не удаляет - только печатает.
set -u
ROOT='/c/Projects/Strata-3060Ti'
CI="$ROOT/engine/packaging/kit/ci"

say() { printf '%s\n' "$*"; }
need() { [ -e "$1" ] && say "  есть   $1" || say "  НЕТ    $1"; }

say '=== 1. CI-скрипты: размер и наличие ==='
n=0
for f in build_kit.ps1 pack_kit.ps1 install_cuda_redist.ps1 patch_markers.py kit_dll_deps.py verify_zip.sh; do
    p="$CI/$f"
    if [ -f "$p" ]; then
        say "  $(wc -l < "$p" | tr -d ' ') строк  $f"
        n=$((n+1))
    else
        say "  ОТСУТСТВУЕТ  $f"
    fi
done
say "  файлов: $n/6"
[ $n -eq 6 ] || { say 'ОТКАЗ: не хватает CI-скриптов - инвентарь не состоялся'; exit 2; }

say
say '=== 2. Как install_cuda_redist.ps1 объявляет параметры и находит nvcc ==='
grep -n -E '^\s*\[.*\]\s*\$|^param|nvcc\.exe|CUDA_ROOT|-Root|redist|Invoke-WebRequest|Get-FileHash' \
    "$CI/install_cuda_redist.ps1" 2>/dev/null | head -40

say
say '=== 3. Как build_kit.ps1 потребляет -Cuda ==='
grep -n -E '\$Cuda|nvcc|cuda_bin|CudaBin|CUDA_HOME|PATH' "$CI/build_kit.ps1" 2>/dev/null | head -40

say
say '=== 4. Компиляторы, записанные в существующих CI/стендовых кэшах ==='
for c in "$ROOT/engine/build-kit/CMakeCache.txt" \
         "$ROOT/llama-kit/build-kit/CMakeCache.txt" \
         "$ROOT/engine/llama.cpp/build-kit/CMakeCache.txt"; do
    if [ -f "$c" ]; then
        say "-- $c"
        grep -E 'CMAKE_CUDA_COMPILER:|CMAKE_HOME_DIRECTORY:|CMAKE_CUDA_ARCHITECTURES:' "$c" | head -6
    else
        say "-- НЕТ $c"
    fi
done

say
say '=== 5. Уже распакованные CUDA-корни, пригодные как -Cuda ==='
found=0
for d in /c/Projects/Strata-3060Ti/cuda* /e/tmp/cuda* /c/tmp/cuda* "/c/Program Files/NVIDIA GPU Computing Toolkit/CUDA"*; do
    [ -d "$d" ] || continue
    found=$((found+1))
    nv=$(ls "$d"/bin/nvcc.exe 2>/dev/null | head -1)
    say "  каталог $d  (nvcc: ${nv:-не найден})"
    ls -d "$d"/*/ 2>/dev/null | head -8 | sed 's/^/      /'
done
[ $found -gt 0 ] || say '  ни одного распакованного CUDA-корня не найдено'

say
say '=== 6. Что стоит за PATH-ном "nvcc" и чем собран комплект на стенде ==='
command -v nvcc.exe 2>/dev/null || say '  nvcc не в PATH'
ls -1 "$ROOT/engine/build-kit/"*.exe 2>/dev/null | sed 's/^/  engine: /'
ls -1 "$ROOT/llama-kit/build-kit/bin/"*.dll 2>/dev/null | head -6 | sed 's/^/  llama:  /'

say
say 'ИТОГ: инвентарь напечатан'
exit 0
