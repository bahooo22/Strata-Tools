# Где реально живёт сборка v2 (18.11 r3): командные строки процессов + оба кандидата дерева + носитель build-dir.
$ErrorActionPreference = 'Continue'

Write-Host '=== командные строки живой компиляции ==='
foreach ($n in 'cmake', 'ninja') {
    Get-CimInstance Win32_Process -Filter "Name='$n.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
        Write-Host ("[$n] " + $_.CommandLine)
    }
}
Write-Host '=== кто держит ninja: рабочий каталог процесса ==='
Get-Process -Name ninja -ErrorAction SilentlyContinue | ForEach-Object {
    try { Write-Host ('ninja pid=' + $_.Id) } catch { }
}
Get-CimInstance Win32_Process -Filter "Name='cl.exe'" -ErrorAction SilentlyContinue | Select-Object -First 2 | ForEach-Object {
    $cl = $_.CommandLine
    if ($cl.Length -gt 260) { $cl = $cl.Substring(0, 260) + ' …' }
    Write-Host ('cl: ' + $cl)
}

foreach ($bd in 'C:\Projects\Strata-3060Ti\engine\build-api-v2', 'C:\Projects\Strata-3060Ti\engine-v2\build-api-v2') {
    Write-Host ('=== дерево ' + $bd + ' ===')
    if (-not (Test-Path $bd)) { Write-Host '  нет на диске'; continue }
    $cache = Join-Path $bd 'CMakeCache.txt'
    if (Test-Path $cache) {
        foreach ($k in 'CMAKE_HOME_DIRECTORY', 'STRATA_MMQ_TQ_OVERLAY', 'STRATA_MMQ_API_V2', 'CMAKE_CUDA_ARCHITECTURES') {
            $m = Select-String -Path $cache -Pattern "^$k" | Select-Object -First 1
            Write-Host ('  кэш ' + $k + ': ' + $(if ($m) { $m.Line } else { 'нет строки' }))
        }
    } else { Write-Host '  CMakeCache НЕТ' }
    $ninja = Join-Path $bd 'build.ninja'
    if (Test-Path $ninja) {
        $rules = @(Select-String -Path $ninja -Pattern 'FLAGS = ' | ForEach-Object { $_.Line } | Where-Object { $_ -match 'std:c\+\+' })
        $o2 = @($rules | Where-Object { $_ -match '/O2' })
        Write-Host ('  build.ninja: CXX-правил=' + $rules.Count + ' с /O2=' + $o2.Count + ' mtime=' + (Get-Item $ninja).LastWriteTime.ToString('dd.MM HH:mm:ss'))
        $tq = @(Get-ChildItem $bd -Recurse -Filter 'mmq-instance-tq*' -ErrorAction SilentlyContinue)
        Write-Host ('  файлов mmq-instance-tq=' + $tq.Count)
    } else { Write-Host '  build.ninja НЕТ' }
    $objs = @(Get-ChildItem $bd -Recurse -Filter *.obj -ErrorAction SilentlyContinue)
    Write-Host ('  obj=' + $objs.Count)
    foreach ($f in @(Get-ChildItem $bd -Recurse -Include strata.exe, strata-q36.exe, strata_kq.dll -ErrorAction SilentlyContinue)) {
        Write-Host ('  артефакт ' + $f.Name + ' ' + $f.Length + ' Б ' + $f.LastWriteTime.ToString('dd.MM HH:mm:ss'))
    }
}

Write-Host '=== ветки/состояние дерева движка ==='
foreach ($repo in 'C:\Projects\Strata-3060Ti\engine', 'C:\Projects\Strata-3060Ti\engine-v2') {
    if (Test-Path $repo) {
        Write-Host ($repo + ' -> ' + (& 'C:\Program Files\Git\mingw64\bin\git.exe' -C $repo rev-parse --abbrev-ref HEAD 2>&1) + ' ' + (& 'C:\Program Files\Git\mingw64\bin\git.exe' -C $repo log -1 --format='%h %s' 2>&1))
    }
}
Write-Host '=== носитель пути сборок для сетки ==='
$p = 'E:\tmp\grid16\build-dir.txt'
if (Test-Path $p) { Get-Content $p | ForEach-Object { Write-Host ('  ' + $_) } } else { Write-Host '  файла нет' }
Write-Host '=== git worktree list (engine) ==='
& 'C:\Program Files\Git\mingw64\bin\git.exe' -C 'C:\Projects\Strata-3060Ti\engine' worktree list 2>&1 | ForEach-Object { Write-Host ('  ' + $_) }
