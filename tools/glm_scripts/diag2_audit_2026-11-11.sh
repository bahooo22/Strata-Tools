#!/usr/bin/env bash
# Второй заход: только то, что выглядит как настоящий дефект, а не как ошибка меры.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
P='C:/Projects/Strata-3060Ti'
L='C:/Projects/Strata-3060Ti/llama.cpp'
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
OUT="$SESS/diag2-audit-2026-11-11.txt"
: > "$OUT"
sec() { printf '\n########## %s\n' "$1" | tee -a "$OUT"; }

sec "B. SVG: недостающий в копии форка llama (правильный путь)"
comm -23 <(ls "$P/docs/assets" | grep '\.svg$' | sort) \
         <(ls "$L/bench-3060ti/assets" | grep '\.svg$' | sort) | tee -a "$OUT"
printf 'в docs/assets=%s, в копии форка=%s\n' \
  "$(ls "$P/docs/assets" | grep -c '\.svg$')" "$(ls "$L/bench-3060ti/assets" | grep -c '\.svg$')" | tee -a "$OUT"

sec "C. gdn-step0: какие 4 коммита реально не в kit-all (по patch-id)"
git -C "$P/engine" cherry kit-all gdn-step0 | tee -a "$OUT"
printf -- '--- содержимое не покрытых ---\n' | tee -a "$OUT"
for c in $(git -C "$P/engine" cherry kit-all gdn-step0 | awk '$1=="+"{print $2}'); do
  git -C "$P/engine" show --stat --format='### %h %s (%ad)' --date=short "$c" | head -12 | tee -a "$OUT"
done
printf -- '--- вердикт по GDN в документации ---\n' | tee -a "$OUT"
grep -rn -i -m3 -e "GDN" "$P/docs/research" "$P/docs/measurements" 2>/dev/null | grep -i -e "no-go" -e "отклон" -e "RG=16" -e "вернул" | head -10 | tee -a "$OUT"

sec "C2. q36-oom-diagnostics: подтверждение, что содержание покрыто"
git -C "$P/engine" cherry kit-all q36-oom-diagnostics | awk '{print $1}' | sort | uniq -c | tee -a "$OUT"
printf 'маркеры диагностики OOM в дереве kit-all:\n' | tee -a "$OUT"
git -C "$P/engine" grep -l -e "start_failure_hint" -e "vram_free_mib" kit-all -- '*.c' '*.cpp' '*.h' '*.py' 2>/dev/null | head -8 | tee -a "$OUT"

sec "D. EN-зеркала: verify с --lang en"
for f in 2026-11-11-full-measurement-report 2026-11-11-strata-fork-report 2026-11-11-llama-fork-report; do
  printf '===== %s.md --lang en =====\n' "$f" | tee -a "$OUT"
  python -X utf8 "$S/report_tables_2026-11-11.py" --verify "$P/docs/reports/$f.md" --lang en 2>&1 | tail -6 | tee -a "$OUT"
done

sec "E. RU-файлы: что именно не сходится (полный список блоков)"
for f in 2026-11-11-strata-fork-report.ru 2026-11-11-llama-fork-report.ru; do
  printf '===== %s.md --lang ru =====\n' "$f" | tee -a "$OUT"
  python -X utf8 "$S/report_tables_2026-11-11.py" --verify "$P/docs/reports/$f.md" --lang ru 2>&1 | grep -e РАСХОЖДЕНИЕ -e "ожидалось" -e "рядов" | head -20 | tee -a "$OUT"
done

sec "F. recommend.json в комплекте: откуда взялся путь стенда"
grep -n -e '"file"' -e "D:" -e "gguf" "$P/dist/gpu-infer-kit-kitall/kit/run/recommend.json" | head -12 | tee -a "$OUT"
printf -- '--- есть ли тот же путь в исходнике harness/kit ---\n' | tee -a "$OUT"
grep -rn "D:\\\\" "$P/harness/kit" 2>/dev/null | head -10 | tee -a "$OUT"
printf -- '--- кто пишет run/recommend.json ---\n' | tee -a "$OUT"
grep -rn -e "recommend.json" -e "run/config.json" "$P/harness/kit"/*.py "$P/harness/kit"/*.ps1 2>/dev/null | head -10 | tee -a "$OUT"

sec "G. апстрим llama: честная мера свежести аудита"
printf 'база аудита=3d94ffe4, теперь origin/master=%s\n' "$(git -C "$L" rev-parse --short origin/master)" | tee -a "$OUT"
printf '3d94ffe4..origin/master = %s комм. (в аудите записано 46)\n' \
  "$(git -C "$L" rev-list --count 3d94ffe4..origin/master 2>/dev/null || echo НЕТ_ОБЪЕКТА)" | tee -a "$OUT"
printf 'наша база ветки PR: %s\n' "$(git -C "$L" merge-base --is-ancestor 3d94ffe4 origin/master && echo '3d94ffe4 предок origin/master' || echo 'нет')" | tee -a "$OUT"

sec "H. Страта: хеш аудита против текущего origin/main"
grep -n -m3 -e "dbb2d168" -e "origin/main" "$P/docs/upstream/2026-11-11-sync-audit.md" | tee -a "$OUT"
printf 'origin/main=%s; main..origin/main=%s\n' \
  "$(git -C "$P/engine" rev-parse --short origin/main)" \
  "$(git -C "$P/engine" rev-list --count main..origin/main)" | tee -a "$OUT"
