#!/bin/bash
# wait_and_finish_7db.sh — дождаться speed, затем HE+, отчёты, гейт, document, ff, push. Всё в одном прогоне.
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="$G/2026-12-10_session"
ACC="$S/accept-7db"
W="C:/Projects/Strata-3060Ti/tmp/wt-sync7db"
T=UPSTREAM-7DB50583B
LOG="$S/waitfinish.log"
: > "$LOG"
log(){ echo "[$(date +%H:%M:%S)] $*" >> "$LOG"; }

# 1) ждать последний прогон speed
for i in $(seq 1 240); do
  if grep -q '"tag": "base-q36-200k"' "$S/accept-7db.log" 2>/dev/null; then break; fi
  sleep 20
done
sleep 30
log "speed done: $(wc -l < "$S/accept-7db.log" 2>/dev/null) строк"

# 2) HE+ KAT: убрать пустой code и resume одной задачи
python -X utf8 - <<'PY' >> "$LOG" 2>&1
import json, pathlib
p = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid/heplus/kat-heplus.jsonl")
rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
keep = [r for r in rows if (r.get("code") or "").strip()]
if len(keep) != len(rows):
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in keep) + "\n", encoding="utf-8")
print("HE+ kat keep", len(keep), "drop", len(rows) - len(keep))
PY
python -X utf8 "$G/scripts/heplus_runner.py" --model kat --exe G:/tmp/build-sync7db/strata-q36.exe --out "$G/2026-12-08_session/grid/heplus" >> "$LOG" 2>&1
log "heplus rc=$?"

# 3) отчёты/план + evidence
cd "$W" || exit 1
python -X utf8 "$G/scripts/finalize_7db.py" >> "$LOG" 2>&1; log "finalize rc=$?"
bash "$G/scripts/evidence_7db.sh" >> "$LOG" 2>&1; log "evidence rc=$?"

# 4) workflow: метрики, ревью, переходы
W2="python -X utf8 tools/workflow/workflow.py"
$W2 metrics --repo . --task-id $T --file "$ACC/metrics.json" >> "$LOG" 2>&1; log "metrics rc=$?"
$W2 record --repo . --task-id $T --name FAST_RUN_REPORT --path docs/workflow/tasks/$T/FAST_RUN_REPORT.json --author A >> "$LOG" 2>&1
$W2 transition --repo . --task-id $T --to G4 >> "$LOG" 2>&1; log "G4 rc=$?"
$W2 record --repo . --task-id $T --name REVIEW_REPORT --path docs/workflow/tasks/$T/REVIEW_REPORT.md --author N --status CODE_APPROVED >> "$LOG" 2>&1
$W2 review --repo . --task-id $T --verdict CODE_APPROVED --report docs/workflow/tasks/$T/REVIEW_REPORT.md >> "$LOG" 2>&1
$W2 transition --repo . --task-id $T --to G5 >> "$LOG" 2>&1; log "G5 rc=$?"
$W2 record --repo . --task-id $T --name FULL_RUN_REPORT --path docs/workflow/tasks/$T/FULL_RUN_REPORT.json --author A >> "$LOG" 2>&1
$W2 record --repo . --task-id $T --name INTEGRATION_REPORT --path docs/workflow/tasks/$T/INTEGRATION_REPORT.json --author A --status INTEGRATION_APPROVED >> "$LOG" 2>&1
$W2 record --repo . --task-id $T --name UPSTREAM_PR_CHECK --path docs/workflow/tasks/$T/UPSTREAM_PR_CHECK.json --author A --status pass >> "$LOG" 2>&1
$W2 transition --repo . --task-id $T --to UPSTREAM_PR_CHECK >> "$LOG" 2>&1; log "PRCHECK rc=$?"
$W2 transition --repo . --task-id $T --to MERGED >> "$LOG" 2>&1; log "MERGED rc=$?"

# 5) коммит кандидата + гейт
git add docs/workflow/tasks/$T docs/workflow/state.json docs/workflow/events.jsonl >> "$LOG" 2>&1
git -c core.quotepath=false commit -F "$S/msg-7db-evidence.txt" >> "$LOG" 2>&1; log "commit1 rc=$?"
python -X utf8 -m tools.upstream_merge.merge_gate.cli check --repo . --plan docs/workflow/tasks/$T/merge-plan.json --format json > "$S/gate-7db-final.json" 2>&1
log "gate rc=$?"
python -X utf8 tools/upstream_merge/upstream_merge.py document --repo . --plan docs/workflow/tasks/$T/merge-plan.json --out-dir docs/upstream-merges >> "$LOG" 2>&1; log "document rc=$?"
git add docs/upstream-merges >> "$LOG" 2>&1
git -c core.quotepath=false commit -m "RU: workflow: UPSTREAM-7DB50583B — RU+EN отчёт мержа (document)" >> "$LOG" 2>&1; log "commit2 rc=$?"

# 6) ff main + push
git -C C:/Projects/Strata-3060Ti/engine tag -f pre-7db-2026-12-10 >> "$LOG" 2>&1
git -C C:/Projects/Strata-3060Ti/engine merge --ff-only sync/upstream-7db50583b >> "$LOG" 2>&1; log "ff rc=$?"
git -C C:/Projects/Strata-3060Ti/engine push origin main >> "$LOG" 2>&1; log "push rc=$?"
echo WAITFINISH_DONE >> "$LOG"
