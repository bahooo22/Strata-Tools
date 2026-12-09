#!/usr/bin/env bash
# Свод всех мерок готовности §2.5 одним прогоном (задача 306).
# Ничего не решает «на глаз»: каждая строка — команда и её rc. Красная строка не скрывается,
# итог печатается суммой; пустой вход мерки считается провалом, а не успехом.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
P='C:/Projects/Strata-3060Ti'
D="$P/docs"
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG='C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock/211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl'
SNAP='E:/tmp/gate25-ref-snapshot.jsonl'
CORPUS="$SESS/label-corpus.json"
OUT="$SESS/gate25-summary.txt"
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
mkdir -p /e/tmp
: > "$OUT"
rm -f "$SNAP"
trap '[ -f "$SNAP" ] && rm -f "$SNAP"' EXIT

FAILED=0

run() {  # имя команды, затем сама команда; печатает сводную строку в OUT и на экран
  local name="$1"; shift
  local log="$SESS/gate25-$(echo "$name" | tr ' /' '__').log"
  "$@" > "$log" 2>&1
  local rc=$?
  FAILED=$((FAILED + rc))
  printf '%-42s rc=%d  %s\n' "$name" "$rc" "$(tail -n 2 "$log" | tr '\n' ' ' | cut -c1-150)" | tee -a "$OUT"
  return 0
}

LEAK_RC=0
leakcheck_files() {  # метка|тег лога|имя массива; батчами по 120 — 414 путей одним списком
  # не поднимают CreateProcess (E2BIG), и прежний вызов давал «находки» там, где проверки не было
  local label="$1" tag="$2" name="$3"
  local -n arr="$name"
  local log="$SESS/gate25-leakcheck-$tag.log"
  local rc_verdict=0 measured=0 batches=0 bad=0 i
  : > "$log"
  for ((i = 0; i < ${#arr[@]}; i += 120)); do
    local batch=( "${arr[@]:i:120}" )
    python -X utf8 "$LEAK" --prose "${batch[@]}" >> "$log" 2>&1
    local rc=$?
    batches=$((batches + 1))
    case $rc in
      0) measured=$((measured + ${#batch[@]})) ;;
      1) measured=$((measured + ${#batch[@]})); rc_verdict=1 ;;
      *) rc_verdict=2; bad=$((bad + 1)) ;;
    esac
  done
  if [ ${#arr[@]} -eq 0 ]; then
    echo "$label: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (пустой вход — 0 файлов)" | tee -a "$OUT"; rc_verdict=2
  elif [ "$rc_verdict" = 2 ]; then
    echo "$label: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (rc=2 в $bad из $batches батчей)" | tee -a "$OUT"
  elif [ "$measured" -ne "${#arr[@]}" ]; then
    echo "$label: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (посчитано $measured из ${#arr[@]} файлов)" | tee -a "$OUT"
    rc_verdict=2
  elif [ "$rc_verdict" = 1 ]; then
    echo "$label: ЕСТЬ НАХОДКИ ($(grep -a -o 'ЕСТЬ НАХОДОК: [0-9]*' "$log" | tail -1)) — ${#arr[@]} файлов, $batches батчей" | tee -a "$OUT"
  else
    echo "$label: Чисто. (${#arr[@]} файлов, $batches батчей)" | tee -a "$OUT"
  fi
  LEAK_RC=$rc_verdict
}

echo "=== §2.5, прогон $(date '+%Y-%m-%d %H:%M') ===" | tee -a "$OUT"
run "автоскан витрины"            python "$D/build_manifest.py" --check
run "бюджет витрины"              python "$D/build_manifest.py" --check-budget
run "саботаж парсера носителей"   python "$D/parse_inbox.py" --selftest
if [ -f "$LOG" ]; then
  # Живой лог дописывается собственным сеансом между съёмками A и B: детерминизм обязан мерить
  # закреплённый префикс, иначе расхождение даёт дописанный хвост, а не парсер (замер 11.11).
  SIZE=$(stat -c %s "$LOG")
  PIN=""
  if head -c "$SIZE" "$LOG" > "$SNAP" 2>/dev/null; then
    PIN=$(python -X utf8 -c "
import os, sys
p = sys.argv[1]
n = os.path.getsize(p)
start = max(0, n - 65536)
with open(p, 'rb') as f:
    f.seek(start)
    tail = f.read()
cut = tail.rfind(b'\n')
if cut >= 0:
    os.truncate(p, start + cut + 1)
print(os.path.getsize(p))
" "$SNAP" 2>/dev/null)
  fi
  if [ -n "${PIN:-}" ] && [ -s "$SNAP" ]; then
    echo "эталонный лог: снимок закреплён на $PIN байт (лог сейчас $SIZE байт и дописывается)" | tee -a "$OUT"
    run "полнота разбора эталонного лога" python "$D/parse_inbox.py" "$SNAP" --fullness
    run "сайдеккар A"               python "$D/parse_inbox.py" "$SNAP" --js "$SESS/inbox-index-A.js"
    run "сайдеккар B"               python "$D/parse_inbox.py" "$SNAP" --js "$SESS/inbox-index-B.js"
    if [ ! -s "$SESS/inbox-index-A.js" ] || [ ! -s "$SESS/inbox-index-B.js" ]; then
      echo "детерминизм сайдеккара: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (пустой сайдеккар)" | tee -a "$OUT"; rc_det=2
    elif cmp -s "$SESS/inbox-index-A.js" "$SESS/inbox-index-B.js"; then
      echo "детерминизм сайдеккара: два прогона побайтово идентичны ($(stat -c %s "$SESS/inbox-index-A.js") байт)" | tee -a "$OUT"; rc_det=0
    else
      echo "детерминизм сайдеккара: РАСХОЖДЕНИЕ при закреплённом входе" | tee -a "$OUT"; rc_det=1
    fi
  else
    echo "полнота/детерминизм: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (снимок $SNAP не снят из лога $SIZE байт)" | tee -a "$OUT"
    rc_det=2
  fi
else
  echo "полнота/детерминизм: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (нет эталонного лога $LOG)" | tee -a "$OUT"
  rc_det=2
fi
run "саботаж конвейера (26 контролей)" python "$D/inbox_autopilot.py" --selftest
run "качество раскладки labelcheck"    python "$D/inbox_autopilot.py" --labelcheck "$CORPUS"
run "якоря отчётов 11.11"              python "$D/scripts/research/check_anchors.py" "$P/docs/reports/2026-11-11-full-measurement-report.md" "$P/docs/reports/2026-11-11-strata-fork-report.md" "$P/docs/reports/2026-11-11-llama-fork-report.md" "$P/docs/reports/2026-11-11-full-measurement-report.ru.md" "$P/docs/reports/2026-11-11-strata-fork-report.ru.md" "$P/docs/reports/2026-11-11-llama-fork-report.ru.md"
run "справочные числа manifest.js"     python "$S/manifest_counts_gate_2026-11-11.py"

echo "--- утечки (производные автоматики) ---" | tee -a "$OUT"
# Сырьё inbox намеренно НЕ входит в вердикт: это чужой текст (экспорт чата с CJK-цитатами GitHub
# и старыми cp1251-логами), витрина его не публикует. Меряется то, что автоматика произвела:
# сайдеккар и записанные документы. Число находок по сырью печатается справочно.
FILES=( "$D/inbox-index.js" )
mapfile -t ADOPTED < <(PYTHONIOENCODING=utf-8 python -c "
import json,pathlib
d=json.load(open(r'$D/inbox/adopted.json',encoding='utf-8'))
for v in (d.values() if isinstance(d,dict) else d):
    for p in (v.get('files') or {}):
        if pathlib.Path(p).is_file(): print(p)
")
for p in "${ADOPTED[@]}"; do
  p="${p%$'\r'}"
  [ -n "$p" ] && [ -f "$p" ] && FILES+=("$p")
done
leakcheck_files "утечки производных" derived FILES
rc_leak=$LEAK_RC
RAW=( "$D"/inbox/*.md )
leakcheck_files "сырьё inbox (справочно, вне вердикта)" raw RAW

echo | tee -a "$OUT"
FAILED=$((FAILED + rc_det + rc_leak))
echo "ИТОГ: сумма rc = $FAILED (0 — все мерки зелёные; красные строки названы выше)" | tee -a "$OUT"
echo "свод: $OUT"
exit $FAILED