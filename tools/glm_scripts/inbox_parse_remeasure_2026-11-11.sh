#!/usr/bin/env bash
# Пересъём мер парсера после правок md-разбора (план §2.5: полнота, детерминизм, раскладка).
# Логи — в каталог сеанса; коды возврата снимаются сразу после команды, не из пайпа.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

DOCS="C:/Projects/Strata-3060Ti/docs"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
LOG="$OUT/inbox-parse-remeasure.log"
PY=python

cd "$DOCS/.." || exit 2

# Первый вызов пересобирает сам себя с логом: раньше шаги 1-6 писали только в stdout,
# и в "$LOG" попадали лишь строки явных перенаправлений — полный лог прогона не сохранялся.
if [ -z "${INBOX_REMEASURE_LOGGED:-}" ]; then
    INBOX_REMEASURE_LOGGED=1 "$0" > "$LOG" 2>&1
    rc=$?
    cat "$LOG"
    exit $rc
fi
: > "$LOG"

say() { printf '%s\n' "=== $* ==="; }

# Худший код возврата за весь прогон. Без него скрипт возвращал код последней команды
# (`echo`), то есть всегда 0, и падение самоконтроля выглядело зелёным прогоном.
WORST=0
note() {
    local rc=$1
    [ "$rc" -gt "$WORST" ] && WORST=$rc
    printf '%s\n' "rc($2)=$rc"
}

say "1. самоконтроль парсера (саботаж + полнота + детерминизм + hook-строки)"
$PY -X utf8 docs/parse_inbox.py --selftest
note $? selftest

say "2. --stats --fullness на реальном inbox"
$PY -X utf8 docs/parse_inbox.py docs/inbox --stats --fullness
note $? stats

say "3. детерминизм сайдеккара: два прогона в JSON, побайтовое сравнение"
$PY -X utf8 docs/parse_inbox.py docs/inbox --json "$OUT/inbox-index-a.json" >/dev/null
note $? json-a
$PY -X utf8 docs/parse_inbox.py docs/inbox --json "$OUT/inbox-index-b.json" >/dev/null
note $? json-b
if cmp -s "$OUT/inbox-index-a.json" "$OUT/inbox-index-b.json"; then
    echo "побайтово идентичны: ДА"
    note 0 deterministic
else
    echo "побайтово идентичны: НЕТ"
    note 1 deterministic
fi

say "4. пересборка витринного сайдеккара docs/inbox-index.js"
$PY -X utf8 docs/inbox_autopilot.py --parse
note $? parse
wc -c docs/inbox-index.js

say "5. --classify --plan: распределение сегментов по разделам"
$PY -X utf8 docs/inbox_autopilot.py --classify --plan --limit 12 > "$OUT/inbox-plan-head.txt"
note $? plan
head -40 "$OUT/inbox-plan-head.txt"

say "6. то же без --limit: сводка разделов и доля уверенных"
$PY -X utf8 docs/inbox_autopilot.py --classify --plan > "$OUT/inbox-plan-full.txt"
note $? plan-full
grep -E "^разложено:" "$OUT/inbox-plan-full.txt"
awk '/-> imported\\/ {i++} /-> measurements\\/ {m++} /-> research\\/ {r++} /-> reports\\/ {p++} /-> upstream\\/ {u++} /-> issues\\/ {s++} END {printf "строк раскладки: imported %d, measurements %d, research %d, reports %d, upstream %d, issues %d\n", i, m, r, p, u, s}' "$OUT/inbox-plan-full.txt"

say "7. бюджеты витрины"
$PY -X utf8 docs/build_manifest.py > "$OUT/manifest-rebuild.log" 2>&1
note $? rebuild
tail -2 "$OUT/manifest-rebuild.log"
$PY -X utf8 docs/build_manifest.py --check > "$OUT/check-after-remeasure.log" 2>&1
note $? check
head -2 "$OUT/check-after-remeasure.log"
tail -2 "$OUT/check-after-remeasure.log"
$PY -X utf8 docs/build_manifest.py --check-budget
note $? check-budget

say "8. чем диск расходится с data.js (имена, а не только счётчик)"
$PY -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/docs_check_diff_2026-11-11.py"
note $? diff

say "итог"
# Расхождения extras-записей (../engine, ../harness) и «только на диске» из шага 8 —
# не провал мер: они считаются внутри самого скрипта-сравнителя.
echo "худший код возврата по прогонам: $WORST"
exit $WORST
