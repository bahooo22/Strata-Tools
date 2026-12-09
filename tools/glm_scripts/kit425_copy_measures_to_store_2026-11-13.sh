#!/bin/bash
# Перенос мер сегмента (kit419-kit493 плюс приёмка ассета) из E:/tmp в хранилище glm/scripts с
# побайтовой сверкой размеров и проверкой каждого входа. Коды: 0 - все перенесены и сверены,
# 2 - входа нет (перенос не состоялся), 1 - размер копии не совпал со входом.
# Направление правки: мера правится и в E:/tmp, и уже в хранилище, поэтому копия, изменённая
# позднее входа, обновляет вход, а не перезаписывается им. Иначе перенос откатывал бы свежую
# правку меры к прежней редакции (так произошло бы с привязкой чисел, исправленной 13.11 в 16:45Z).
set -u
STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
NAMES=(
  "kit419_leakcheck_and_number_inventory_2026-11-13.sh"
  "kit420_release_body_replace_2026-11-13.py"
  "kit421_tail_run11_publish_step_2026-11-13.sh"
  "kit422_step16_diff_run11_vs_head_2026-11-13.sh"
  "kit423_run12_step16_syntax_2026-11-13.sh"
  "kit424_publish_claims_context_2026-11-13.sh"
  "kit426_run12_tag_from_live_log_2026-11-13.py"
  "kit428_dispatch_release_run_2026-11-13.py"
  "kit429_llama_fork_workflow_state_2026-11-13.py"
  "kit430_triggers_on_server_2026-11-13.py"
  "kit431_llama_branch_blob_parity_2026-11-13.py"
  "kit434_tag_tip_delta_2026-11-13.py"
  "kit436_release_block_from_log_2026-11-13.py"
  "kit437_readme_number_binding_2026-11-13.py"
  "kit438_run_log_weights_2026-11-13.py"
  "kit440_artifact_inner_weight_2026-11-13.py"
  "kit441_textgate_baseline_and_run12_2026-11-13.sh"
  "kit442_textgate_mutation_control_2026-11-13.sh"
  "kit443_diff_verify_after_textfix_2026-11-13.sh"
  "kit445_stale_push_trigger_scan_2026-11-13.sh"
  "kit447_step_log_slice_2026-11-13.py"
  "kit448_proof_lines_2026-11-13.py"
  "kit449_proof_lines_both_runs_2026-11-13.sh"
  "kit450_local_upload_proof_2026-11-13.py"
  "kit451_run_steps_and_sha_2026-11-13.py"
  "kit452_anonymous_release_probe_2026-11-13.py"
  "kit453_release_block_run12_2026-11-13.sh"
  "kit456_number_binding_rerun_2026-11-13.sh"
  "kit457_doc_changes_inventory_2026-11-13.sh"
  "kit444_stale_push_trigger_scan_2026-11-13.sh"
  "kit458_commit_engine_docs_2026-11-13.sh"
  "kit460_commit_llama_and_artifacts_2026-11-13.sh"
  "kit461_scrub_msg_drafts_2026-11-13.sh"
  "kit462_push_preflight_2026-11-13.sh"
  "kit463_llama_branch_publication_state_2026-11-13.sh"
  "kit464_llama_fork_push_preflight_2026-11-13.sh"
  "kit465_engine_push_preflight_2026-11-13.sh"
  "kit466_publish_verification_2026-11-13.py"
  "kit467_workflow_trigger_inventory_2026-11-13.sh"
  "kit468_workflow_cleanup_preconditions_2026-11-13.py"
  "kit470_remove_inherited_workflows_2026-11-13.sh"
  "kit471_deleted_workflow_references_2026-11-13.sh"
  "kit472_commit_workflow_removal_2026-11-13.sh"
  "kit473_control_window_b_sabotage_2026-11-13.py"
  "kit474_workflow_counts_before_after_2026-11-13.sh"
  "kit476_commit_readme_triggers_doc_2026-11-13.sh"
  "kit477_push_acceptance_2026-11-13.py"
  "kit478_release_run_failure_probe_2026-11-13.py"
  "kit479_run_asset_gate_after_provenance_fix_2026-11-13.sh"
  "kit480_asset_gate_sabotage_control_2026-11-13.py"
  "kit481_precheck_readme_provenance_doc_2026-11-13.sh"
  "kit482_commit_readme_asset_provenance_doc_2026-11-13.sh"
  "kit483_engine_push_main_2026-11-13.sh"
  "kit484_push_acceptance_live_2026-11-13.py"
  "kit485_precheck_readme_inside_archive_2026-11-13.sh"
  "kit486_commit_readme_archive_text_2026-11-13.sh"
  "kit487_numstat_vs_body_2026-11-13.sh"
  "kit488_push_acceptance_bytes_2026-11-13.py"
  "kit489_control_push_acceptance_2026-11-13.sh"
  "kit490_leakcheck_memory_2026-11-13.sh"
  "kit491_leakcheck_dialog_slice_2026-11-13.sh"
  "kit492_word_and_syntax_control_2026-11-13.sh"
  "kit493_upstream_delta_and_conflicts_2026-11-13.sh"
  "kit_release_asset_gate_2026-11-13.py"
  "kit_run_log_evidence_2026-11-13.py"
)
if [ ! -d "$STORE" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога $STORE"
  exit 2
fi
moved=0
for n in "${NAMES[@]}"; do
  src="E:/tmp/$n"
  dst="$STORE/$n"
  if [ ! -f "$src" ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет входа $src"
    exit 2
  fi
  in_bytes=$(wc -c < "$src")
  if [ -f "$dst" ] && [ "$dst" -nt "$src" ]; then
    cp "$dst" "$src" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: вход $src не обновлён копией"; exit 2; }
    echo "ПРАВКА В ХРАНИЛИЩЕ НОВЕЕ ВХОДА: $n вход обновлён копией ($(wc -c < "$src") байт)"
    in_bytes=$(wc -c < "$src")
  fi
  if [ -f "$dst" ] && [ "$in_bytes" = "$(wc -c < "$dst")" ] && cmp -s "$src" "$dst"; then
    echo "УЖЕ ЛЕЖИТ: $n вход=$in_bytes выход=$(wc -c < "$dst") (побайтово равен)"
    moved=$((moved + 1))
    continue
  fi
  # Прежняя редакция отличалась - перенос обязан обновить копию, а не сигнализировать расходимость:
  # правка меры в E:/tmp есть норма вечера, и без этой ветки хранилище навечно осталось бы устаревшим.
  cp "$src" "$dst" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: cp не прошёл по $n"; exit 2; }
  out_bytes=$(wc -c < "$dst")
  if [ ! -s "$dst" ] || ! cmp -s "$src" "$dst"; then
    echo "РАСХОЖДЕНИЕ: $n вход=$in_bytes выход=$out_bytes - копия не равна входу"
    exit 1
  fi
  echo "ОБНОВЛЁН: $n вход=$in_bytes выход=$out_bytes"
  moved=$((moved + 1))
done
echo "ИТОГ переноса: проверено мер=$moved из ${#NAMES[@]}, все побайтово равны входам"
# Сам себя скрипт в NAMES не переносит (иначе нечего мерить на следующем шаге), поэтому копируется
# отдельно и в обе стороны: тот, кто новее, тот и источник. Прежняя редакция всегда вела
# E:/tmp -> хранилище и откатывала бы эту правку списка к старому набору мер.
SELF_SRC="E:/tmp/kit425_copy_measures_to_store_2026-11-13.sh"
SELF_DST="$STORE/kit425_copy_measures_to_store_2026-11-13.sh"
if [ -f "$SELF_DST" ] && [ "$SELF_DST" -nt "$SELF_SRC" ]; then
  cp "$SELF_DST" "$SELF_SRC" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: вход скрипта не обновлён копией"; exit 2; }
  echo "СЕБЯ: вход E:/tmp обновлён копией из хранилища"
elif [ -f "$SELF_SRC" ] && [ -f "$SELF_DST" ] && cmp -s "$SELF_SRC" "$SELF_DST"; then
  echo "СЕБЯ: вход и копия побайтово равны"
else
  cp "$SELF_SRC" "$SELF_DST" \
    || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: своя копия не обновилась в $STORE"; exit 2; }
  echo "СЕБЯ: копия в хранилище обновлена со входа"
fi
# Утечки меряются уже в хранилище: там носитель, который перечитывается в следующих вечерах.
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
if [ ! -f "$LEAK" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет меры утечек $LEAK"
  exit 2
fi
python -X utf8 "$LEAK" --prose "$STORE/kit425_copy_measures_to_store_2026-11-13.sh" \
  $(for n in "${NAMES[@]}"; do printf ' %s' "$STORE/$n"; done)
rc_leak=$?
case $rc_leak in
  0) echo "Чисто. rc_leak=0 - перенос закрыт"; exit 0 ;;
  1) echo "НАХОДКИ: rc_leak=1 - утечка в перенесённых мерах"; exit 1 ;;
  *) echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: rc_leak=$rc_leak (пустой или нечитаемый вход)"; exit 2 ;;
esac
