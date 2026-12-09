#!/bin/bash
# Фактическое состояние после ARM: кто из планировщиков жив, какие очереди подняты,
# что в журналах. Никаких процессов не останавливает и не запускает.
G=/e/eXample/Documents/Source/Github/_work_with_llm/glm
{ echo "=== 1. powershell-планировщики и очереди (PID | старт | скрипт) ==="
  # -Filter с кавычками внутри одинарной bash-строки ломается (экранирование доходит до CIM
  # буквально и запрос не находит ни одного процесса), поэтому отбор — Where-Object.
  powershell -NoProfile -ExecutionPolicy Bypass -Command '
    Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" } | ForEach-Object {
      $cl = [string]$_.CommandLine
      $n = ""
      if ($cl -match "([A-Za-z0-9_\-\.]+\.ps1)") { $n = $matches[1] }
      if ($n) { "{0,-6} {1}  {2}" -f $_.ProcessId, $_.CreationDate.ToString("HH:mm:ss"), $n }
    }' 2>&1
  echo "=== 2. python-носители и движки ==="
  powershell -NoProfile -ExecutionPolicy Bypass -Command '
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq "python.exe" -or $_.Name -eq "strata-q36.exe" -or $_.Name -eq "llama-server.exe" } | ForEach-Object {
      $cl = [string]$_.CommandLine
      if ($cl -like "*grid16_run*" -or $cl -like "*live_strata*" -or $cl -like "*strata-q36*" -or $cl -like "*needle_run*" -or $cl -like "*llama-server*") {
        "{0,-6} {1}  {2}" -f $_.ProcessId, $_.Name, $cl.Substring(0, [Math]::Min(118, $cl.Length)) }
    }' 2>&1
  echo "=== 3. вывод ARM-прогона (файл задачи) ==="
  for f in /e/Temp/qoder-cli/*/af3d8ed0-1675-4306-9221-fc2c500e84f9/tasks/b8d5d3w77.output; do
    [ -f "$f" ] && wc -c "$f" && cat "$f"
  done
  echo "=== 4. журналы новых очередей ==="
  for L in queue10-ladder-q4km queue11-iq4xs-tail queue9-ladder-rest queue10-ladder-q4km.out queue10-ladder-q4km.err; do
    p="$G/2026-11-16_session/$L.log"
    [ -f "$p" ] || p="$G/2026-11-16_session/$L.txt"
    if [ -f "$p" ]; then
      echo "--- $(basename "$p") ($L) строк: $(wc -l < "$p") mtime $(date -r "$p" +%H:%M:%S) ---"
      python -X utf8 -c "
import pathlib,sys
p=pathlib.Path(sys.argv[1]); raw=p.read_bytes()
t=raw.decode('utf-16-le',errors='replace').lstrip('\ufeff') if raw[:2] in (b'\xff\xfe',) else raw.decode('utf-8',errors='replace')
ls=[l for l in t.splitlines() if l.strip()]
for l in ls[-8:]: print('   ',l[:180])
" "$p"
    else
      echo "--- $L: файла нет ---"
    fi
  done
  echo "=== 5. best-оси и maxwin-профили ==="
  ls -1 /e/tmp/grid16/ | grep -iE 'best|maxwin' || echo "нет ни того, ни другого"
  echo "=== 6. последние записи артефакта мер ==="
  python -X utf8 -c "
import json,pathlib
p=pathlib.Path(r'$G/2026-11-16_session/grid16-2026-11-16.jsonl'.replace('/e/','E:/'))
rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]
print('всего записей:',len(rows))
for r in rows[-6:]:
    print('  {0}/{1}/{2} tag={3} rc={4} pp={5} tg={6}'.format(r.get('family'),r.get('leg'),r.get('window'),r.get('tag'),r.get('rc'),r.get('pp'),r.get('tg')))
"
} 2>&1 | tee /e/tmp/arm_state.txt
