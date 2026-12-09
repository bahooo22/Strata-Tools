# Префлайт шага 5: головы, живость стенда, порты, сторож, носители путей сборки.
# Режимы: по умолчанию — только чтение.
$ErrorActionPreference = 'Continue'
$root = 'C:\Projects\Strata-3060Ti'

Write-Output '== 1. головы и чистота деревьев =='
foreach ($repo in 'engine', 'llama.cpp', 'harness') {
    $p = Join-Path $root $repo
    $head = (git -C $p rev-parse --abbrev-ref HEAD 2>&1) -join ''
    $commit = (git -C $p rev-parse --short HEAD 2>&1) -join ''
    $dirty = @(git -C $p status --porcelain 2>&1)
    Write-Output ("{0,-10} head={1,-10} commit={2,-10} dirty={3}" -f $repo, $head, $commit, $dirty.Count)
    foreach ($d in $dirty | Select-Object -First 12) { Write-Output "    $d" }
}

Write-Output '== 2. процессы движков и оснастки =='
$pat = 'strata-q36|strata\.exe|llama-server|serve\.server|grid_run|grid_sweep|queue|wait_build_then_capture'
$procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='python3.exe' OR Name='strata-q36.exe' OR Name='strata.exe' OR Name='llama-server.exe'" -ErrorAction SilentlyContinue)
foreach ($pr in $procs) {
    $cl = ''
    if ($pr.CommandLine) { $cl = $pr.CommandLine }
    if ($cl -notmatch $pat -and $pr.Name -notmatch 'strata|llama') { continue }
    Write-Output ("    pid={0,-7} {1,-22} {2}" -f $pr.ProcessId, $pr.Name, ($cl.Substring(0, [Math]::Min(160, $cl.Length))))
}
Write-Output ("    всего процессов движков/оснастки: {0}" -f $procs.Count)

Write-Output '== 3. порты 8095 8082 8081 8087 =='
foreach ($port in 8095, 8082, 8081, 8087) {
    $conns = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    Write-Output ("    {0}: LISTENING={1}" -f $port, $conns.Count)
}

Write-Output '== 4. запланированные задачи-сторожа =='
$jobs = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -match 'strata|wait_build|grid|queue' })
foreach ($j in $jobs) { Write-Output ("    {0} = {1}" -f $j.TaskName, $j.State) }
Write-Output ("    подходящих задач: {0}" -f $jobs.Count)

Write-Output '== 5. носители путей сборки (живая оснастка) =='
$bdt = 'E:\tmp\grid16\build-dir.txt'
if (Test-Path $bdt) { Get-Content $bdt | ForEach-Object { Write-Output "    $_" } } else { Write-Output '    нет файла build-dir.txt' }

Write-Output '== 6. кэш strata-ноги =='
$cache = Join-Path $root 'engine\build-kit-portable\CMakeCache.txt'
if (Test-Path $cache) {
    $lines = @(Select-String -Path $cache -Pattern 'CMAKE_HOME_DIRECTORY|STRATA_MMQ|STRATA_GGML_DIR' | ForEach-Object { $_.Line })
    foreach ($l in $lines) { Write-Output "    $l" }
    $obj = @(Get-ChildItem (Join-Path $root 'engine\build-kit-portable') -Recurse -Filter '*.obj' -ErrorAction SilentlyContinue)
    Write-Output ("    объектов в кэше: {0}" -f $obj.Count)
} else { Write-Output '    нет CMakeCache в build-kit-portable' }

Write-Output '== 7. свободное место на дисках вывода =='
foreach ($d in 'C:', 'F:', 'E:') {
    $di = Get-PSDrive $d.TrimEnd(':') -ErrorAction SilentlyContinue
    if ($di) { Write-Output ("    {0} свободно: {1:N0} Б" -f $d, $di.Free) }
}
Write-Output '== префлайт окончен =='
