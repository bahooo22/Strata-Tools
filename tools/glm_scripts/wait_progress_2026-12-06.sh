#!/bin/bash
# wait_progress_2026-12-06.sh — ждать условий по файлам, печатая ТОЛЬКО изменения.
#
# Цель:   PATH[:TARGET[:MODE]]   MODE = lines (default) | bytes | exists
#   PATH:164:lines   — ждать 164 строк
#   PATH:1:exists    — ждать появления файла
# Без TARGET (2 поля) цель = 1 (exists).
#
# Пример (действительно использовался 06.12 для HumanEval):
#   EV=.../evals
#   wait_progress_2026-12-06.sh --every 60 --timeout 7200 \
#     "$EV/abiray-newcore-humaneval.jsonl:164:lines" "$EV/heretic-newcore-humaneval.jsonl:164:lines"
#
# Контроль процесса: --pid WINPID — если процесс исчез, а цели не достигнуты, rc=3 ("pid-gone")
#                    --grep 'фрагмент' — то же по командной строке любого процесса (через psutil)
# Коды: 0 — все цели достигнуты; 1 — таймаут; 3 — pid/процесс исчез раньше цели.
# Вывод: одна строка на изменение (стабильные поля PATH=cur/target), финал — всегда.
set -u
EVERY=60; TIMEOUT=7200; PID=""; GREP=""; SUMMARY=""
GOALS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --every) EVERY="$2"; shift 2;;
    --timeout) TIMEOUT="$2"; shift 2;;
    --pid) PID="$2"; shift 2;;
    --grep) GREP="$2"; shift 2;;
    --summary) SUMMARY="$2"; shift 2;;   # печатать этот файл (хвостом) при достижении
    *) GOALS+=("$1"); shift;;
  esac
done
[ ${#GOALS[@]} -eq 0 ] && { echo "usage: $0 [--every N] [--timeout S] [--pid PID|--grep TEXT] [--summary FILE] PATH[:TARGET[:MODE]]..."; exit 2; }

parse_goal() { # PATH[:TARGET[:MODE]] -> P TGT MODE (путь может содержать ':')
  local g="$1"
  MODE=lines
  case "$g" in *:lines) MODE=lines; g=${g%:lines};; *:bytes) MODE=bytes; g=${g%:bytes};; *:exists) MODE=exists; g=${g%:exists};; esac
  local tail="${g##*:}" rest="${g%:*}"
  if [ "$rest" != "$g" ] && [[ "$tail" =~ ^[0-9]+$ ]]; then TGT="$tail"; P="$rest"; else TGT=1; P="$g"; [ "$MODE" = lines ] && MODE=exists; fi
}

val() { # PATH MODE -> число
  case "$2" in
    bytes) { wc -c < "$1"; } 2>/dev/null || echo 0;;
    lines) { wc -l < "$1"; } 2>/dev/null || echo 0;;
    exists) [ -e "$1" ] && echo 1 || echo 0;;
  esac | tr -d ' '
}
procpresent() {
  python -X utf8 - "$PID" "$GREP" <<'PY'
import sys, psutil
pid, pat = sys.argv[1], sys.argv[2]
if pid:
    try:
        p=psutil.Process(int(pid)); sys.exit(0 if p.is_running() and p.status()!=psutil.STATUS_ZOMBIE else 1)
    except Exception: sys.exit(1)
hit=False
for p in psutil.process_iter(['cmdline']):
    if pat and pat in ' '.join(p.info['cmdline'] or []): hit=True; break
sys.exit(0 if hit else 1)
PY
}

t0=$(date +%s); prev=""; n=${#GOALS[@]}
while :; do
  now=$(date +%H:%M); done_all=1; line=""
  for g in "${GOALS[@]}"; do
    parse_goal "$g"; p="$P"; tgt="$TGT"; mode="$MODE"
    cur=$(val "$p" "$mode")
    line="$line $(basename "$p" .jsonl)=$cur/$tgt"
    [ "$cur" -lt "$tgt" ] && done_all=0
  done
  line=$(echo "$line" | sed 's/^ //')
  if [ "$line" != "$prev" ]; then echo "[$now] $line"; prev="$line"; fi
  if [ "$done_all" -eq 1 ]; then
    echo "[$now] достигнуто: $line"
    [ -n "$SUMMARY" ] && { echo "--- $SUMMARY"; tail -c 600 "$SUMMARY"; echo; }
    exit 0
  fi
  if [ -n "$PID$GREP" ] && ! procpresent; then
    echo "[$now] pid-gone (цели не достигнуты): $line"; exit 3
  fi
  [ $(( $(date +%s) - t0 )) -ge "$TIMEOUT" ] && { echo "[$now] таймаут: $line"; exit 1; }
  sleep "$EVERY"
done
