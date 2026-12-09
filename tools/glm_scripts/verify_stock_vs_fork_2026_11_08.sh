#!/bin/bash
# Закрытие {{verify}} и {{command}} в отчёте stock-vs-fork: точные subjects стоковых сборок,
# состав bats-скриптов и фактические длины ответов из первичников.
set -u
echo "===== стоковая Strata ====="
(cd C:/Projects/Strata-3060Ti/engine-stock && git log -1 --format="%H%n%s" && git status -sb | head -1)
echo "--- есть ли в стоке флаги, которых нет у нас ---"
for f in --kv-type --vram-reserve-mib; do
  n=$(grep -rn -- "$f" C:/Projects/Strata-3060Ti/engine-stock --include=*.c --include=*.h --include=*.cpp 2>/dev/null | wc -l)
  echo "$f в стоке: $n совпадений"
done
echo "===== стоковая llama.cpp ====="
(cd C:/Projects/Strata-3060Ti/llama-3cf && git log -1 --format="%H%n%s")
echo "===== base форка Strata ====="
(cd C:/Projects/Strata-3060Ti/engine && git log -1 --format="%H %s" main 2>/dev/null; git merge-base --is-ancestor 146df3c4 HEAD && echo "146df3c4 является предком HEAD форка: да" || echo "146df3c4 НЕ предок HEAD форка")
echo "===== bats: стоковые прогоны ====="
for b in "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/run-stock-strata.bat" \
         "C:/Projects/Strata-3060Ti/harness/scripts/run-stock-strata-iq4xs.bat" \
         "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/run-stock-llama-cpu.bat" \
         "C:/Projects/Strata-3060Ti/harness/scripts/run-stock-llama-gpu.bat" \
         "C:/Projects/Strata-3060Ti/harness/scripts/run-fork-llama-stockflags.bat"; do
  echo "--- $b"
  if [ -f "$b" ]; then grep -Ei "python|MAXT|N_PREDICT|set |PORT|CTX|UB|ncmoe|n-cpu-moe" "$b" | sed 's/^/    /' | head -18
  else echo "    НЕТ ФАЙЛА"; fi
done
