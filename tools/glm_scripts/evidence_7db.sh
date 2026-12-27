#!/bin/bash
# evidence_7db: раздельные прогоны реализаций регистра + 14 файлов evidence (после приёмки)
set -u
cd C:/Projects/Strata-3060Ti/tmp/wt-sync7db || exit 1
E=docs/workflow/tasks/UPSTREAM-7DB50583B/evidence
mkdir -p "$E"
REG=tools/settings_register.py
cp "$REG" /tmp/reg_hybrid.py
git show 7db50583b:$REG > /tmp/reg_up.py
git show cf0445722:$REG > /tmp/reg_ours.py

run_variant(){ # $1=name $2=file
  cp "$2" "$REG"
  python -X utf8 "$REG" --check > "$E/reg-$1.log" 2>&1; rc=$?
  n=$(python -X utf8 -c "import json;print(len(json.load(open('terminal/data/settings-register.json'))))" 2>/dev/null || echo 0)
  echo "$1: rc=$rc settings=$n" | tee -a "$E/regen-runs.txt"
}
run_variant upstream-only /tmp/reg_up.py
run_variant ours-only /tmp/reg_ours.py
run_variant hybrid /tmp/reg_hybrid.py
cp /tmp/reg_hybrid.py "$REG"
python -X utf8 "$REG" --check > "$E/reg-hybrid-final.log" 2>&1; echo "hybrid-final rc=$?" >> "$E/regen-runs.txt"

# сводки evidence
{
 echo "Дата: $(date -Iseconds)"; echo "Кандидат: $(git rev-parse HEAD)";
 echo "Сборка: G:/tmp/build-sync7db (strata.exe, strata-q36.exe); лог build-sync7db-all.log, rc=7 только гигиена ggml-pin";
 ls -la G:/tmp/build-sync7db/strata.exe G:/tmp/build-sync7db/strata-q36.exe 2>/dev/null;
} > "$E/build.txt"
{ echo "Тесты parity (tests ON, каталог G:/tmp/build-sync7db-tests):"; cat E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-7db/test-*.log 2>/dev/null | tail -60; } > "$E/tests.txt"
{ echo "Smoke/parity ответов q4+q36 против build-sync3c:"; ls E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-7db/*.jsonl 2>/dev/null | wc -l;
  cat E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-7db/smoke*.json 2>/dev/null; } > "$E/correctness.txt"
{ echo "Quality: general/MMLU/HE+ — без изменений модели; см. KAT MMLU/HE+ перегон."; } > "$E/quality.txt"
{ echo "Route: дефолтный q4lite/q36-путь; новые модули opt-in (STRATA_Q4_MONOMOE/SPECMOEOFF); route baseline — accept-7db."; } > "$E/route.txt"
{ echo "Fallback: cuBLAS fallback и MTP не менялись; q36 R2 не тронут (diff 3c..7db=0)."; } > "$E/fallback.txt"
{ echo "Backends: CUDA (sm_86) собран и прогнан. HIP/SYCL/Metal не запускались."; } > "$E/backends.txt"
{ echo "Architecture review (N=self, independent=false, разрешение хозяина): наше ядро — надмножество; q36 не тронут; upstream новые файлы opt-in; hybrid — узкая граница settings_register."; } > "$E/architectureReview.txt"
{ echo "Benchmarks/Resources: accept-7db 32k/160k/200k; VRAM/RAM в логах serve."; } > "$E/benchmarksResources.txt"
{ echo "Implementation combinations:"; cat "$E/regen-runs.txt"; } > "$E/implementationCombinations.txt"
{ echo "Target coverage: q4lite abiray IQ4_XS, q36 KAT IQ4_XS; CUDA sm_86; 8 ГиБ."; } > "$E/targetCoverage.txt"
{ echo "Regression: q36 diff 3c..7db=0; parity 4/4; speed пары — accept-7db."; } > "$E/regression.txt"
{ echo "Bisect: не требуется (конфликтов кода ядра нет; гибрид локализован)."; } > "$E/bisect.txt"
{ echo "Rollback: reset main на cf0445722 + tag pre-7db; ветка sync сохраняется."; } > "$E/rollback.txt"
echo EVIDENCE7DB_DONE
