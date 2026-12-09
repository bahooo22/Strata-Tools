#!/usr/bin/env bash
# Почему llmfan Q5_K_S сегодня 59 pp, а 07.11 на 128k дала 663 pp: сравниваем флаги и условия.
set -u
TMP=/e/tmp
GLM="/e/eXample/Documents/Source/Github/_work_with_llm/glm"

echo "== кандидаты журналов llmfan 07.11 =="
ls -la "$TMP" 2>/dev/null | grep -a -i llmfan

echo
echo "== grid-llmfan-all.log (60 байт, сегодня 06:58) =="
cat "$TMP/grid-llmfan-all.log" 2>/dev/null

echo
echo "== 128k 07.11: флаги из командной строки / fit-строк =="
for f in "$TMP/llama-bench-llmfan-q5-128k.log"; do
  echo "--- $f"
  grep -a -E 'n-cpu-moe|cpu_moe|common_params|--ub|ub =|n_ctx|fit params|offloaded|load-mode|KV|build ' "$f" 2>/dev/null | head -n 15
done

echo
echo "== 80k 07.11 (703.8 pp): где журнал =="
grep -a -l 'llmfan' "$GLM"/2026-11-0*_session/*.jsonl 2>/dev/null

echo
echo "== jsonl-точки llmfan за 07.11 =="
for f in "$GLM"/2026-11-0*_session/grid-llmfan*.jsonl; do
  [ -f "$f" ] || continue
  echo "--- $f ($(wc -l < "$f") строк)"
  head -c 900 "$f"
  echo
done

echo
echo "== сегодняшние условия: что держит RAM кроме llama =="
powershell -NoProfile -Command "Get-Process | Sort-Object WS -Descending | Select-Object -First 8 Name,@{n='WS_GB';e={[math]::Round(\$_.WS/1GB,2)}} | Format-Table -AutoSize | Out-String -Width 90" 2>&1

echo
echo "== файл подкачки и page file usage =="
powershell -NoProfile -Command 'Get-CimInstance Win32_PageFileUsage | Select-Object Name,AllocatedBaseSize,CurrentUsage,PeakUsage | Format-Table -AutoSize | Out-String -Width 100' 2>&1

date '+%H:%M:%S'
