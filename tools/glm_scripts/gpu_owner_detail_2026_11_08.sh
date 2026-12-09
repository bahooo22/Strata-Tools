#!/bin/bash
# Кто держит GPU: CommandLine + время запуска PID, который печатает gpu_queue_probe,
# и последние живые логи (чтобы понять, какой прогон идёт и как далеко он зашёл).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

echo "===== CommandLine процессора GPU ====="
powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe' or Name='strata-q36.exe' or Name='llama-heretic.exe'\" | ForEach-Object { '--- PID ' + \$_.ProcessId + ' start ' + \$_.CreationDate + ' ---'; \$_.CommandLine }" 2>&1

echo
echo "===== самые свежие логи в E:\\tmp (15) ====="
ls -lt --time-style=+%m-%d_%H:%M /e/tmp/*.log 2>/dev/null | head -15

echo
echo "===== самые свежие JSONL в glm/2026-11-08_session (10) ====="
ls -lt --time-style=+%m-%d_%H:%M "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/"*.jsonl 2>/dev/null | head -10

echo
echo "===== последние 6 строк самого свежего лога ====="
LATEST=$(ls -t /e/tmp/*.log 2>/dev/null | head -1)
echo "файл: ${LATEST:-нет}"
[ -n "\${LATEST:-}" ] && tail -6 "\$LATEST"
