# Состояние фонового пересобирания v2-носителя для r3 (18.11 21:xx).
# Пишет: живность компиляции, счётчики объектов, хвост лога, опции кэша, паритет /O2 по build.ninja.
# Возвраты: 0 — сборка жива или готова; 1 — процессов нет и сборка не завершена (нужен разбор).
$ErrorActionPreference = 'Stop'
$bd = 'C:\Projects\Strata-3060Ti\engine\build-api-v2'
$pin = 'F:\tmp\sync1622-build-strata'
$bldLog = 'E:\tmp\moe_v2_build-api-v2_build.log'

$procs = @('ninja', 'cmake', 'cl', 'nvcc', 'cicc', 'ptxas')
$live = foreach ($p in $procs) {
    $n = @(Get-Process -Name $p -ErrorAction SilentlyContinue).Count
    if ($n -gt 0) { "$p=$n" }
}
if ($live) { Write-Host ("ЖИВО: " + ($live -join ' ')) } else { Write-Host "ЖИВО: процессов компиляции нет" }

if (Test-Path $bd) {
    $objs = @(Get-ChildItem $bd -Recurse -Filter *.obj -ErrorAction SilentlyContinue)
    $cus = @(Get-ChildItem $bd -Recurse -Include *.cu.obj, *.cu.obj.d -ErrorAction SilentlyContinue)
    Write-Host ("obj=" + $objs.Count + " cu-объектов(с .d)=" + $cus.Count)
    if ($objs.Count -gt 0) {
        $newest = $objs | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        Write-Host (" newest obj mtime=" + $newest.LastWriteTime.ToString('HH:mm:ss') + " " + $newest.Name)
    }
    $dlls = @(Get-ChildItem $bd -Recurse -Include strata.exe, strata-q36.exe, strata_kq.dll -ErrorAction SilentlyContinue)
    foreach ($f in $dlls) { Write-Host (" артефакт: " + $f.Name + " " + $f.Length + " Б " + $f.LastWriteTime.ToString('dd.MM HH:mm:ss')) }
} else { Write-Host "ОТКАЗ: дерева $bd нет" }

if (Test-Path $bldLog) {
    $li = Get-Item $bldLog
    Write-Host ("build-лог: mtime=" + $li.LastWriteTime.ToString('HH:mm:ss') + " размер=" + $li.Length + " Б")
    $done = @(Select-String -Path $bldLog -Pattern '^\[\d+/\d+\]' | Select-Object -Last 1)
    if ($done) { Write-Host (" последний шаг: " + $done[0].Line) }
    $fail = @(Select-String -Path $bldLog -Pattern 'FAILED|error:' | Select-Object -First 3)
    Write-Host (" FAILED/error:строк=" + @(Select-String -Path $bldLog -Pattern 'FAILED|error:').Count)
    foreach ($x in $fail) { Write-Host ("  " + $x.Line) }
} else { Write-Host "build-лога НЕТ" }

$cache = Join-Path $bd 'CMakeCache.txt'
if (Test-Path $cache) {
    foreach ($k in 'STRATA_MMQ_TQ_OVERLAY', 'STRATA_MMQ_API_V2', 'CMAKE_CUDA_ARCHITECTURES', 'CMAKE_BUILD_TYPE', 'CMAKE_HOME_DIRECTORY') {
        $m = Select-String -Path $cache -Pattern "^$k" | Select-Object -First 1
        Write-Host (" кэш " + $k + ": " + $(if ($m) { $m.Line } else { 'нет строки' }))
    }
}

function Cxx-Parity([string]$tree, [string]$label) {
    $ninja = Join-Path $tree 'build.ninja'
    if (-not (Test-Path $ninja)) { Write-Host ("$label build.ninja НЕТ"); return }
    $rules = @(Select-String -Path $ninja -Pattern 'FLAGS = ' | ForEach-Object { $_.Line } | Where-Object { $_ -match 'std:c\+\+' })
    $o2 = @($rules | Where-Object { $_ -match '/O2' })
    Write-Host ("$label CXX-правил=" + $rules.Count + " с /O2=" + $o2.Count)
    $tq = @(Select-String -Path $ninja -Pattern 'mmq-instance-tq').Count
    Write-Host ("$label упоминаний mmq-instance-tq=" + $tq)
}
Cxx-Parity $bd 'v2-новое:'
Cxx-Parity $pin 'пин:'

if (-not $live -and -not (Test-Path (Join-Path $bd 'strata-q36.exe'))) { exit 1 }
exit 0
