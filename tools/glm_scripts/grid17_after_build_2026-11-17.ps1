<#
    Сборка -> приёмка -> контрольный замер -> переключение носителя -> подъём рамки.

    Зачем одним носителем: сборка Страты идёт долго (MMQ-объекты), и ждать её вручную значит
    потерять вечер. Скрипт ждёт сам, но НЕ принимает сборку на веру: exe обязан быть перелинкован
    (mtime новее старта скрипта), иначе это вердикт «сборка не дала движка», а не повод снимать.

    Контрольный замер - решение пользователя 16.11: «сетку снимай на том же движке, что делала,
    или сделай контрольный замер на старом и новом; если новый лучше - на новом». Мерка своя не
    пишется: вызывается engine_compare_2026-11-16.py с --builds (две сборки), а переключение
    делается только по её же строке «применить: ... --strata <путь>» через set_build_dir.

    Рамку поднимает очередь 12 составом из ЧЕТЫРЁХ семейств с D: (heretic-q4km исключён: модель
    на G: HDD, числа несопоставимы с SSD-семействами - указание пользователя 17.11).

    Вызов:  powershell -File grid17_after_build_2026-11-17.ps1
    Сборка уже готова: ... -BuildDone   (ожидание перелинковки пропускается, наличие exe меряется)
    Без стенда: ... -DryRun
    Коды:   0 - рамка поднята, 1 - сборка/приёмка/замер не состоялись, 2 - проверка не состоялась.
#>
param(
    [string]$NewBuild = "C:\Projects\Strata-3060Ti\engine\build-kit-portable",
    [string]$RefBuild = "F:\tmp\sync1636-build-strata",
    [string]$Sess = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session",
    [string]$Scripts = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts",
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$FamsCsv = "heretic-q5km,huihui-q5km,kat-q5km,kat-iq4xs",
    [string]$Family = "huihui-q5km",
    [string]$Window = "64k",
    [int]$Reps = 2,
    [int]$WaitHours = 3,
    [int]$ProbeSec = 60,
    [switch]$BuildDone,
    [switch]$DryRun
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$log = Join-Path $Sess "grid17-after-build.log"
$report = Join-Path $Sess "grid17-after-build-report.md"
$t0 = Get-Date
$exe = Join-Path $NewBuild "strata-q36.exe"
$cmpLog = Join-Path $Sess "engine-compare-2026-11-17.log"
$cmpJsonl = Join-Path $Sess "engine-compare-2026-11-17.jsonl"
$lines = [System.Collections.Generic.List[string]]::new()

function Log([string]$Message) {
    Add-Content -LiteralPath $log -Encoding utf8 -Value $Message
    Write-Host $Message
    $lines.Add($Message)
}

function Get-ToolchainCount {
    $names = @("nvcc", "cicc", "ptxas", "cl", "cmake", "ninja", "link", "nvcc_frontend")
    $n = 0
    foreach ($nm in $names) {
        $n += @(Get-Process -Name $nm -ErrorAction SilentlyContinue).Count
    }
    return $n
}

if (-not (Test-Path -LiteralPath $Sess)) { New-Item -ItemType Directory -Path $Sess | Out-Null }
Log ""
Log ("=== после сборки: старт {0} ===" -f $t0.ToString('yyyy-MM-dd HH:mm:ss'))
Log ("  новая сборка: {0}" -f $NewBuild)
Log ("  эталон:       {0}" -f $RefBuild)
Log ("  состав рамки: {0}" -f $FamsCsv)

if ($DryRun) {
    Log "  DRY: жду сборку -> selftest носителя -> engine_compare --builds ref/new -> set_build_dir по вердикту -> очередь 12"
    exit 0
}

# 1. Ждём сборку. Два тихих зонда подряд отсекают паузу между вызовами ninja.
#    -BuildDone: сборка уже принята (exe перелинкован прежним прогоном), ждать нечего -
#    но наличие exe и отсутствие компиляторщиков всё равно меряются, а не принимаются на веру.
if ($BuildDone) {
    if (-not (Test-Path -LiteralPath $exe)) { Log "  ОТКАЗ: -BuildDone, а exe нет: $exe"; exit 1 }
    $tcNow = Get-ToolchainCount
    if ($tcNow -gt 0) { Log "  ОТКАЗ: -BuildDone, а компиляторщиков $tcNow - съёмка была бы грязной"; exit 1 }
    Log ("  сборка принята готовой: exe {0} ({1} Б), компиляторщиков 0" -f `
         (Get-Item -LiteralPath $exe).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss'), (Get-Item -LiteralPath $exe).Length)
} else {
$dl = $t0.AddHours($WaitHours)
$idle = 0
$beat = 0
while ($true) {
    $tc = Get-ToolchainCount
    $fresh = (Test-Path -LiteralPath $exe) -and ((Get-Item -LiteralPath $exe).LastWriteTime -gt $t0)
    if ($tc -eq 0) { $idle++ } else { $idle = 0 }
    if ($idle -ge 2) {
        if ($fresh) { Log ("  сборка дала exe: {0} ({1} Б)" -f (Get-Item -LiteralPath $exe).LastWriteTime.ToString('HH:mm:ss'), (Get-Item -LiteralPath $exe).Length); break }
        Log "  ОТКАЗ: компиляторщиков нет, а exe НЕ перелинкован - сборка не дала движка"
        Log ("  exe: {0}" -f $(if (Test-Path -LiteralPath $exe) { (Get-Item -LiteralPath $exe).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss') } else { "НЕТ" }))
        exit 1
    }
    if ([DateTime]::Now -gt $dl) { Log "  ОТКАЗ: сборка не закончилась за $WaitHours ч - рамка не поднята"; exit 1 }
    if ($beat -eq 0 -or ($beat * $ProbeSec) % 600 -eq 0) {
        Log ("      жду сборку: компиляторщиков {0}, тихих зондов {1}, exe свежий {2} (проба {3})" -f $tc, $idle, $fresh, $beat)
    }
    $beat++
    Start-Sleep -Seconds $ProbeSec
}
}

# 2. Приёмка: носитель обязан пройти selftest, иначе любые числа ниже - не мера.
Log ""
Log "=== приёмка носителя сетки ==="
& $Python -X utf8 (Join-Path $Scripts "grid16_run_2026-11-16.py") --selftest *> (Join-Path $Sess "grid17-carrier-selftest.log")
$rcSelf = $LASTEXITCODE
Log ("  selftest носителя: rc={0}" -f $rcSelf)
if ($rcSelf -ne 0) {
    Get-Content -LiteralPath (Join-Path $Sess "grid17-carrier-selftest.log") -Encoding utf8 | Select-Object -Last 12 | ForEach-Object { Log "    | $_" }
    exit 1
}
$kq = Join-Path $NewBuild "strata_kq.dll"
if (Test-Path -LiteralPath $kq) {
    Log ("  strata_kq.dll: {0} ({1} Б)" -f (Get-Item -LiteralPath $kq).LastWriteTime.ToString('yyyy-MM-dd HH:mm'), (Get-Item -LiteralPath $kq).Length)
}

# 3. Контрольный замер двух сборок на одной клетке (чередуется по повторам).
Log ""
Log "=== контрольный замер: эталон против новой сборки ==="
$cmpArgs = @("-X", "utf8", (Join-Path $Scripts "engine_compare_2026-11-16.py"),
             "--builds", "ref1636=$RefBuild,kit1715=$NewBuild",
             "--family", $Family, "--windows", $Window, "--reps", "$Reps", "--out", $cmpJsonl)
& $Python @cmpArgs *> $cmpLog
$rcCmp = $LASTEXITCODE
Log ("  engine_compare: rc={0}, лог {1}" -f $rcCmp, $cmpLog)
Get-Content -LiteralPath $cmpLog -Encoding utf8 | Select-Object -Last 14 | ForEach-Object { Log "    | $_" }
if ($rcCmp -eq 4 -or $rcCmp -eq 2) { Log "  ОТКАЗ: замер не состоялся (стенд занят или сборка недоступна) - рамка не поднята"; exit 1 }
if ($rcCmp -ne 0) { Log "  ОТКАЗ: ни одной годной точки на новой сборке - остаёмся на эталоне, рамка не поднята"; exit 1 }

# 4. Переключение - только по строке самой мерки; своей интерпретации вердикта здесь нет.
$apply = @(Get-Content -LiteralPath $cmpLog -Encoding utf8 | Where-Object { $_ -match '^применить:.*--strata\s+(.+)$' })
if ($apply.Count -gt 0) {
    $winner = $Matches[1].Trim()
    Log ("  победитель НЕ текущая сборка - переключаю носитель на {0}" -f $winner)
    & $Python -X utf8 (Join-Path $Scripts "set_build_dir_2026-11-16.py") --strata $winner *> (Join-Path $Sess "grid17-set-build.log")
    $rcSet = $LASTEXITCODE
    Get-Content -LiteralPath (Join-Path $Sess "grid17-set-build.log") -Encoding utf8 | ForEach-Object { Log "    | $_" }
    if ($rcSet -ne 0) { Log "  ОТКАЗ: носитель путей не переключён - рамка не поднята"; exit 1 }
} else {
    Log "  вердикт мерки: остаёмся на текущей сборке носителя (преимущества новой нет либо она и есть текущая)"
}
& $Python -X utf8 (Join-Path $Scripts "set_build_dir_2026-11-16.py") --show *> (Join-Path $Sess "grid17-build-show.log")
Get-Content -LiteralPath (Join-Path $Sess "grid17-build-show.log") -Encoding utf8 | ForEach-Object { Log "    | $_" }

# 5. Подъём рамки: очередь 12, четыре семьи с D:, обе ноги, --skip-covered внутри носителя.
#    Значение -FamsCsv обязано ехать в кавычках ВНУТРИ одной строки: зонд queue_args_probe
#    (17.11, три способа на настоящей очереди с -Check) измерил, что массив @("-FamsCsv",$FamsCsv)
#    и массив с кавычками у каждого элемента теряют значение - очередь умирает с MissingArgument
#    и состав не печатает. Годен только один способ из трёх.
Log ""
Log "=== подъём очереди 12 ==="
$startOut = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Scripts "start_queues_2026-11-16.ps1") `
    -Names 12 -OutDir $Sess -ExtraArgs @("-FamsCsv `"$FamsCsv`"") 2>&1
$startOut | ForEach-Object { Log "    | $_" }
if (@($startOut | Where-Object { $_ -match 'ОТКАЗ' }).Count -gt 0) {
    Log "  ОТКАЗ: стартер сообщил, что очередь не жива - рамка не поднята"
    exit 1
}
# Живость меряется отдельной меркой, а не словами стартера: PID в рапорте не доказывает съёмку.
Start-Sleep -Seconds 20
$pidsOut = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Scripts "queue_pids_2026-11-16.ps1") 2>&1
$pidsOut | ForEach-Object { Log "    | $_" }
if (@($pidsOut | Where-Object { $_ -match 'совпадений:\s*0' }).Count -gt 0) {
    Log "  ОТКАЗ: мерка живости дала 0 совпадений - очередь 12 не снимает, рамка не поднята"
    exit 1
}

Log ""
Log ("=== итог: часов {0:N2} ===" -f ((Get-Date) - $t0).TotalHours)
$lines | Set-Content -LiteralPath $report -Encoding utf8
exit 0