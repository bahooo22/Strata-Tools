#!/usr/bin/env bash
# Немедленная мерка по файлам замка: размер в строках и байтах, синтаксис bash -n, leakcheck rc.
# Ничего не запускает из замка — только читает и проверяет синтаксис.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
S="$GLM/scripts"

for f in gpu_queue_lock.sh ps_process_created.ps1 diag_pid_namespace_2026_11_08.sh \
         gate_lock_files_2026_11_08.sh run_lock_selftest_2026_11_08.sh \
         diag_lock_probe_2026_11_08.sh diag_lock_probe2_2026_11_08.sh \
         snap_lock_2026_11_08.sh run_lock_holder_test_2026_11_08.sh \
         gate_lock_state_2026_11_08.sh run_probe_stageF_2026_11_08.sh \
         probe_stageF_2026_11_08.py fetch_pr_thread_2026_11_08.py check_our_prs_2026_11_08.py \
         overlap_prs_2026_11_08.py overlap_hunks_2026_11_08.py; do
  p="$S/$f"
  echo "=== $f"
  if [ ! -f "$p" ]; then
    echo "НЕТ ФАЙЛА — мерка не снята"
    continue
  fi
  ls -la "$p" | tr -s ' '
  lines=$(wc -l < "$p")
  bytes=$(wc -c < "$p")
  echo "строк=$lines байт=$bytes"
  case "$f" in
    *.sh) bash -n "$p"; echo "bash -n rc=$?" ;;
    *.py) "$PY" -X utf8 -m py_compile "$p"; echo "py_compile rc=$?" ;;
  esac
  "$PY" -X utf8 "$GATE" "$p"
  echo "leakcheck rc=$?"
done

# Сеансовые артефакты замка: снимок файла, дампы самотеста и locked-копия очереди.
for p in "$GLM"/2026-11-08_session/gpu_queue_lock-snapshot-*.sh \
         "$GLM"/2026-11-08_session/gpu-queue-lock-selftest*.txt \
         "$GLM"/2026-11-08_session/gpu-queue-lock-holder-*.txt \
         "$GLM"/2026-11-08_session/stage-F-* \
         "$GLM"/2026-11-08_session/pr*-thread-digest.md \
         "$GLM"/2026-11-08_session/pr*-thread-analysis-*.md \
         "$GLM"/2026-11-08_session/our-prs-check-*.md \
         "$GLM"/2026-11-08_session/prs-files-overlap-*.md \
         "$GLM"/2026-11-08_session/prs-hunks-overlap-*.md \
         "$GLM"/2026-11-08_session/gate-lock-files-*.txt \
         "$GLM"/2026-11-08_session/gpu_queue_2026-11-08-locked.sh; do
  [ -f "$p" ] || continue
  echo "=== $(basename "$p")"
  ls -la "$p" | tr -s ' '
  echo "строк=$(wc -l < "$p") байт=$(wc -c < "$p")"
  case "$p" in
    *.sh) bash -n "$p"; echo "bash -n rc=$?" ;;
  esac
  "$PY" -X utf8 "$GATE" "$p"
  echo "leakcheck rc=$?"
done
