# Сторож «сначала дождаться прогонов, потом сборка».
#
# Основание (указание пользователя 17.11 01:0x: «тогда жди окончания прогонов»). Замер 01:04-01:06:
# очередь 6 ждала стенд с 23:01:27 по 00:17:33, в 00:17:34 начала ПЕРВОЕ из пяти семейств подбора
# llama на 160k и к 01:05 дошла до третьей точки из трёх (ncmoe 29, 32, 26); карта 100 %,
# 7900/8192 МиБ, llama-server PID 20876 с 00:34:23. Обрывать клетку нельзя, поэтому ждём.
#
# Почему НЕ только по процессам движков. Между семействами очередь 6 спит 30 с, движок к тому
# моменту уже снят - по одному «живому движку» стенд выглядел бы свободным в каждой щели, а
# планировщик в это время жив и поднимает следующее семейство. Поэтому занятым считается любое
# из: планировщик очереди, python-носитель, движок, compute-процесс на карте.
#
# Метки очередей собираются ИЗ КАТАЛОГА (тот же принцип, что в queue_pids): ручной список
# ослепил мерку на две очереди и по этому слепому нулю был сделан ложный вывод «очередь 10 умерла».
# Сам этот носитель исключается: его командная строка содержит имена меток из каталога.
#
# Зонд - инлайновый, через stand_probe (дочерний powershell засчитывает себя: правка мерилась
# stand_probe_2026-11-16.ps1 -SelfTest, контроль 1).
#
# Запуск: powershell -File wait_captures_drain_2026-11-17.ps1 [-Check] [-IntervalSec 120]
#         [-CalmProbes 4] [-MaxHours 10]
# Коды: 0 - стенд слился (тихо CalmProbes подряд); 2 - ожидание истекло; 3 - при -Check стенд занят;
#       4 - зонд не состоялся (CIM или nvidia-smi молчат).
# Строки вывода - канон для монитора: «ПРОГОНЫ-ЗАКОНЧЕНЫ ...», «ОЖИДАНИЕ-ИСТЕКЛО ...».

param(
    [int]$IntervalSec = 120,
    [int]$CalmProbes = 4,
    [int]$MaxHours = 10,
    [switch]$Check,
    [switch]$Diag
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$S = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$SESS = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$SESS2 = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session'
. "$S\stand_probe_2026-11-16.ps1"

$queueMarks = @(Get-ChildItem -LiteralPath $S -Filter 'queue_*.ps1' |
    ForEach-Object { $_.Name })
$plannerExtra = @('start_queues_2026-11-16.ps1', 'relaunch_sleepers_2026-11-16.ps1',
                  'wait_build_then_capture_2026-11-16.ps1', 'apply_best_2026-11-16.py')
$carriers = @('grid16_run_2026-11-16.py', 'grid16_summary_2026-11-16.py', 'live_strata.py',
              'needle_run.py', 'needle_160k_256k.py', 'code_exec_2026-11-16.py',
              'coder_grid_2026-11-11.py', 'serve.server')
$marks = @($queueMarks + $plannerExtra + $carriers) | Where-Object { $_ -and ($_ -ne $PSCommandPath) }
$ENG = @('strata-q36.exe', 'strata.exe', 'llama-server.exe', 'llama-cli.exe')

function Say-Compact($a) {
    # Одна строка на опрос: монитор превращает каждую строку stdout в уведомление, а семистрочный
    # отчёт на опрос утонул бы в шумах. Подробный Report - только на смене состава.
    $st = Get-StageStat
    Write-Host ("[{0:HH:mm:ss}] занято: пл {1}, нос {2}, движ {3}, карта {4} | сторож {5}, оболочки {6} | подбор {7} ({8}) {9} | журнал {10}: клеток {11}, подбора {12}, игл {13} | RAM {14} ГиБ" -f
        (Get-Date), $a.Queues, $a.Carriers, $a.Engines, $a.Card, $a.Watch, $a.Harness,
        $st.Fam, $st.FamIdx, $st.Point, $st.Journal, $st.Cells, $st.Tune, $st.Needle, $a.FreeRamGiB)
}

function Get-Snapshot {
    $rows = Get-StandBusyRows -Marks $marks
    if ($null -eq $rows) { return $null }
    $lines = @($rows)
    # Разбор по КЛАССАМ, а не по имени процесса. Bash-оболочка инструмента Qoder попадает в выборку
    # только потому, что в её командной строке лежит текст моего же вызова с именем носителя, -
    # считать её «стенд занят» нельзя (иначе свобода не наступила бы никогда). А взведённый сторож
    # wait_build_then_capture сам поднимает очереди, поэтому он не «занятость съёмкой», но его надо
    # видеть отдельной строкой: он может возобновить прогоны в любой минуте тишины.
    $q = @(); $c = @(); $w = @(); $h = @(); $kept = @()
    foreach ($r in $lines) {
        $pid_, $t, $n, $cmd = $r -split '\|', 4
        $mk = ($marks | Where-Object { $cmd -like "*$_*" } | Select-Object -First 1)
        if ($n -eq 'bash.exe' -and $cmd -like '*shell-snapshots*') { $h += $r; continue }
        if ($mk -like 'wait_build_then_capture*') { $w += $r; continue }
        if ($mk -like 'queue_*' -or $mk -like 'start_queues*' -or $mk -like 'relaunch_sleepers*') { $q += $r }
        else { $c += $r }
        $kept += $r
    }
    $engNames = @($ENG | ForEach-Object { $_.Replace('.exe', '') })
    $eng = @(Get-Process -Name $engNames -ErrorAction SilentlyContinue)
    $smi = ''
    $cardPids = @()
    if (-not $script:NoNvidia) {
        $out = & nvidia-smi.exe '--query-compute-apps=pid,used_memory' '--format=csv,noheader,nounits' 2>&1
        if ($LASTEXITCODE -ne 0) { $script:NoNvidia = $true; $smi = "nvidia-smi rc=$LASTEXITCODE" }
        else {
            $rs = @("$out" -split "`r?`n" | Where-Object { $_.Trim() -ne '' })
            $smi = if ($rs.Count) { ($rs -join ' | ') } else { 'пусто' }
            $cardPids = @($rs | ForEach-Object { (($_ -split ',')[0]).Trim() })
        }
    } else { $smi = 'nvidia-smi недоступен' }
    $os = Get-CimInstance Win32_OperatingSystem
    [pscustomobject]@{
        Queues = $q.Count; Carriers = $c.Count; Watch = $w.Count; Harness = $h.Count
        Engines = @($eng).Count
        Card = $smi; CardBusy = $cardPids.Count
        Busy = ($q.Count + $c.Count + @($eng).Count + $cardPids.Count)
        Rows = $kept; All = $lines
        FreeRamGiB = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
    }
}

function Get-StageStat {
    # Стадия подбора llama-ноги: планировщик пишет "[tune-llama fam] HH:mm :: ..." на каждое
    # семейство, носитель - заголовок "=== tune llama fam 160k ncmoe=.. (сдвиг ..) ===" на каждую
    # точку. Отсюда видно N из 5 семейств и M из 3 точек без касания стенда.
    $plan = "$SESS\queue6-tune-llama.log"
    $famIdx = '—'; $famNow = '—'
    if (Test-Path -LiteralPath $plan) {
        $st = @(Get-Content -LiteralPath $plan -Encoding UTF8 |
                Where-Object { $_ -match '^\[tune-llama ' })
        if ($st.Count -gt 0) {
            $f = ($st[-1] -replace '^\[tune-llama ([^\]]+)\].*$', '$1')
            $known = @('kat-iq4xs', 'huihui-q5km', 'kat-q5km', 'heretic-q4km', 'heretic-q5km')
            $famNow = $f
            $famIdx = "{0}/{1}" -f ([Array]::IndexOf($known, $f) + 1), $known.Count
        }
    }
    $pt = '—'
    $stg = Get-ChildItem -LiteralPath $SESS -Filter 'queue6-tune-*-llama.log' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($stg) {
        $hdr = @(Get-Content -LiteralPath $stg.FullName -Encoding UTF8 | Where-Object { $_ -match '^=== tune llama ' })
        if ($hdr.Count -gt 0) { $pt = ("точка {0} начата {1:HH:mm}" -f $hdr.Count, $stg.LastWriteTime) }
    }
    # Клетки в журнале съёмки: СУММА по всем дневным файлам с разбивкой «дата:число».
    # Прежняя мера (01:0x, правка ниже) оставляла наибольший файл и печатала его имя: 16.11 дал 131
    # клетку, и счётчик молчал о сегодняшних, потому что вчерашний журнал заведомо больше. Сумма
    # обязана быть по обоим - иначе «статистика» показывает вчерашний вечер вместо текущего прогона.
    # FileShare ReadWrite обязателен: журнал в эту секунду дописывает носитель съёмки, и обычный
    # ReadLines бросает IOException на ЗАНЯТОМ файле (тот же класс дефекта, что в поле kit572).
    $jTot = 0; $jTune = 0; $jNeedle = 0; $parts = @()
    foreach ($d in @($SESS2, $SESS)) {
        if (-not (Test-Path -LiteralPath $d)) { continue }
        foreach ($j in @(Get-ChildItem -LiteralPath $d -Filter 'grid16-*.jsonl' -ErrorAction SilentlyContinue |
                         Sort-Object Name)) {
            $cnt = 0; $tn = 0; $nd = 0
            $fs = $null
            try {
                $fs = [System.IO.File]::Open($j.FullName, [System.IO.FileMode]::Open,
                    [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
                $rd = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8)
                while (-not $rd.EndOfStream) {
                    $l = $rd.ReadLine()
                    if (-not $l -or -not $l.Trim()) { continue }
                    $cnt++
                    if ($l -match '"tune"') { $tn++ }
                    if ($l -match '"needle"') { $nd++ }
                }
                $rd.Dispose()
            } catch {
                Write-Host ("  журнал {0} не прочитан: {1}" -f $j.Name, $_.Exception.Message.Split("`n")[0])
            } finally { if ($fs) { $fs.Dispose() } }
            $d5 = if ($j.Name -match '(\d{2})-(\d{2})\.jsonl$') { $Matches[1] + '-' + $Matches[2] } else { $j.Name }
            $jTot += $cnt; $jTune += $tn; $jNeedle += $nd
            $parts += ("{0}:{1}" -f $d5, $cnt)
        }
    }
    [pscustomobject]@{ Fam = $famNow; FamIdx = $famIdx; Point = $pt;
                       Journal = ($parts -join ' '); Cells = $jTot; Tune = $jTune; Needle = $jNeedle }
}

function Report([string]$tag, $a) {
    $st = Get-StageStat
    Write-Host ("{0} [{1:HH:mm:ss}] планировщиков {2}, python-носителей {3}, движков {4}, карта: {5}; сторож {6}, оболочки Qoder {7}; свободно RAM {8} ГиБ" -f
        $tag, (Get-Date), $a.Queues, $a.Carriers, $a.Engines, $a.Card, $a.Watch, $a.Harness, $a.FreeRamGiB)
    Write-Host ("  статистика: журнал {0} клеток {1} (подбора {2}, игл {3}); подбор llama: семейство {4} ({5}) {6}" -f
        $st.Journal, $st.Cells, $st.Tune, $st.Needle, $st.Fam, $st.FamIdx, $st.Point)
    foreach ($r in @($a.All | Select-Object -First 8)) {
        $pid_, $t, $n, $cmd = $r -split '\|', 4
        $cmd = ($cmd -replace '\s+', ' ')
        if ($cmd.Length -gt 190) { $cmd = $cmd.Substring(0, 190) + '…' }
        Write-Host ("    pid {0} старт {1} {2}: {3}" -f $pid_, $t, $n, $cmd)
    }
}

$s0 = Get-Snapshot
if ($null -eq $s0) { Write-Host 'ЗОНД НЕ СОСТОЯЛСЯ: CIM не вернул список процессов'; exit 4 }
if ($Diag) {
    Write-Host '=== -Diag: ВСЕ совпадения по меткам, без классов и без усечения ==='
    foreach ($r in @($s0.All)) { Write-Host "  $r" }
    Write-Host ("  строк: {0}; из них оболочек Qoder {1}" -f @($s0.All).Count, $s0.Harness)
    Report 'снимок' $s0
    exit 0
}
Report 'снимок' $s0

# Тишина = нет съёмки И нет взведённого сторожа: wait_build_then_capture поднимает очереди сам,
# и объявить стенд слившимся при живом стороже значило бы получить новые прогоны через 5 минут.
function Test-Quiet($a) { return ($a.Busy -eq 0 -and $a.Watch -eq 0) }

if ($Check) {
    if (Test-Quiet $s0) { Write-Host 'ВЕРДИКТ: стенд пуст - можно собирать'; exit 0 }
    if ($s0.Busy -eq 0) {
        Write-Host ("ВЕРДИКТ: съёмки нет, но сторож взведён (процессов {0}) - он поднимет очереди" -f $s0.Watch)
        exit 3
    }
    Write-Host 'ВЕРДИКТ: прогоны идут - сборку не начинать'; exit 3
}

$deadline = (Get-Date).AddHours($MaxHours)
$calm = 0
$polls = 0
$prevKey = ''
$last = $s0
Write-Host ("=== жду тишины {0} опросов по {1} с, предел {2} ч ===" -f $CalmProbes, $IntervalSec, $MaxHours)

while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds $IntervalSec
    $polls++
    $a = Get-Snapshot
    if ($null -eq $a) { Write-Host '  зонд не состоялся в этом опросе - тишину не засчитываю'; $calm = 0; continue }
    $last = $a
    $key = ("{0}/{1}/{2}/{3}/{4}" -f $a.Queues, $a.Carriers, $a.Engines, $a.CardBusy, $a.Watch)
    if (Test-Quiet $a) {
        $calm++
        Write-Host ("  тихо {0}/{1} [{2:HH:mm:ss}] (планировщиков 0, носителей 0, движков 0, сторож 0, карта {3})" -f
            $calm, $CalmProbes, (Get-Date), $a.Card)
    } elseif ($a.Busy -eq 0) {
        $calm = 0
        Write-Host ("  съёмки нет, но сторож взведён ({0} процессов) - тишину не засчитываю [{1:HH:mm:ss}]" -f
            $a.Watch, (Get-Date))
    } else {
        if ($calm -gt 0) { Write-Host ("  тишина сорвалась на опросе {0} - счётчик обнулён" -f $polls) }
        $calm = 0
        Say-Compact $a
    }
    if ($key -ne $prevKey) { Report '  состав изменился' $a }
    $prevKey = $key
    if ($calm -ge $CalmProbes) {
        $st = Get-StageStat
        Write-Host ("ПРОГОНЫ-ЗАКОНЧЕНЫ тихо {0} опросов по {1} с [{2:yyyy-MM-dd HH:mm:ss}]; журнал {3}: клеток {4}, подбора {5}, игл {6}; подбор llama на семействе {7} {8}; свободно RAM {9} ГиБ - можно мержить, собирать и тестировать" -f
            $CalmProbes, $IntervalSec, (Get-Date), $st.Journal, $st.Cells, $st.Tune, $st.Needle,
            $st.Fam, $st.Point, $a.FreeRamGiB)
        exit 0
    }
}

Write-Host ("ОЖИДАНИЕ-ИСТЕКЛО {0} ч [{1:HH:mm:ss}] - прогоны не слились, сборку не начинаю" -f $MaxHours, (Get-Date))
Report 'итог' $last
exit 2
