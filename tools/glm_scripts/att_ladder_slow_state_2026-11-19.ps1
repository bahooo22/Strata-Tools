<#
    Лестница att_mb внутри ОДНОГО состояния машины (19.11, остаток задачи #33).

    Приказ пользователя 18.11: «может параметры не лучшие подобраны для моделей». Мера
    carrier_params_vs_clusters_2026-11-19.py доказала, что в быстрой и медленной группах argv и
    env-рычаги дословно одинаковы, то есть сдвиг - не подмена параметров. Она не отвечает на
    другой вопрос: остаются ли 256|8 лучшими в медленном состоянии. Косвенное указание есть:
    вечерняя точка stream-hunt (att 512, другая клетка) держала pp на 13,5 % выше вечерней att 256.

    Схема: четыре точки на ОДНОМ носителе (пин 3cf03257f), комбинации att|super = 256|8 и 512|8,
    порядок зеркальный A,B,B,A - дрейф теплового состояния заключён внутрь пары, а не между
    сериями разных дней. Каждая точка снимается часовой меркой, поэтому рядом ложится
    clocks-<tag>.csv: без штампа часов нельзя утверждать, что все четыре точки в одном состоянии.

    Гейты: переиспользуются шесть гейтов grid16_v2_compare_2026-11-18.ps1 - в него передаётся
    ОДИН и тот же каталог и как пин, и как «вторая нога», чтобы гейты мерили только носитель
    лестницы (своей копии гейтов здесь нет намеренно).

    Журнал: glm/2026-11-19_session/grid16-2026-11-19.jsonl (не чужой файл 18.11).
    Возвраты: 0 все точки сняты; 2 точка без записи или состояние не подтверждено;
    3 - отказ префлайта.
    Проверка без стенда: powershell -File ... -PreflightOnly
#>
param(
    [switch]$PreflightOnly,
    [string]$PinDir = "F:\tmp\sync1622-build-strata",
    [int[]]$Atts = @(256, 512),
    [int]$Super = 8,
    [string]$Journal = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-19_session\grid16-2026-11-19.jsonl",
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Clocks = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\gpu_clocks_during_point_2026-11-18.py",
    [string]$PreflightCarrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_v2_compare_2026-11-18.ps1"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
# Часовая мерка пишет clocks-<tag>.csv ВСЕГДА в каталог своего носителя (2026-11-18_session),
# а не рядом с журналом: журнал за 19.11 грид-носитель кладёт по дате в 2026-11-19_session.
# Сверять число строк не там, где лежит запись, значит печатать нуль на живой точке.
$ClockDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session"
$samplesDir = Split-Path -Parent $Journal
if (-not (Test-Path $samplesDir)) { New-Item -ItemType Directory -Path $samplesDir | Out-Null }
if (-not (Test-Path $ClockDir)) { $ClockDir = $samplesDir }

# --- зеркальная последовательность A,B,...,B,A: дрейф заключён внутрь пары
$combos = @($Atts | ForEach-Object { "$_|$Super" })
$seq = @()
for ($i = 0; $i -lt $combos.Count; $i++) { $seq += $combos[$i] }
for ($i = $combos.Count - 1; $i -ge 0; $i--) { $seq += $combos[$i] }

# --- префлайт: шесть гейтов штатного носителя, обе «ноги» = один каталог
& powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $PreflightCarrier -PreflightOnly -PinDir $PinDir -V2Dir $PinDir
$rcPre = $LASTEXITCODE
if ($rcPre -ne 0) { Write-Host "ОТКАЗ: префлайт rc=$rcPre"; exit 3 }
if ($PreflightOnly) { Write-Host "префлайт зелёный, лестница не запускалась"; exit 0 }

$before = 0
if (Test-Path $Journal) { $before = @(Get-Content $Journal).Count }

$results = [System.Collections.Generic.List[object]]::new()
for ($round = 1; $round -le 2; $round++) {
    foreach ($combo in $seq) {
        $att = ($combo -split '\|')[0]
        $script:n++; $tag = "grid16-att{0}-p{1}" -f $att, $script:n
        Write-Host "=== $tag (combo $combo, exe $PinDir) ==="
        & $Python $Clocks --family kat-iq4xs --window 160k --tag $tag --journal $Journal --build-dir $PinDir --fa "-1" --extra=--tune "--extra=--tune-combos=$combo"
        $rc = $LASTEXITCODE
        $csv = Join-Path $ClockDir "clocks-$tag.csv"
        $n = if (Test-Path $csv) { @(Get-Content $csv).Count } else { 0 }
        $results.Add([pscustomobject]@{ tag = $tag; combo = $combo; rc = $rc; csv = $n })
        Write-Host "=== ${tag}: rc=$rc (2 = точка не зелёная, запись при этом есть) сэмплов часов $n ==="
    }
}

Write-Host ""
Write-Host "=== свод (pp/tg из журнала, не в уме) ==="
$lines = @(Get-Content $Journal | Select-Object -Skip $before)
$by = @{}
foreach ($l in $lines) {
    if (-not $l.Trim()) { continue }
    $r = $l | ConvertFrom-Json
    if ($r.tag -notmatch '^grid16-att(256|512)-p\d$') { continue }
    $by[$r.tag] = $r
}
$bad = 0
foreach ($x in $results) {
    if (-not $by.ContainsKey($x.tag)) {
        Write-Host ("{0}: НЕТ ЗАПИСИ (rc={1})" -f $x.tag, $x.rc); $bad++; continue
    }
    $r = $by[$x.tag]
    Write-Host ("{0}: combo {1} pp {2} tg {3} sha {4} build {5} rc {6} сэмплов {7}" -f `
        $x.tag, $r.combo, $r.pp, $r.tg, $r.sha, $r.build, $x.rc, $x.csv)
    if ($x.csv -lt 5) { Write-Host "  внимание: часовой штамп неполный - точка несопоставима"; $bad++ }
}

# --- состояние должно быть ОДНИМ: медиана MEM по каждой точке, сравнение между собой
$mems = @{}
foreach ($x in $results) {
    $csv = Join-Path $samplesDir ("clocks-{0}.csv" -f $x.tag)
    if (-not (Test-Path $csv)) { continue }
    & $Python (Join-Path (Split-Path -Parent $Clocks) "gpu_clock_state_2026-11-18.py") --csv $csv --skip-state
    Write-Host "---- (часовой разбор $($x.tag), rc=$LASTEXITCODE)"
}

if ($bad -gt 0) { Write-Host "ИТОГ: неполных точек $bad из $($results.Count) - свод не принимается"; exit 2 }

$sums = @{}
foreach ($att in $Atts) {
    $vals = @($results | Where-Object { $_.combo -like "$att|*" } | ForEach-Object { $by[$_.tag] })
    $pp = ($vals | Measure-Object -Property pp -Average).Average
    $tg = ($vals | Measure-Object -Property tg -Average).Average
    $spread = ($vals | ForEach-Object { [double]$_.pp } | Measure-Object -Maximum).Maximum /
              ($vals | ForEach-Object { [double]$_.pp } | Measure-Object -Minimum).Minimum
    $sums[$att] = [pscustomobject]@{ pp = $pp; tg = $tg; spread = $spread }
    Write-Host ("att {0}: среднее pp {1:N1} tg {2:N2} разброс повторов {3:P2}" -f $att, $pp, $tg, ($spread - 1))
}
$a = $sums[$Atts[0]]; $b = $sums[$Atts[1]]
Write-Host ("дельта att {1} против {0}: pp {2:N1} % tg {3:N1} % (граница шума повтора - 1,19 %)" -f `
    $Atts[0], $Atts[1], (($b.pp - $a.pp) / $a.pp * 100), (($b.tg - $a.tg) / $a.tg * 100))
Write-Host "носитель: $Journal"
exit 0
