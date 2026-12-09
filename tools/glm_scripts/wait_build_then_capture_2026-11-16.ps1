#Requires -Version 5.1
<#
    Сторож «сначала сборка, потом прогоны»: ждёт, пока обновление llama/Страты не затихнет,
    записывает окно сборки в файл грязных окон и только потом поднимает мои очереди съёмки.

    Основание (указание пользователя 22:1x): «сейчас собирается ллама обновление» плюс действующее
    «у тебя приоритет (обновление серверов важнее, прогоны - после обновлений!)». Съёмка под
    компилятором уже стоила вечера четырёх клеток heretic-q4km (окна 14:40-15:13 и 15:29-16:42
    свод отсеял как ГРЯЗЬ), поэтому прогон под чужой сборкой - не «медленнее», а «не измерение».

    Почему НЕ только по процессам. Прежняя мерка смотрела nvcc/cmake/ninja/cl и на сборке llama
    молчала: сборка может идти в контейнере или WSL, где Windows не видит cc1plus, а компиляторщики
    мелькают между шагами. Функциональный признак - запись в дерево сборки: если за последние
    -QuietSec секунд ни один файл в наблюдаемых корнях не изменён, сборка не пишет, значит
    сборочные шаги закончились. Отсюда два независимых сигнала, оба обязательны:

      1. ноль компиляторщиков (nvcc/cmake/ninja/cl/msbuild/link/ccache/gcc/g++/cc1plus/make/ld)
         и ноль планировщиков с меткой sync##### / kit5## / pack_kit / cmake --build / ninja;
      2. нет файлов, изменённых позже «сейчас - QuietSec», в корнях C:\Projects\Strata-3060Ti
         (движки и llama-kit) и F:\tmp (готовые сборки sync*-build-*).

    Оба сигнала должны продержаться -CalmProbes подряд опросов (по умолчанию 5 по 60 с = 5 мин).

    Что скрипт делает по закрытии окна:
      - дописывает в E:\tmp\grid16\build-windows.txt строку НАЧАЛО..КОНЕЦ с комментарием (носитель
        grid16_run_2026-11-16.py читает этот файл и отсеивает снимки окна из медиан, гейт
        selftest windows_file_extends_dirty);
      - вызывает relaunch_sleepers_2026-11-16.ps1 -Queues 7,6,5,8,9, затем -Queues 2,10;
      - печатает вердикт и код 0.

    Режимы:
      -Check      один снимок состояния (идёт сборка или нет), ничего не писать и не запускать
      -DryRun     тот же цикл, но окно не дописывать и очереди не поднимать
      -NoLaunch   ждать и записать окно, но очереди НЕ поднимать
      -MaxMinutes предельное ожидание (по умолчанию 180); по истечении - exit 2, прогоны НЕ стартуют

    Коды: 0 - окно закрыто, очереди подняты; 2 - ожидание истекло или старт не состоялся;
          3 - при -Check сборка идёт.
#>
param(
    [int]$IntervalSec = 60,
    [int]$QuietSec = 180,
    [int]$CalmProbes = 5,
    [int]$MaxMinutes = 180,
    [switch]$Check,
    [switch]$DryRun,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$scripts = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$logDir  = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$log     = Join-Path $logDir "wait-build-then-capture.log"
$winFile = "E:\tmp\grid16\build-windows.txt"
$roots   = @("C:\Projects\Strata-3060Ti", "F:\tmp")
$SKIPDIR = @('.git', 'node_modules', '__pycache__', '.venv', 'vcpkg')
$BUILD_NAMES = @("nvcc.exe", "cmake.exe", "ninja.exe", "cl.exe", "msbuild.exe", "link.exe",
                 "ccache.exe", "gcc.exe", "g++.exe", "cc1plus.exe", "make.exe", "ld.exe")

# Log печатает и пишет; строку собирать ВСЕГДА в скобках - Log "текст {0}" -f $x не форматирует,
# а печатает литерал {0} (тот же дефект, что в model_locate_2026-11-16.ps1).
function Log([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date).ToString('HH:mm:ss'), $Message
    Add-Content -LiteralPath $log -Encoding utf8 -Value $line
    Write-Host $line
}

# Метка чужой сборки/обновления. Исключения обязательны: командная строка МОЕГО движка содержит
# путь эталонной сборки F:\tmp\sync1622-build-strata\..., а носителя - путь E:\tmp\grid16, то есть
# без фильтра regex 'sync\d{4}' считал бы мою же съёмку чужой сборкой и не дал бы стартовать
# никогда (тот же класс дефекта, что взаимная метка в очередях).
$MY_MARKS = @('sync1622-build', 'grid16', 'queue_', 'relaunch_sleepers', 'wait_build_then_capture',
              'probe_stand', 'probe_q4km', 'stop_all_queues', 'model_locate', 'live_strata.py',
              'needle_run', 'needle_160k', 'code_exec_', 'coder_grid_', 'stand_probe')
function Is-BuildMark([string]$Cmd) {
    foreach ($m in $MY_MARKS) { if ($Cmd -like "*$m*") { return $false } }
    return ($Cmd -match 'sync\d{4}|kit5\d\d|pack_kit|cmake\s+--build|ninja\s')
}

# Самый свежий mtime по наблюдаемым корням + число компиляторщиков. .git и сборки пакетов
# вырезаны: там mtime тикает от любых операций git и установки пакетов, к сборке не относится.
function Get-BuildActivity {
    $t0 = Get-Date
    $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $BUILD_NAMES -contains $_.Name })
    $marked = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe' or Name='powershell.exe'" `
        -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessId -ne $PID -and (Is-BuildMark ([string]$_.CommandLine)) })
    $newest = [DateTime]::MinValue; $newestPath = ''
    $walked = 0
    foreach ($r in $roots) {
        if (-not (Test-Path -LiteralPath $r)) { continue }
        $stack = New-Object System.Collections.Generic.Stack[string]
        $stack.Push($r)
        while ($stack.Count -gt 0) {
            $dir = $stack.Pop()
            try { $files = @([System.IO.Directory]::GetFiles($dir)) } catch { $files = @() }
            $walked += $files.Count
            foreach ($f in $files) {
                try { $w = [System.IO.File]::GetLastWriteTimeUtc($f) } catch { continue }
                if ($w -gt $newest) { $newest = $w; $newestPath = $f }
            }
            try { $subs = @([System.IO.Directory]::GetDirectories($dir)) } catch { $subs = @() }
            foreach ($s in $subs) {
                if ($SKIPDIR -contains (Split-Path $s -Leaf)) { continue }
                $stack.Push($s)
            }
        }
    }
    if ($newest -eq [DateTime]::MinValue) { $newest = (Get-Date).ToUniversalTime().AddYears(-1) }
    $ageSec = [int](((Get-Date).ToUniversalTime() - $newest).TotalSeconds)
    return [pscustomobject]@{
        Compilers    = $procs.Count; Marked = $marked.Count
        NewestUtc    = $newest; NewestAgeSec = $ageSec; NewestPath = $newestPath
        Walked       = $walked; WalkSec = [Math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
        Quiet        = ($procs.Count -eq 0 -and $marked.Count -eq 0 -and $ageSec -gt $QuietSec)
    }
}

$a = Get-BuildActivity
# Скобки ВОКРУГ склейки обязательны: оператор -f младше конкатенации, и без скобок он форматировал
# только вторую строку - в лог печатались литералы {0}..{3} (замер 22:18).
Log ((  "снимок: компиляторщиков {0}, планировщиков с меткой {1}; обход {2} файлов за {3} с; " +
        "свежайшая запись {4} с назад - {5}") -f
     $a.Compilers, $a.Marked, $a.Walked, $a.WalkSec, $a.NewestAgeSec, $a.NewestPath)

if ($Check) {
    if ($a.Quiet) { Log "ВЕРДИКТ: сборки нет - прогоны можно поднимать"; exit 0 }
    Log ("ВЕРДИКТ: сборка идёт (процессы {0}, метки {1}, запись моложе {2} с) - прогоны НЕ поднимать" -f
         $a.Compilers, $a.Marked, $QuietSec)
    exit 3
}

# Начало окна: если сборка уже шла до старта сторожа - по самому свежему изменению, иначе с сейчас.
$startUtc = if ($a.Quiet) { (Get-Date).ToUniversalTime() } else { $a.NewestUtc }
Log ("=== сторож: ждать тишины {0} опросов по {1} с, окно начинаю с {2} ===" -f
     $CalmProbes, $IntervalSec, $startUtc.ToLocalTime().ToString('yyyy-MM-dd HH:mm:ss'))

$deadline = (Get-Date).AddMinutes($MaxMinutes)
$calm = 0
$polls = 0
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds $IntervalSec
    $polls++
    $a = Get-BuildActivity
    if ($a.Quiet) {
        $calm++
        Log ("  тихо {0}/{1} (запись моложе {2} с назад, обход {3} файлов за {4} с)" -f
             $calm, $CalmProbes, $a.NewestAgeSec, $a.Walked, $a.WalkSec)
    } else {
        if ($calm -gt 0) { Log ("  тишина сорвалась на опросе {0} - счётчик обнулён" -f $polls) }
        $calm = 0
        Log ("  сборка идёт: компиляторщиков {0}, меток {1}, запись {2} с назад - {3}" -f
             $a.Compilers, $a.Marked, $a.NewestAgeSec, $a.NewestPath)
        if ($a.NewestUtc -lt $startUtc) { $startUtc = $a.NewestUtc }
    }
    if ($calm -ge $CalmProbes) { break }
}

if ($calm -lt $CalmProbes) {
    Log ("=== ИТОГ: ожидание {0} мин истекло, тишина не сложилась ({1}/{2}) - прогоны НЕ подняты ===" -f
         $MaxMinutes, $calm, $CalmProbes)
    exit 2
}

$endUtc = (Get-Date).ToUniversalTime()
$startLocal = $startUtc.ToLocalTime().ToString('yyyy-MM-ddTHH:mm:ss')
$endLocal = $endUtc.ToLocalTime().ToString('yyyy-MM-ddTHH:mm:ss')
$comment = "# сторож wait_build_then_capture: сборка обновления llama/Страты; съёмка продолжена " +
           "после тишины в $CalmProbes опросов по $IntervalSec с"
$line = "$startLocal..$endLocal  $comment"
Log ("сборка заняла {0:N1} мин (окно {1} .. {2})" -f
     (($endUtc - $startUtc).TotalMinutes), $startLocal, $endLocal)

if ($DryRun -or $NoLaunch) {
    $mode = if ($DryRun) { "DryRun" } else { "NoLaunch" }
    Log ("режим {0}: окно в файл НЕ дописано, очереди НЕ подняты" -f $mode)
    Log "=== ИТОГ: сборка затихла; ручным запуском очередей решать мне ==="
    exit 0
}

Add-Content -LiteralPath $winFile -Encoding utf8 -Value $line
Log ("окно записано в {0} : {1} .. {2}" -f $winFile, $startLocal, $endLocal)

Log "=== поднимаю очереди 7,6,5,8,9 (подбор coder, llama-подбор, иглы, код, лесёнки) ==="
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $scripts "relaunch_sleepers_2026-11-16.ps1") -Queues "7,6,5,8,9" 2>&1 | ForEach-Object { Log ("  | {0}" -f $_) }
$rc1 = $LASTEXITCODE
Log "=== затем очереди heretic-q4km: 2 (пересъём best-осей) и 10 (приоритетная лесёнка) ==="
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $scripts "relaunch_sleepers_2026-11-16.ps1") -Queues "2,10" 2>&1 | ForEach-Object { Log ("  | {0}" -f $_) }
$rc2 = $LASTEXITCODE

Log ("=== ИТОГ: окно {0} .. {1}; очереди 7/6/5/8/9 rc={2}, очереди 2/10 rc={3} ===" -f
     $startLocal, $endLocal, $rc1, $rc2)
if ($rc1 -eq 0 -and $rc2 -eq 0) { exit 0 }
exit 2
