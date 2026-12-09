#!/usr/bin/env bash
# Диагностика 12 красных строк audit_plan_warm_haven_2026-11-11.sh: по каждой — первичник,
# а не догадка. Ничего не меняет, только читает. Вывод — один файл, чтобы можно было сверять.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
P='C:/Projects/Strata-3060Ti'
L='C:/Projects/Strata-3060Ti/llama.cpp'
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
DIST="$P/dist/gpu-infer-kit-kitall"
KIT="$P/harness/kit"
OUT="$SESS/diag-audit-2026-11-11.txt"
: > "$OUT"
sec() { printf '\n########## %s\n' "$1" | tee -a "$OUT"; }

sec "1. check_doc_links: какой вход она требует"
python -X utf8 "$S/check_doc_links_2026-11-11.py" --help 2>&1 | tee -a "$OUT"

sec "2. pr-status-now.json: форма"
wc -c "$SESS/pr-status-now.json" | tee -a "$OUT"
python -X utf8 - "$SESS/pr-status-now.json" <<'PY' 2>&1 | tee -a "$OUT"
import json, sys
d = json.load(open(sys.argv[1], encoding='utf-8'))
print('верхний тип:', type(d).__name__)
if isinstance(d, dict):
    for k, v in list(d.items())[:8]:
        print(' ключ', k, '->', type(v).__name__, (len(v) if isinstance(v, (list, dict)) else str(v)[:60]))
    vals = [v for v in d.values() if isinstance(v, list)]
    if vals:
        print('пример элемента списка:', json.dumps(vals[0][0], ensure_ascii=False)[:220] if vals[0] else 'пусто')
elif isinstance(d, list):
    print('длина:', len(d))
    print('пример:', json.dumps(d[0], ensure_ascii=False)[:220] if d else 'пусто')
PY

sec "3. kit-all: какие go-наборы не влиты и чем подтверждены"
for br in fa-mma q4k-down-experts q36-oom-diagnostics pr-serve-oom-mib gdn-step0 all-build-2026-11-09; do
  if git -C "$P/engine" rev-parse --verify -q "$br" >/dev/null; then
    if git -C "$P/engine" merge-base --is-ancestor "$br" kit-all; then
      printf '  %-24s влит в kit-all (%s)\n' "$br" "$(git -C "$P/engine" rev-parse --short "$br")" | tee -a "$OUT"
    else
      printf '  %-24s НЕ влит;tip=%s; коммитов вне kit-all: %s\n' "$br" \
        "$(git -C "$P/engine" rev-parse --short "$br")" \
        "$(git -C "$P/engine" rev-list --count kit-all.."$br")" | tee -a "$OUT"
      git -C "$P/engine" log --oneline "kit-all..$br" | head -5 | tee -a "$OUT"
      printf '    патч-ид совпадения (git cherry): %s\n' "$(git -C "$P/engine" cherry kit-all "$br" | awk '{c[$1]++} END{for (k in c) printf "%s=%d ", k, c[k]}')" | tee -a "$OUT"
    fi
  else
    printf '  %-24s ветки нет в репозитории\n' "$br" | tee -a "$OUT"
  fi
done

sec "4. cuobjdump: где бинарник и что внутри"
ls -la "$DIST/bin" 2>&1 | head -20 | tee -a "$OUT"
CU=$(ls F:/CUDA/*/bin/cuobjdump.exe 2>/dev/null | head -1)
[ -n "$CU" ] || CU=$(command -v cuobjdump.exe || true)
printf 'cuobjdump=%s\n' "${CU:-НЕ НАЙДЕН}" | tee -a "$OUT"
if [ -n "$CU" ] && [ -f "$DIST/bin/strata-q36.exe" ]; then
  "$CU" --list-elf "$DIST/bin/strata-q36.exe" 2>&1 | grep -o 'sm_[0-9a-z]*' | sort | uniq -c | tee -a "$OUT"
  printf '--- ggml-cuda.dll ---\n' | tee -a "$OUT"
  "$CU" --list-elf "$DIST/bin/ggml-cuda.dll" 2>&1 | grep -o 'sm_[0-9a-z]*' | sort | uniq -c | tee -a "$OUT"
fi

sec "5. переносимость комплекта: ГДЕ именно пути стенда"
grep -rIa -n -e "D:\\\\" -e "F:\\\\" -e "C:\\\\Users" "$DIST" 2>/dev/null | cut -c1-200 | tee -a "$OUT" | wc -l | tee -a "$OUT"

sec "6. SVG: какой отсутствует в копии форка llama"
comm -23 <(ls "$P/docs/assets" | grep '\.svg$' | sort) <(ls "$L/../bench-3060ti/assets" 2>/dev/null | grep '\.svg$' | sort) | tee -a "$OUT"
printf 'путь копии llama: ' | tee -a "$OUT"
ls -d "$L/../bench-3060ti/assets" "$L/bench-3060ti/assets" 2>&1 | tee -a "$OUT"

sec "7. таблицы в EN-зеркалах: полный вывод --verify"
for f in 2026-11-11-full-measurement-report 2026-11-11-strata-fork-report; do
  printf '===== %s.md =====\n' "$f" | tee -a "$OUT"
  python -X utf8 "$S/report_tables_2026-11-11.py" --verify "$P/docs/reports/$f.md" 2>&1 | head -25 | tee -a "$OUT"
done
printf '===== признак языковой ветки в генераторе =====\n' | tee -a "$OUT"
grep -n "lang\|ru\b\|EN\b" "$S/report_tables_2026-11-11.py" | grep -i "lang" | head -20 | tee -a "$OUT"

sec "8. апстрим llama: база аудита против текущего origin/master"
grep -n -m4 -e "3d94ffe" -e "база" -e "origin/master" "$P/docs/upstream/2026-11-11-sync-audit.md" | tee -a "$OUT"
b=$(git -C "$L" rev-parse --short origin/master)
printf 'origin/master=%s\n' "$b" | tee -a "$OUT"
printf 'kit-all..origin/master = %s комм.\n' "$(git -C "$L" rev-list --count kit-all..origin/master)" | tee -a "$OUT"
git -C "$L" log --oneline -14 kit-all..origin/master | tee -a "$OUT"

sec "ИТОГ: файл"
printf '%s\n' "$OUT" | tee -a "$OUT"
