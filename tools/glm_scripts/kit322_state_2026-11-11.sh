#!/usr/bin/env bash
# Состояние цепочки #322 (синк llama kit-all + пересборка комплекта): ветки, страховки,
# отставание от апстрима, собранные артефакты, размер комплекта. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'
E='C:/Projects/Strata-3060Ti/engine'
echo "=== llama-kit: ветки ==="
git -C "$L" branch -vv --list | sed 's/^/  /'
echo "=== страховочные ссылки ==="
git -C "$L" for-each-ref --format='  %(refname) %(objectname:short) %(contents:subject)' | grep -i backup | head
echo "=== положение против апстрима ==="
git -C "$L" fetch origin --quiet 2>/dev/null || echo "  fetch не удался (офлайн?)"
echo "  впереди origin/master:  $(git -C "$L" rev-list --count origin/master..HEAD)"
echo "  позади  origin/master:  $(git -C "$L" rev-list --count HEAD..origin/master)"
echo "  HEAD: $(git -C "$L" log -1 --format='%h %s')"
echo "=== грязь в рабочем дереве llama-kit ==="
git -C "$L" status --porcelain | head -20
echo "=== собранные бинарники ==="
find "$L" -maxdepth 3 -name "llama-server.exe" -printf '  %p  %s байт  %TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | head
find "$L" -maxdepth 3 -name "ggml-cuda.dll" -printf '  %p  %s байт  %TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | head
echo "=== ELF-доказательство архитектур (ggml-cuda.dll) ==="
for f in $(find "$L" -maxdepth 3 -name "ggml-cuda.dll" 2>/dev/null | head -2); do
  echo "  файл: $f"
  cuobjdump --list-elf "$f" 2>/dev/null | grep -o 'sm_[0-9]*[ab]*' | sort -u | tr '\n' ' '
  echo
done
echo "=== комплект dist ==="
# Комплект живёт в R/dist, а не в E/dist: раньше мера искала его в дереве движка и печатала
# «отсутствует» на существующем комплекте - ложный красный.
R='C:/Projects/Strata-3060Ti'
for D in "$R"/dist/gpu-infer-kit*; do
  [ -d "$D" ] || continue
  echo "  $D: файлов $(find "$D" -type f | wc -l)  размер $(du -sm "$D" | cut -f1) МиБ"
done
echo "=== zip-артефакты ==="
find "$R/dist" -maxdepth 1 -name "*.zip" -printf '  %p  %s байт  %TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | head
echo "=== аудит: обоснование пина и кто трогал наши файлы (для docs/upstream) ==="
# Диапазон переставлен 12.11 на нового носителя: c8b1899f9 влил origin/master 7bcbc04fb,
# поэтому мера считает 3d94ffe4..7bcbc04fb, а не прежний дневный 3d94ffe4..956591f45.
echo "  llama 3d94ffe4..7bcbc04fb, упоминания Q2_K в ggml/src+src:"
git -C "$L" log --oneline 3d94ffe4..7bcbc04fb -G 'Q2_K' -- ggml src | sed 's/^/    /'
for f in ggml/src/ggml-cuda/ggml-cuda.cu ggml/src/ggml-cuda/common.cuh src/llama-context.cpp tests/CMakeLists.txt; do
  echo "  llama $f: $(git -C "$L" rev-list --count 3d94ffe4..7bcbc04fb -- "$f") коммитов"
done
for f in src/prefill/mmq_kq_lib.cu src/prefill/moe_mmq.cu src/qwen35/q36_engine.cu; do
  echo "  Страта $f за f1ba0511..c1ff07f1: $(git -C "$E" rev-list --count f1ba0511..c1ff07f1 -- "$f") коммитов"
done
echo "=== ход сборок по .ninja_log (записей, последний end-мс) ==="
for d in "$L/build-kit" "$E/build-kit-cold"; do
  if [ -f "$d/.ninja_log" ]; then
    n=$(wc -l < "$d/.ninja_log")
    last=$(awk -F'\t' 'NR>1 && $2+0>e {e=$2+0} END {print e}' "$d/.ninja_log")
    echo "  $d: записей $n, последний end $last мс"
  else
    echo "  $d: .ninja_log нет"
  fi
done
echo "=== частичные замеры, которые надо слить ==="
ls -1 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session" 2>/dev/null | grep -i "kit\|merge\|measure" | head -20
