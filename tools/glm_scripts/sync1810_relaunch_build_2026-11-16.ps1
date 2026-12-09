#requires -Version 7
<#
    sync1810_relaunch_build_2026-11-16.ps1 - второй цикл, шаг 2 после общей остановки.
    Режимы: -SelfTest (самотест на подставном входе), -DryRun (только префлайт), -Go (префлайт + пуск сборки).
    Префлайт обязан различать причины отказа и не врать: сборку поднимаем только когда
    (1) нет чужих движков/серверов, (2) нет компиляторов, (3) RAM свободна >8 ГиБ, (4) F: >20 ГиБ,
    (5) дерево объектов на месте (инкрементальность), (6) носитель сборки существует.
#>
param([switch]$SelfTest, [switch]$DryRun, [switch]$Go)

$Build  = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\sync1636_step2_build_2026-11-16.ps1'
$ObjDir = 'F:\tmp\sync1636-build-strata'
$Log    = 'E:\tmp\sync1636\relaunch.log'
New-Item -ItemType Directory -Force -Path (Split-Path $Log) | Out-Null

function Say([string]$m) { $line = ('{0:HH:mm:ss} {1}' -f (Get-Date), $m); Write-Host $line; Add-Content -LiteralPath $Log -Value $line -Encoding UTF8 }

function Get-Checks {
    $c = @{}
    $c.compilers = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(nvcc|cicc|ptxas|cl|link)\.exe$' }).Count
    # чужие движки: любой сервер/инжин из дерева стенда или llama-server
    $c.engines = @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^(strata-q36|strata|llama-server)\.exe$' -or $_.CommandLine -match 'serve\.server' }).Count
    # свои/чужие носители синка и очередей съёмок
    $c.carriers = @(Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -match 'sync1636|kit502|queue_|ladder' }).Count
    $os = Get-CimInstance Win32_OperatingSystem
    $c.freeGiB = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
    $c.diskF = [math]::Round((New-Object System.IO.DriveInfo('F:')).AvailableFreeSpace / 1GB, 1)
    $c.objFiles = if (Test-Path -LiteralPath $ObjDir) { @(Get-ChildItem -LiteralPath $ObjDir -Recurse -File -ErrorAction SilentlyContinue).Count } else { -1 }
    $c.buildExists = Test-Path -LiteralPath $Build
    return $c
}

function Get-Verdict($c) {
    $fail = 0
    if ($c.compilers -gt 0) { Say ("  ОТКАЗ: компиляторов {0} - прошлый прогон не снят" -f $c.compilers); $fail++ }
    if ($c.engines -gt 0)   { Say ("  ОТКАЗ: движков/серверов {0} - карта занята, сборку не поднимаем" -f $c.engines); $fail++ }
    if ($c.carriers -gt 0)  { Say ("  ОТКАЗ: носителей очередей/синка {0} - есть живой прогон" -f $c.carriers); $fail++ }
    if ($c.freeGiB -lt 8)   { Say ("  ОТКАЗ: свободно RAM {0} ГиБ (<8) - память держит чужой прогон" -f $c.freeGiB); $fail++ }
    if ($c.diskF -lt 20)    { Say ("  ОТКАЗ: на F: свободно {0} ГиБ (<20)" -f $c.diskF); $fail++ }
    if ($c.objFiles -lt 0)  { Say ("  ОТКАЗ: нет дерева объектов {0} - инкрементальность невозможна" -f $ObjDir); $fail++ }
    if (-not $c.buildExists){ Say ("  ОТКАЗ: нет носителя сборки {0}" -f $Build); $fail++ }
    return $fail
}

if ($SelfTest) {
    # саботаж-контроль: вердикт обязан отличать «карта занята» от «нет дерева объектов»
    Say '=== SelfTest: три саботированных входа ==='
    $a = Get-Checks; $a.engines = 1
    $b = Get-Checks; $b.objFiles = -1
    $d = Get-Checks; $d.freeGiB = 2
    foreach ($pair in @(@('занятая карта', $a), @('нет объектов', $b), @('мало RAM', $d))) {
        $f = Get-Verdict $pair[1]
        Say ("  вход «{0}»: отказов {1} (ожидаем >0)" -f $pair[0], $f)
        if ($f -lt 1) { Say '  SelfTest ПРОВАЛ: мера не отличает причину'; exit 1 }
    }
    Say 'SelfTest OK'
    exit 0
}

Say '=== префлайт перед пуском сборки ==='
$c = Get-Checks
Say ("  компиляторы {0} | движки/серверы {1} | носители очередей {2}" -f $c.compilers, $c.engines, $c.carriers)
Say ("  свободно RAM {0} ГиБ | F: {1} ГиБ | объектов в дереве {2} | носитель сборки {3}" -f $c.freeGiB, $c.diskF, $c.objFiles, $c.buildExists)
$fail = Get-Verdict $c
if ($fail -gt 0) { Say ("ИТОГ: префлайт красный, отказов {0} - сборку НЕ поднимаем" -f $fail); exit 1 }
Say '  префлайт зелёный'
if ($DryRun) { Say 'DryRun: пуск не выполнен'; exit 0 }
if (-not $Go) { Say 'Нужен явный -Go (или -DryRun/-SelfTest)'; exit 2 }

Say '=== пуск шага 2: полная сборка kit502 (инкрементально) ==='
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = 'C:\Program Files\PowerShell\7\pwsh.exe'
$psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $Build
$psi.WorkingDirectory = 'E:\tmp\sync1636'
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$p = [System.Diagnostics.Process]::Start($psi)
$outFile = 'E:\tmp\sync1636\relaunch-build.out'
$errFile = 'E:\tmp\sync1636\relaunch-build.err'
Register-ObjectEvent -InputObject $p -EventName OutputDataReceived -Action {
    if ($EventArgs.Data) { Add-Content -LiteralPath 'E:\tmp\sync1636\relaunch-build.out' -Value $EventArgs.Data -Encoding UTF8 }
} | Out-Null
Register-ObjectEvent -InputObject $p -EventName ErrorDataReceived -Action {
    if ($EventArgs.Data) { Add-Content -LiteralPath 'E:\tmp\sync1636\relaunch-build.err' -Value $EventArgs.Data -Encoding UTF8 }
} | Out-Null
$p.BeginOutputReadLine(); $p.BeginErrorReadLine()
Say ("  поднята сборка pid {0}; журнал стадий - F:\tmp\sync1636-build-strata\..\build-strata.log, свод - {1}" -f $p.Id, $outFile)
Say ("ПУСК ГОТОВ: сборка идёт, pid {0}" -f $p.Id)
