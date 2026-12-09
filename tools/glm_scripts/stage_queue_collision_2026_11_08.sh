#!/bin/bash
# Диагностика столкновения двух копий GPU-очереди 08.11.
# В дереве одновременно живут: bash session/gpu_queue_2026-11-08.sh (старт 07:47) и
# bash E:/tmp/gpu_queue_run.sh (старт 07:55) - текст тот же, этапы те же. Обе пишут в
# одни и те же файлы (queue-stock-gpu-256.log, queue-needle-heretic.log, grid-*.jsonl)
# и обе поднимают движки. Это объясняет и испорченный лог #267, и OOM/503 в #268.
# Здесь: дерево процессов с родителями, владельцы портов, состояние каждого журнала.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/queue-collision.txt"
exec > "$OUT" 2>&1
SC="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

echo "===== кто живёт: bash-потомки очередей и движки ====="
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.Name -in @('bash.exe','python.exe','llama-server.exe','strata-q36.exe','cmd.exe') } | ForEach-Object { \$cl = \$_.CommandLine; if (\$cl -match 'gpu_queue|needle_run|llama_grid|grid_run|live_strata|serve\.server|llama-server|strata-q36|stock_point|run-stock-llama|run-fork-llama') { '{0}|ppid={1}|{2}|{3}' -f \$_.ProcessId, \$_.ParentProcessId, \$_.CreationDate, \$cl } }" 2>&1

echo
echo "===== кто владеет портами (8094 сток llama, 8099 needle, 8081 llama, 8107-8109 grid) ====="
powershell -NoProfile -Command "Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { \$_.LocalPort -in 8081,8094,8095,8099,8107,8108,8109 } | ForEach-Object { \$p = Get-Process -Id \$_.OwningProcess -ErrorAction SilentlyContinue; 'порт={0} pid={1} имя={2}' -f \$_.LocalPort, \$_.OwningProcess, \$p.ProcessName }" 2>&1

echo
echo "===== журналы этапов: размер, mtime, последняя строка ====="
for f in "$SC"/gpu-queue-2026-11-08.log /e/tmp/gpu-queue-2026-11-08b.log \
         /e/tmp/queue-stock-gpu-256.log /e/tmp/queue-needle-heretic.log \
         /e/tmp/queue-heretic-ub8k.log /e/tmp/queue-llmfan-llama.log \
         /e/tmp/queue-fork-stockflags.log /e/tmp/queue-hauhaucs.log; do
  if [ -f "$f" ]; then
    printf "%s  байт=%s  mtime=%s\n" "$f" "$(wc -c < "$f")" "$(date -r "$f" '+%H:%M:%S')"
    printf "    последняя строка: %s\n" "$(tr -d '\r' < "$f" | tail -n 1 | cut -c1-160)"
  else
    printf "%s  (нет файла)\n" "$f"
  fi
done

echo
echo "===== артефакты иглы heretic ====="
ls -l /e/tmp/needle-heretic-96k.jsonl /e/tmp/needle-8099.json /e/tmp/needle-8099-server.log 2>&1
if [ -f /e/tmp/needle-heretic-96k.jsonl ]; then
  echo "строк: $(wc -l < /e/tmp/needle-heretic-96k.jsonl)"
  python -X utf8 - /e/tmp/needle-heretic-96k.jsonl <<'PY' 2>&1
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1], encoding='utf-8') if l.strip()]
print('записей', len(rows))
for r in rows[:10]:
    print({k: r.get(k) for k in ('pos', 'run', 'hit_full', 'hit_number', 'tokens', 'code')})
PY
fi

echo
echo "===== что пишет serve-журнал движка иглы (порт 8099) ====="
for f in /e/tmp/needle-8099-server.log /e/tmp/needle-8099.json; do
  [ -f "$f" ] && { echo "##### $f mtime=$(date -r "$f" '+%H:%M:%S') #####"; tail -n 12 "$f" 2>&1; }
done

echo
echo "===== GPU сейчас ====="
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>&1
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader 2>&1

echo
echo "===== свободная RAM (гейт stage E требовал 24 ГиБ) ====="
powershell -NoProfile -Command "\$os = Get-CimInstance Win32_OperatingSystem; 'свободно {0:N1} ГиБ из {1:N1}' -f (\$os.FreePhysicalMemory/1MB), (\$os.TotalVisibleMemorySize/1MB)" 2>&1

echo
echo "===== первичник сетки heretic llama: есть ли этап I ====="
for f in "$SC"/grid-heretic-q4km-ub8k-2026-11-08.jsonl "$SC"/grid-heretic-q4km-2026-11-08.jsonl; do
  [ -f "$f" ] && { echo "##### $f #####"; python -X utf8 -c "
import json,sys
p=sys.argv[1]
rows=[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()]
print('строк', len(rows))
for r in rows[-6:]:
    print({k: r[k] for k in ('tag','window','pass','prompt_n','pp','tg','seconds','rc') if k in r})
" "$f" 2>&1; } || echo "$f (нет файла)"
done

echo
echo "артефакт: $OUT"
