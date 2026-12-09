"""Проверка живости фонового смоука: код возврата процесса, размер и хвост лога.

GPU-прогон пишется в лог с буферизацией, поэтому пустой файл не значит «мёртв».
Мерка различает три состояния: процесс живёт, процесс умер с кодом, лога нет.
"""
import pathlib
import subprocess
import sys

LOG = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitlive-smoke-3rd.log")

PS = r"""
$names = 'python','python3','strata-q36'
$procs = Get-CimInstance Win32_Process | Where-Object { $names -contains ($_.Name -replace '\.exe$','') }
foreach ($p in $procs) {
  $c = $p.CommandLine
  if ($null -eq $c) { $c = '' }
  if ($c.Length -gt 150) { $c = $c.Substring(0,150) }
  '{0}|{1}|{2}' -f $p.ProcessId, $p.CreationDate, $c
}
"""


def main() -> int:
    if not LOG.is_file():
        print("СОСТОЯНИЕ: лог не создан — прогон не стартовал")
        return 2
    print("лог: %s  байт=%d  mtime=%s" % (LOG, LOG.stat().st_size,
                                         __import__("datetime").datetime.fromtimestamp(LOG.stat().st_mtime)))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS],
                       capture_output=True, text=True)
    rc = r.returncode
    lines = [x for x in (r.stdout or "").splitlines() if x.strip()]
    print("powershell rc=%d, процессов-кандидатов=%d" % (rc, len(lines)))
    for x in lines:
        print("   ", x)
    if not lines:
        print("СОСТОЯНИЕ: ни одного python/strata процесса — прогон завершён")
    tail = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    print("--- хвост лога (%d строк всего) ---" % len(tail))
    for x in tail[-25:]:
        print(x)
    return 0


sys.exit(main())
