<#
    Снимок процессов стенда и очередей - сохранённым файлом, а не inline -Command:
    экранирование кавычек в bash ломало CIM-фильтр ("Name=\"python.exe\"" превращалось в
    позиционный аргумент), а вывод в кодировке консоли давал нечитаемый текст.
    Только читает; ничего не останавливает.

    Вызов: powershell -NoProfile -ExecutionPolicy Bypass -File probe_stand_processes_2026-11-16.ps1 [>- файл]
#>
param([string]$OutFile = "E:\tmp\stand_procs_1116.txt")

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$lines = [System.Collections.Generic.List[string]]::new()
function Add2([string]$m) { $lines.Add($m) }

Add2("снимок на $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))")
Add2("")
Add2 "=== powershell: планировщики очередей и гейты ==="
$ps1 = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object { [string]$_.CommandLine -like "*glm\scripts*" -or [string]$_.CommandLine -like "*glm/scripts*" -or [string]$_.CommandLine -like "*sync16*" })
foreach ($p in $ps1) {
    $n = ([regex]::Match([string]$p.CommandLine, '([A-Za-z0-9_\-\.]+\.(ps1|py))')).Groups[1].Value
    Add2 ("  pid={0,-6} старт {1}  {2}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'), $n)
}
Add2 ("  всего: {0}" -f $ps1.Count)

Add2 ""
Add2 "=== python-носители съёмки (grid16 / live_* / needle / code) ==="
$py = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object {
        $cl = [string]$_.CommandLine
        $cl -like "*grid16_run*" -or $cl -like "*live_strata*" -or $cl -like "*live_llama*" -or
        $cl -like "*needle_run*" -or $cl -like "*needle_160k*" -or $cl -like "*code_exec*" -or
        $cl -like "*code_probe*" -or $cl -like "*serve.server*"
    })
foreach ($p in $py) {
    $cl = [string]$p.CommandLine
    $kind = "?"
    if ($cl -like "*grid16_run*--tune*") { $kind = "носитель: подбор" }
    elseif ($cl -like "*grid16_run*--ladder*") { $kind = "носитель: лесенка" }
    elseif ($cl -like "*grid16_run*--report*") { $kind = "носитель: свод" }
    elseif ($cl -like "*grid16_run*") { $kind = "носитель: сетка" }
    elseif ($cl -like "*serve.server*") { $kind = "serve.server" }
    elseif ($cl -like "*live_strata*") { $kind = "живая точка Страта" }
    elseif ($cl -like "*needle*") { $kind = "иглы" }
    elseif ($cl -like "*code_*") { $kind = "кодовая мера" }
    $fam = ([regex]::Match($cl, '--run ([a-z0-9\-]+)')).Groups[1].Value
    $port = ([regex]::Match($cl, '--port (\d+)')).Groups[1].Value
    Add2 ("  pid={0,-6} {1,-20} семейство={2,-13} порт={3,-5} старт {4}" -f `
         $p.ProcessId, $kind, $(if ($fam) { $fam } else { "-" }), $(if ($port) { $port } else { "-" }), `
         $p.CreationDate.ToString('HH:mm:ss'))
}
Add2 ("  всего: {0}" -f $py.Count)

Add2 ""
Add2 "=== движки (страта/llama) ==="
foreach ($nm in @("strata-q36.exe", "strata.exe", "llama-server.exe", "llama.exe")) {
    $rows = @(Get-CimInstance Win32_Process -Filter "Name='$nm'" -ErrorAction SilentlyContinue)
    foreach ($p in $rows) {
        $cl = [string]$p.CommandLine
        $model = ([regex]::Match($cl, '--native\s+(\S+)')).Groups[1].Value
        $ctx = ([regex]::Match($cl, '--max-context\s+(\d+)')).Groups[1].Value
        Add2 ("  pid={0,-6} {1,-17} ctx={2,-8} модель={3} " -f $p.ProcessId, $nm, `
             $(if ($ctx) { $ctx } else { "-" }), $(if ($model) { Split-Path $model -Leaf } else { ($cl.Substring(0, [Math]::Min(70, $cl.Length))) }))
    }
}

Add2 ""
# Прежний список (nvcc/cmake/ninja/cl) молчал на сборке llama по-другому: там работают
# msbuild/link/cc1plus либо gcc/ccache, и прогон выглядел как «сборки нет».
Add2 "=== сборка заказчика (компиляторщики и сборочные метки) - GPU не трогает, сверяем, что жива ==="
$BUILD_NAMES = @("nvcc.exe", "cmake.exe", "ninja.exe", "cl.exe", "msbuild.exe", "link.exe",
                 "ccache.exe", "gcc.exe", "g++.exe", "cc1plus.exe", "make.exe", "ld.exe")
foreach ($nm in $BUILD_NAMES) {
    $rows = @(Get-CimInstance Win32_Process -Filter "Name='$nm'" -ErrorAction SilentlyContinue)
    if ($rows.Count -gt 0) { Add2 ("  {0,-12} процессов {1}" -f $nm, $rows.Count) }
}
$allBuild = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $BUILD_NAMES -contains $_.Name })
Add2 ("  всего компиляторщиков: {0}" -f $allBuild.Count)
$buildPs = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe' or Name='powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object { [string]$_.CommandLine -match 'sync\d{4}|kit5\d\d|pack_kit|cmake\s+--build|ninja\s' })
foreach ($p in $buildPs) {
    Add2 ("  сборка pid={0,-6} старт {1}  {2}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'), `
         ([string]$p.CommandLine).Substring(0, [Math]::Min(130, ([string]$p.CommandLine).Length)))
}
Add2 ("  сборочных планировщиков с меткой: {0}" -f $buildPs.Count)

Add2 ""
Add2 "=== память и видеопамять (причина ложного «свободно» часто в этом) ==="
$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
if ($os) {
    Add2 ("  RAM свободно {0:N1} ГиБ из {1:N1} ГиБ" -f ($os.FreePhysicalMemory / 1MB), ($os.TotalVisibleMemorySize / 1MB))
}
$nv = & nvidia-smi --query-gpu=memory.free,memory.used,utilization.gpu --format=csv,noheader 2>$null
if ($LASTEXITCODE -eq 0) { Add2 ("  GPU: {0}" -f $nv) } else { Add2 "  nvidia-smi недоступен" }

[IO.File]::WriteAllLines($OutFile, $lines, (New-Object Text.UTF8Encoding $true))
foreach ($l in $lines) { Write-Host $l }
