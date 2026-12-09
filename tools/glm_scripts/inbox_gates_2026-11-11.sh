#!/usr/bin/env bash
# Полный набор мерок автоматики docs/ за один прогон; лог в каталог сеанса, rc наружу.
# Шаги: префлайт компиляции -> качество раскладки -> саботаж пустого корпуса -> selftest ->
# контроль переобучения на всём inbox -> детерминизм раскладки -> витрина и бюджеты ->
# rc-матрица --promote -> утечки.
set -u
LABEL="${1:-gates}"
SESS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
SCRIPTS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LOG="$SESS/autopilot-$LABEL.log"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
AUTO="C:/Projects/Strata-3060Ti/docs/inbox_autopilot.py"

worst=0
note() { echo "== $*"; }
take() { local rc=$1; [ "$rc" -gt "$worst" ] && worst=$rc; }
# сверка кода возврата с ожиданием: расхождение само становится находкой меры.
check_rc() { local rc=$1 want=$2 label=$3
  if [ "$rc" -eq "$want" ]; then echo "  $label: rc=$rc (ок)"; else echo "  $label: rc=$rc ЖДЁМ $want"; take 1; fi; }

{
note "префлайт: компиляция конвейера"
python -m py_compile "$AUTO" C:/Projects/Strata-3060Ti/docs/parse_inbox.py
rc=$?; take $rc; echo "rc=$rc"
if [ "$rc" -ne 0 ]; then echo "COMPILE FAIL"; exit 3; fi

note "мерка 1: качество раскладки на эталонном корпусе (порог секция 90 / теги 80 / язык 100)"
python "$AUTO" --labelcheck "$SESS/label-corpus.json" > "$SESS/labelcheck-$LABEL.log" 2>&1
rc=$?; take $rc
head -1 "$SESS/labelcheck-$LABEL.log"; echo "rc=$rc (ждём 1, пока мера ниже порога)"

note "мерка 2: саботаж — пустой корпус обязан дать rc=2 (проверка не состоялась)"
echo "[]" > "$SESS/empty-corpus-$LABEL.json"
python "$AUTO" --labelcheck "$SESS/empty-corpus-$LABEL.json" > "$SESS/empty-corpus-$LABEL.out" 2>&1
rc=$?; [ "$rc" -eq 2 ] || take 1
echo "rc=$rc (ждём 2)"; head -2 "$SESS/empty-corpus-$LABEL.out"

note "мерка 3: selftest — саботаж-контроли имён, разбора и раскладки"
python "$AUTO" --selftest > "$SESS/selftest-$LABEL.log" 2>&1
rc=$?; take $rc; echo "rc=$rc"; tail -3 "$SESS/selftest-$LABEL.log"

note "мерка 4: контроль переобучения — раскладка по всем сегментам inbox"
python "$AUTO" --classify > "$SESS/classify-all-$LABEL.log" 2>&1
rc=$?; take $rc; echo "rc=$rc"; sed -n '1,2p' "$SESS/classify-all-$LABEL.log"

note "мерка 5: детерминизм раскладки — два прогона таблицы «было -> станет» побайтово"
python "$AUTO" --classify --plan > "$SESS/plan-a-$LABEL.log" 2>&1
rc_a=$?
python "$AUTO" --classify --plan > "$SESS/plan-b-$LABEL.log" 2>&1
rc_b=$?
take $rc_a; take $rc_b
if cmp -s "$SESS/plan-a-$LABEL.log" "$SESS/plan-b-$LABEL.log"; then
  echo "идентичны (rc=$rc_a/$rc_b)"
else
  echo "РАСХОЖДЕНИЕ прогонов"; diff "$SESS/plan-a-$LABEL.log" "$SESS/plan-b-$LABEL.log" | head -10; take 1
fi

note "мерка 6: сайдеккар с раскладкой + витрина + бюджет"
python "$AUTO" --parse --classify > "$SESS/index-build-$LABEL.log" 2>&1
rc=$?; take $rc; tail -2 "$SESS/index-build-$LABEL.log"; echo "rc=$rc"
python C:/Projects/Strata-3060Ti/docs/build_manifest.py > "$SESS/rebuild-$LABEL.log" 2>&1
rc=$?; take $rc; tail -2 "$SESS/rebuild-$LABEL.log"; echo "rc=$rc"
python C:/Projects/Strata-3060Ti/docs/build_manifest.py --check > "$SESS/check-$LABEL.log" 2>&1
rc=$?; take $rc; tail -2 "$SESS/check-$LABEL.log"; echo "rc=$rc"
python C:/Projects/Strata-3060Ti/docs/build_manifest.py --check-budget > "$SESS/budget-$LABEL.log" 2>&1
rc=$?; take $rc; tail -2 "$SESS/budget-$LABEL.log"; echo "rc=$rc"

note "мерка 7: утечки — конвейер, разборщик и сайдеккар единой меркой"
python -X utf8 E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py --prose "$AUTO" \
  C:/Projects/Strata-3060Ti/docs/parse_inbox.py \
  C:/Projects/Strata-3060Ti/docs/split_chat_export.py \
  C:/Projects/Strata-3060Ti/docs/inbox-index.js > "$SESS/leakcheck-$LABEL.log" 2>&1
rc=$?; take $rc; tail -3 "$SESS/leakcheck-$LABEL.log"; echo "rc=$rc (ждём 0)"

note "мерка 8: --promote принимает только полный id и разрешённый раздел (rc-матрица 0/2/2/2)"
INDEX="C:/Projects/Strata-3060Ti/docs/inbox-index.js"
ID=$(python -c "import json,sys; s=open(sys.argv[1],encoding='utf-8').read(); print(json.loads(s[s.index('['):s.rindex(']')+1])[0]['id'])" "$INDEX" 2>/dev/null)
if [ -z "$ID" ]; then
  echo "  НЕ УДАЛОСЬ извлечь id из сайдеккарта — мера не состоялась"; take 2
else
  echo "  id из сайдеккарта: $ID (${#ID} знаков)"
  python "$AUTO" --promote "$ID" --section research > "$SESS/promote-$LABEL.log" 2>&1
  check_rc $? 0 "полный id + research"
  grep -qF "\"id\": \"$ID\"" "$SESS/promote-$LABEL.log" \
    || { echo "  напечатанное правило не содержит полный id"; take 1; }
  python "$AUTO" --promote "$ID" > /dev/null 2>&1
  check_rc $? 2 "без --section"
  python "$AUTO" --promote "$ID" --section nope > /dev/null 2>&1
  check_rc $? 2 "раздела нет в списке"
  python "$AUTO" --promote "${ID:0:6}" --section research > /dev/null 2>&1
  check_rc $? 2 "префикс id вместо полного"
fi

note "вердикт: худший rc = $worst"
} > "$LOG" 2>&1
RC=$?
cat "$LOG"
echo "rc=$RC лог: autopilot-$LABEL.log"
exit $RC
