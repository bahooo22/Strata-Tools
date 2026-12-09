<#
.SYNOPSIS
    Носитель замера «почему та же сборка Страты даёт −35 % между утром и вечером» (задача #33).
.DESCRIPTION
    Проверенные факты, которые объяснять не удалось: один и тот же exe sync1622-build-strata,
    18.11 09:44 - 924,5 pp / 13,9 tg, 18.11 21:28 - 603,7 / 9,2; все поля записи совпадают
    (носитель, комбо, super, att_mb, reserve, cfg точки, prefill 2048, 139 293 токена,
    master_len 430 080, модель с D: SSD), часы вечерней точки полные (MEM 7801 = паспорт),
    attention исключён контролем #32. Единственный живой кандидат - состояние page cache:
    модель 17,8 ГиБ не удерживается в 32 ГиБ RAM, а между съёмками на стенде читали 5+ ГиБ
    при пересборках.

    Схема (одна переменная - прогрет ли кэш; всё остальное идентично):
      cache-w1  тёплый как есть (последняя загрузка модели была 21:28, крупных чтений после не было)
      cache-c1  холодный: перед точкой прочитать 24,76 ГиБ чужого gguf с того же D: SSD
      cache-c2  второй холодный (та же процедура)
      cache-w2  тёплый без вытеснения сразу после холодного (сам прогрелся во время прогона)
    Каждую точку параллельно пишет сэмплер: свободная RAM, кумулятивные жёсткие fault-ы движка,
    чтения тома D:. Рядом ложится clocks-<tag>.csv (штатная часовая мерка).

    Что считается подтверждением: холодные точки воспроизводят ~603/9, а тёплые - ~925/14 при
    скачке жёстких fault-ов и провале свободной RAM. Если холодные и тёплые совпадут - гипотеза
    page cache опровергнута, и искать надо в другом месте (тогда пишется «не подтверждено»).
.PARAMETER PreflightOnly
    Только гейты и план, без GPU.
#>
param([switch]$PreflightOnly)
$ErrorActionPreference = 'Continue'

$py = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
$pinDir = "F:\tmp\sync1622-build-strata"
$clocks = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\gpu_clocks_during_point_2026-11-18.py"
$sampler = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\cache_sampler_2026-11-18.ps1"
$pressure = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\page_pressure_read_2026-11-18.py"
$flagGate = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\cxx_flags_parity_gate_2026-11-18.ps1"
$summary = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session\cache_shift_summary_2026-11-18.py"
$samplesDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session"
$jsonl = Join-Path $samplesDir "grid16-2026-11-18.jsonl"
$model = "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
$victim = "D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q5_K_M.gguf"
$master = "E:\tmp\master.txt"
$pressureLog = "E:\tmp\cache_shift_pressure.jsonl"

$phases = @(
    [pscustomobject]@{tag = 'cache-w1'; evict = $false; why = 'тёплый: модель грузилась в 21:28'},
    [pscustomobject]@{tag = 'cache-c1'; evict = $true;  why = 'холодный после чтения 24,76 ГиБ'},
    [pscustomobject]@{tag = 'cache-c2'; evict = $true;  why = 'второй холодный, та же процедура'},
    [pscustomobject]@{tag = 'cache-w2'; evict = $false; why = 'тёплый после холодного прогона'}
)

Write-Host "=== гейт 1: окно компиляции закрыто ==="
$busy = @(Get-Process nvcc, cl, ninja, cmake -ErrorAction SilentlyContinue)
if ($busy.Count -gt 0) { Write-Host ("ОТКАЗ: активны " + ($busy.Name -join ', ')); exit 3 }
Write-Host 'закрыто'

Write-Host "=== гейт 2: GPU и процессы свободны ==="
$apps = @(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader 2>$null | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
$blocking = @($apps | Where-Object { $_ -match '(?i)strata|llama|ggml|python|bench|probe' })
$utilLine = (nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>$null | Select-Object -First 1)
$memLine = (nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1)
$util = [int](("$utilLine" -replace '[^0-9]', '')); $memUsed = [int](("$memLine" -replace '[^0-9]', ''))
if ($blocking.Count -gt 0 -or $util -gt 10 -or $memUsed -gt 1024) {
    Write-Host ("ОТКАЗ: GPU занят: util=$util % used=$memUsed МиБ блокируют=[$($blocking -join '; ')]"); exit 3
}
Write-Host ("свободно: util=$util % used=$memUsed МиБ")

Write-Host "=== гейт 3: носитель, модель, victim, вход ==="
$need = @(
    (Join-Path $pinDir 'strata-q36.exe'), $model, $victim, $master, $clocks, $sampler, $pressure, $summary
)
foreach ($f in $need) {
    if (-not (Test-Path -LiteralPath $f)) { Write-Host "ОТКАЗ: нет файла $f"; exit 3 }
}
$modelGiB = [math]::Round((Get-Item -LiteralPath $model).Length / 1GB, 2)
$victimGiB = [math]::Round((Get-Item -LiteralPath $victim).Length / 1GB, 2)
$masterBytes = (Get-Item -LiteralPath $master).Length
Write-Host ("модель {0} ГиБ, victim {1} ГиБ, master {2} Б" -f $modelGiB, $victimGiB, $masterBytes)
if ($victimGiB -lt $modelGiB) { Write-Host 'ОТКАЗ: victim меньше модели - вытеснение не доказать'; exit 3 }

Write-Host "=== гейт 4: паритет флагов пин-дерева ==="
& powershell -NoProfile -ExecutionPolicy Bypass -File $flagGate -Tree $pinDir 2>&1 | ForEach-Object { Write-Host "  $_" }
if ($LASTEXITCODE -ne 0) { Write-Host "ОТКАЗ: гейт флагов rc=$LASTEXITCODE"; exit 3 }

Write-Host "=== гейт 5: свободная RAM и объём журнала до старта ==="
$os0 = Get-CimInstance Win32_OperatingSystem
$free0 = [math]::Round($os0.FreePhysicalMemory / 1KB, 1)
Write-Host ("свободно RAM {0} МиБ при модели {1} ГиБ" -f $free0, $modelGiB)
$jstart = if (Test-Path -LiteralPath $jsonl) { @(Get-Content -LiteralPath $jsonl).Count } else { 0 }
Write-Host ("записей в журнале до старта: {0}" -f $jstart)

Write-Host ''
Write-Host '=== план ==='
foreach ($p in $phases) { Write-Host ("  {0}: {1}" -f $p.tag, $p.why) }
if ($PreflightOnly) { Write-Host 'префлайт зелёный, прогон не запущен'; exit 0 }

$rcPhase = @{}
foreach ($p in $phases) {
    Write-Host ''
    Write-Host ("=== {0} ({1}) ===" -f $p.tag, $p.why)
    if ($p.evict) {
        Write-Host ("  вытеснение: чтение {0:N2} ГиБ с D: SSD" -f $victimGiB)
        $t0 = Get-Date
        & $py -X utf8 $pressure --path $victim >> $pressureLog 2>&1
        Write-Host ("  rc={0}, {1:N0} с, итог: {2}" -f $LASTEXITCODE, ((Get-Date) - $t0).TotalSeconds,
            ((Get-Content -LiteralPath $pressureLog -Tail 1)))
        if ($LASTEXITCODE -ne 0) { Write-Host '  внимание: вытеснение не состоялось - точка не будет холодной'; }
    }
    $stopFile = Join-Path $env:TEMP ("cache_stop_" + $p.tag + ".flag")
    Remove-Item -LiteralPath $stopFile -Force -ErrorAction SilentlyContinue
    $csv = Join-Path $samplesDir ("cache-{0}.csv" -f $p.tag)
    $job = Start-Job -ScriptBlock {
        param($s, $o, $st)
        & $s -Out $o -Stop $st -IntervalSec 2
    } -ArgumentList $sampler, $csv, $stopFile
    Write-Host ("  сэмплер: job {0}, csv {1}" -f $job.Id, (Split-Path $csv -Leaf))
    & $py -X utf8 $clocks --family kat-iq4xs --window 160k --tag $p.tag --build-dir $pinDir `
        --fa "-1" --extra=--tune "--extra=--tune-combos=256|8"
    $rcPhase[$p.tag] = $LASTEXITCODE
    New-Item -ItemType File -Path $stopFile -Force | Out-Null
    Wait-Job $job -Timeout 30 | Out-Null
    Receive-Job $job -Keep | Select-Object -First 3 | ForEach-Object { Write-Host "  сэмплер: $_" }
    Remove-Job $job -Force
    $rows = if (Test-Path -LiteralPath $csv) { @(Get-Content -LiteralPath $csv).Count - 1 } else { 0 }
    Write-Host ("  {0}: rc={1}, строк сэмплов {2}" -f $p.tag, $rcPhase[$p.tag], $rows)
}

Write-Host ''
Write-Host '=== сводка меркой (не в уме) ==='
& $py -X utf8 $summary --jsonl $jsonl --dir $samplesDir --phases ($phases.tag -join ',')
Write-Host ("rc_summary={0}" -f $LASTEXITCODE)
exit 0
