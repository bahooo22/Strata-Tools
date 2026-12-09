#!/usr/bin/env bash
# Состояние E:\tmp\master.txt: длина, наличие бэкапа, живой носитель, который мог
# продлить мастер в момент прогона selftest (правка master_extend/master_restore).
set -u
PY="/c/Program Files/Python314/python.exe"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
"$PY" -X utf8 - <<'PYEOF'
import datetime as dt
import pathlib
m = pathlib.Path("E:/tmp/master.txt")
b = pathlib.Path("E:/tmp/master.txt.bak")
print(f"master есть={m.is_file()} байт={m.stat().st_size if m.is_file() else '-'} "
      f"mtime={dt.datetime.fromtimestamp(m.stat().st_mtime).strftime('%H:%M:%S') if m.is_file() else '-'}")
print(f"бэкап есть={b.is_file()} байт={b.stat().st_size if b.is_file() else '-'} "
      f"mtime={dt.datetime.fromtimestamp(b.stat().st_mtime).strftime('%H:%M:%S') if b.is_file() else '-'}")
PYEOF
echo "--- python-носители, которые держат мастер (род/семейство/старт) ---"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*grid16_run*' -or \$_.CommandLine -like '*live_strata*' } | ForEach-Object { '{0} {1} {2}' -f \$_.ProcessId, \$_.CreationDate.ToString('HH:mm:ss'), \$_.CommandLine.Substring(0,[Math]::Min(120,\$_.CommandLine.Length)) }"
echo "rc_last=$?"
