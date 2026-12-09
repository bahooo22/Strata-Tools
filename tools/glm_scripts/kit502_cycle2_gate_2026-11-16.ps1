#Requires -Version 5.1
<#
.SYNOPSIS
    Вооружённый пуск шага 2 второго цикла (сборка kit502) по честному окну.

.DESCRIPTION
    Носитель sync1636_step2_build сам в шапке пишет: полный прогон запускать только после сигнала
    «СВОБОДНО». Этот скрипт и есть держатель сигнала и гейт: он НЕ начинает сборку, пока

      (а) не появится файл-сигнал E:\tmp\sync1636-free.signal, ИЛИ
      (б) процессы-носители мер не исчезнут (0 строк) три опроса подряд И свободно не будет
          минимум -RamMinGiB ГиБ RAM.

    Почему гейт нужен: съёмка сетки держит модель 18,7 ГиБ в page cache и по замеру 14:16 на живом
    игле Q4_K_M 160k свободно 0,7 ГиБ RAM. Сборка в такой момент = вытеснение страниц: nvcc упадёт,
    а pp-меры очереди переснимаются заново.

    После сборки прогоняются оба гейта маркеров по НОВЫМ бинарникам и печатаются размеры артефактов.
    sync1640 (живость, GPU) не запускается; F:\tmp\sync1622-build-* и E:\tmp\master.txt не трогаются.

    Коды: 0 - сборка и оба гейта маркеров зелёные; 1 - сборка или гейт не удался;
          2 - проверка не состоялась (зонд, ожидание истекло).
#>
[CmdletBinding()]
param(
    [switch]$Check,
    [double]$RamMinGiB = 12.0,
    [int]$PollSec = 120,
    [int]$MaxWaitMin = 1080,
    [switch]$ForceNow
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$S = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$STORE = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$log = 'E:\tmp\kit502_cycle2_gate.log'
$rep = 'E:\tmp\kit502_cycle2_report.txt'
$signal = 'E:\tmp\sync1636-free.signal'
$Pwsh7 = 'C:\Program Files\PowerShell\7\pwsh.exe'
$Eng = 'C:\Projects\Strata-3060Ti\engine'
$BuildStrata = 'F:\tmp\sync1636-build-strata'
$BuildLlama = 'F:\tmp\sync1636-build-llama'
$BuildLog = 'E:\tmp\sync1636\kit502-local-build.log'

. "$S\stand_probe_2026-11-16.ps1"
$carrierMarks = @(
    'grid16_run_2026-11-16.py', 'live_strata.py', 'needle_run.py', 'needle_160k_256k.py',
    'code_exec_2026-11-16.py', 'code_probe.py', 'apply_best_2026-11-16.py',
    'serve.server', 'llama-server', 'strata-q36.exe'
)

function Say([string]$t) {
    $line = '{0}  {1}' -f (Get-Date -Format 'MM-dd HH:mm:ss'), $t
    Write-Host $line
    [IO.File]::AppendAllText($log, $line + "`r`n", [System.Text.UTF8Encoding]::new($false))
}
function SayR([string]$t) {
    $line = '{0}  {1}' -f (Get-Date -Format 'MM-dd HH:mm:ss'), $t
    Write-Host $line
    [IO.File]::AppendAllText($rep, $line + "`r`n", [System.Text.UTF8Encoding]::new($false))
}
function Get-RamFreeGiB {
    $os = Get-CimInstance Win32_OperatingSystem
    [math]::Round($os.FreePhysicalMemory / 1MB, 1)
}

[IO.File]::WriteAllText($rep, '', [System.Text.UTF8Encoding]::new($false))
SayR "=== шаг 2 второго цикла: гейт и сборка, старт $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="
SayR "ожидание: сигнал $signal ИЛИ (строк носителей 0 x3 и RAM свободно >= $RamMinGiB ГиБ)"

$rowsNow = Get-StandBusyRows -Marks $carrierMarks
$ramNow = Get-RamFreeGiB
if ($null -eq $rowsNow) { SayR "ЗОНД НЕ СОСТОЯЛСЯ (CIM) - на этом проверка не состоялась" }
else { SayR ("сейчас: строк носителей {0}, RAM свободно {1} ГиБ" -f @($rowsNow).Count, $ramNow) }
foreach ($r in @($rowsNow)) { SayR ("  | {0}" -f $r) }

if ($Check) { SayR "режим -Check: сборку НЕ начинаю"; exit 0 }

$free = $false
if ($ForceNow) {
    Say "ForceNow: окно принимаю вручную, сборка сразу"
    $free = $true
} elseif (Test-Path -LiteralPath $signal) {
    Say "файл-сигнал есть, окно принято"
    $free = $true
} else {
    $deadline = (Get-Date).AddMinutes($MaxWaitMin)
    $quiet = 0
    while (-not $free) {
        $rows = Get-StandBusyRows -Marks $carrierMarks
        $ram = Get-RamFreeGiB
        if ($null -eq $rows) {
            $quiet = 0
            Say "зонд не состоялся; RAM свободно $ram ГиБ"
        } else {
            $n = @($rows).Count
            if ($n -eq 0 -and $ram -ge $RamMinGiB) { $quiet++; Say "окно: строк $n, RAM $ram ГиБ (подряд $quiet)" }
            else { $quiet = 0; Say "занято: строк $n, RAM $ram ГиБ" }
            if ($n -eq 0 -and $ram -lt $RamMinGiB) { Say "  носителей нет, но RAM ниже порога $RamMinGiB - ждём" }
        }
        if ($quiet -ge 3) { $free = $true; break }
        if (Test-Path -LiteralPath $signal) { Say "файл-сигнал появился на ожидании"; $free = $true; break }
        if ((Get-Date) -gt $deadline) {
            Say "ожидание истекло ($MaxWaitMin мин) - сборку НЕ начинаю"
            exit 2
        }
        Start-Sleep -Seconds $PollSec
    }
}

Say "=== прогон носителя шага 2 (полный, без -PreflightOnly) ==="
$outRaw = 'E:\tmp\kit502_cycle2_build.out.txt'
$errRaw = 'E:\tmp\kit502_cycle2_build.err.txt'
$p = Start-Process -FilePath $Pwsh7 `
    -ArgumentList @('-NoProfile', '-File', "$S\sync1636_step2_build_2026-11-16.ps1") `
    -WindowStyle Hidden -PassThru -Wait `
    -RedirectStandardOutput $outRaw -RedirectStandardError $errRaw
$rcBuild = $p.ExitCode
Say "sync1636_step2_build rc=$rcBuild"
SayR "1) прогон kit502: rc=$rcBuild"

foreach ($ln in @(@(Get-Content -LiteralPath $BuildLog -Encoding UTF8 -ErrorAction SilentlyContinue) | Select-Object -Last 15)) {
    Say "  лог| $ln"
    SayR "  хвост лога| $ln"
}
if (-not (Test-Path -LiteralPath $BuildLog)) { SayR "  хвост лога: файла $BuildLog нет" }
foreach ($ln in @(Get-Content -LiteralPath $errRaw -ErrorAction SilentlyContinue | Select-Object -Last 5)) {
    SayR "  stderr| $ln"
}

if ($rcBuild -ne 0) {
    SayR "итог: сборка не удалась (rc=$rcBuild), гейт маркеров НЕ прогоняю"
    Copy-Item -LiteralPath $rep -Destination "$STORE\kit502-cycle2-report.txt" -Force
    exit $(if ($rcBuild -eq 2) { 2 } else { 1 })
}

Say "=== гейт маркеров по новым бинарникам ==="
Push-Location $Eng
$py = "$Eng\.venv\Scripts\python.exe"

$env:PYTHONIOENCODING = 'utf-8'
$o = & $py -X utf8 packaging\kit\ci\patch_markers.py --engine strata `
    --bin "$BuildStrata\strata-q36.exe" --bin "$BuildStrata\strata.exe" 2>&1
$rcStrata = $LASTEXITCODE
SayR "2) patch_markers strata rc=$rcStrata"
foreach ($ln in @($o)) { SayR ("   | {0}" -f $ln) }

$o = & $py -X utf8 packaging\kit\ci\patch_markers.py --engine llama `
    --bin "$BuildLlama\bin\ggml-base.dll" --bin "$BuildLlama\bin\ggml-cuda.dll" `
    --bin "$BuildLlama\bin\llama.dll" 2>&1
$rcLlama = $LASTEXITCODE
SayR "3) patch_markers llama rc=$rcLlama"
foreach ($ln in @($o)) { SayR ("   | {0}" -f $ln) }

SayR "4) размеры новых артефактов:"
foreach ($f in @("$BuildStrata\strata-q36.exe", "$BuildStrata\strata.exe", "$BuildStrata\strata_kq.dll",
                 "$BuildLlama\bin\llama-server-impl.dll", "$BuildLlama\bin\ggml-cuda.dll",
                 "$BuildLlama\bin\llama.dll", "$BuildLlama\bin\ggml-base.dll")) {
    if (Test-Path -LiteralPath $f) {
        $it = Get-Item -LiteralPath $f
        SayR ("   {0,12} Б  mtime {1:yyyy-MM-dd HH:mm:ss}  {2}" -f $it.Length, $it.LastWriteTime, $it.Name)
    } else {
        SayR ("   НЕТ ФАЙЛА  {0}" -f $f)
    }
}
Pop-Location

$ok = ($rcStrata -eq 0 -and $rcLlama -eq 0)
SayR "итог: сборка rc=$rcBuild, маркеры strata rc=$rcStrata, llama rc=$rcLlama - $(if ($ok) {'ЗЕЛЁНО'} else {'ЕСТЬ ОТКАЗ'})"
Copy-Item -LiteralPath $rep -Destination "$STORE\kit502-cycle2-report.txt" -Force
if ($ok) { exit 0 } else { exit 1 }
