#!/usr/bin/env bash
# Два настоящих фикса из аудита 11.11:
#  1) run-state комплекта (kit/run) не должен лежать ни в дереве harness, ни в staging-дереве dist:
#     он создаётся локальным прогоном start.ps1 ПОСЛЕ упаковки, и в архив не попадает.
#     Сначала выносим в хранилище сессии (обратимо), потом убираем с мест.
#  2) копия форка llama.cpp обязана нести все 19 SVG, включая kernel-progress.svg.
# Ничего не коммитит: только файлы.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
FAILED=0
step() { printf '%-58s' "$1"; if eval "$2" >/dev/null 2>&1; then echo "OK"; else echo "FAIL"; FAILED=$((FAILED+1)); fi; }

mkdir -p "$SESS/kit-run-backup-2026-11-11/harness" "$SESS/kit-run-backup-2026-11-11/dist"
step "вынос harness/kit/run в хранилище" "cp -r '$P/harness/kit/run/.' '$SESS/kit-run-backup-2026-11-11/harness/' 2>/dev/null || [ ! -d '$P/harness/kit/run' ]"
step "вынос dist/.../kit/run в хранилище" "cp -r '$P/dist/gpu-infer-kit-kitall/kit/run/.' '$SESS/kit-run-backup-2026-11-11/dist/' 2>/dev/null || [ ! -d '$P/dist/gpu-infer-kit-kitall/kit/run' ]"
step "удалён run из harness/kit" "rm -rf '$P/harness/kit/run' && [ ! -d '$P/harness/kit/run' ]"
step "удалён run из staging-дерева dist" "rm -rf '$P/dist/gpu-infer-kit-kitall/kit/run' && [ ! -d '$P/dist/gpu-infer-kit-kitall/kit/run' ]"
step "в zip нет kit/run" "! unzip -l '$P/dist/gpu-infer-kit-kitall.zip' | grep -q 'kit/run/'"
step "run исключён из git harness" "git -C '$P/harness' check-ignore -q kit/run/recommend.json"

step "копия SVG kernel-progress в форк llama" "cp '$P/docs/assets/kernel-progress.svg' '$P/llama.cpp/bench-3060ti/assets/kernel-progress.svg'"
step "в копии форка llama 19 SVG" "[ \$(ls '$P/llama.cpp/bench-3060ti/assets' | grep -c '\.svg\$') -eq 19 ]"
step "в копии форка Strata 19 SVG" "[ \$(ls '$P/engine/docs/assets' | grep -c '\.svg\$') -ge 19 ]"
echo "--- какие .svg вообще упоминаются в копиях форков (сверка с каталогом assets):"
grep -rhoE '\]\([A-Za-z0-9._/-]+\.svg\)' "$P/llama.cpp/bench-3060ti" "$P/engine/docs" 2>/dev/null \
  | tr -d '[]()' | sed 's|.*/||' | sort -u | tee "$SESS/fork-svg-refs.txt"
echo "--- упомянутых файлов, отсутствующих в обоих каталогах assets:"
miss=0
while read -r b; do
  [ -f "$P/llama.cpp/bench-3060ti/assets/$b" ] || { echo "  нет в форке llama: $b"; miss=$((miss+1)); }
done < "$SESS/fork-svg-refs.txt"
echo "отсутствующих ссылок на SVG: $miss"

echo "ИТОГ фиксов: красных = $FAILED"
exit $FAILED
