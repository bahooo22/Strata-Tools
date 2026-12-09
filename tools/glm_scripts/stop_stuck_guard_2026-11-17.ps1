# Снятие ЗАВИСШЕГО сторожа wait_build_then_capture (pid 556). НЕ ЗАПУСКАН сознательно:
# wait_captures_drain_2026-11-17.ps1 засчитывает тишину только при нулевом числе сторожей, поэтому
# разморозка не подпустит меня к сборке в неподходящий момент, а снятие наоборот лишило бы сетку
# стадий 2 и 10. Носитель нужен, если решение изменится на «ждать только четыре живые очереди».
#
# Почему он завис. Замер 01:13-01:17 (E:\tmp\probe_guard_tree_2026-11-17.ps1):
# pid 556 жив с 22:19:55, детей 0, CPU 0 с, а его лог оборван на 23:01:46 строкой
# «| итог запуска: 5 очередей, код 0». Следующей строки («=== затем очереди 2 и 10 ===») в логе
# нет, хотя в коде она идёт сразу за первым запуском. Причина - конвейер
#   & relaunch_sleepers ... | ForEach-Object { Log ... }
# не закрывается, пока живы ВНУКИ, унаследовавшие handle stdout (поднятые в 23:01:25 очереди).
# То есть сторож висит на записи в pipe, а не ждёт сборку.
#
# Цена оставить висеть. Окно в build-windows.txt сторож уже записал корректно
# (22:19:55..23:01:23, контроль по файлу), новой строки не будет. Но как только поднятые им
# очереди умрут и handle stdout освободится, сторож ОЖИВЁТ и в тот же момент запустит очереди 2
# и 10 - в любом часе, в том числе посреди моей сборки и тестового прогона. Именно этот
# незапланированный подъём и есть «самопродолжение», против которого снятие планировщика первым
# заведено. Поэтому снимаю зависший носитель сейчас, а стадии 2 и 10 остаются явным запуском.
#
# Что НЕ трогается: поднятые им очереди (10096, 1640, 20508, 12672), python-носитель 7012 и
# движок 20876 - они ре-парентятся и живут сами; проверка после снятия обязана показать их живыми.
#
# Запуск: powershell -File stop_stuck_guard_2026-11-17.ps1 [-Check]
# Коды: 0 - сторож снят, очереди целы; 1 - очереди ПОСТРАДАЛИ (стоп отменён или не помогло);
#       2 - сторож уже вышел либо его командная строка не та; 3 - зонд процессов не состоялся.

param([switch]$Check)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$S = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$Log = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\wait-build-then-capture.log'
. "$S\stand_probe_2026-11-16.ps1"

$queueMarks = @(Get-ChildItem -LiteralPath $S -Filter 'queue_*.ps1' | ForEach-Object { $_.Name })
$watchMarks = @('wait_build_then_capture_2026-11-16.ps1')
$carriers = @('grid16_run_2026-11-16.py', 'live_strata.py', 'needle_run.py', 'code_exec_2026-11-16.py',
              'coder_grid_2026-11-11.py', 'apply_best_2026-11-16.py', 'serve.server')

function Rows([string[]]$Marks) {
    $r = Get-StandBusyRows -Marks $Marks
    if ($null -eq $r) { return $null }
    @($r | Where-Object { $_ -notmatch '\|bash\.exe\|' -and $_ -notmatch '\|conhost\.exe\|' })
}

function Class([string[]]$Marks) {
    $all = Rows $Marks
    if ($null -eq $all) { return $null }
    @($all | Where-Object { $_ -notmatch '\|powershell\.exe\|.*(wait_build_then_capture)' })
}

$before = Rows $queueMarks
if ($null -eq $before) { Write-Host 'зонд процессов не состоялся'; exit 3 }
$beforeQ = @($before).Count
$engBefore = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue).Count
Write-Host ("до: очередей-планировщиков {0} (без сторожа), движков {1}" -f $beforeQ, $engBefore)

$guard = Rows $watchMarks
if ($null -eq $guard) { Write-Host 'зонд процессов не состоялся'; exit 3 }
$guard = @($guard | Where-Object { $_ -match '\|powershell\.exe\|' })
if (@($guard).Count -eq 0) { Write-Host 'сторож уже вышел - снимать нечего'; exit 2 }
foreach ($g in $guard) {
    $pid_, $t, $n, $cmd = $g -split '\|', 4
    $full = (Get-CimInstance Win32_Process -Filter "ProcessId=$pid_" -ErrorAction SilentlyContinue)
    if (-not $full) { Write-Host "  pid $pid_ исчез между запросами"; continue }
    if ($full.CommandLine -notlike '*wait_build_then_capture_2026-11-16.ps1*') {
        Write-Host ("  pid {0} НЕ сторож: {1} - не трогаю" -f $pid_, $full.CommandLine.Substring(0, 120)); exit 2
    }
    # Время жизни лога как доказательство НЕ годится: в тот же файл пишет мой -Check (замер 01:04
    # добавил две строки, и «лог молчит» показал 13 мин вместо часов). Мера - по содержимому:
    # строка «=== затем очереди» в коде идёт СРАЗУ после первого запуска, её отсутствие при
    # нулевом CPU и нулевых детях = конвейер к relaunch_sleepers не закрыт.
    $lines = @(Get-Content -LiteralPath $Log -Encoding UTF8)
    $started = ([DateTime]$full.CreationDate)
    $hasSecond = @($lines | Where-Object { $_ -match '=== затем очереди' }).Count
    $lastOwn = @($lines | Where-Object { $_ -match 'очереди 7,6,5,8,9|итог запуска' }) | Select-Object -Last 1
    $cpuSec = [math]::Round($full.UserModeTime.TotalSeconds, 1)
    $kidsN = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$pid_" -ErrorAction SilentlyContinue).Count
    Write-Host ("  сторож pid {0} создан {1}; детей {2}; CPU {3} с; строки «затем очереди 2 и 10» в логе нет: {4}; его последняя own-строка: {5}" -f
        $pid_, $t, $kidsN, $cpuSec, $($hasSecond -eq 0), $lastOwn)
    Write-Host ("  возраст процесса {0:N1} ч" -f (((Get-Date) - $started).TotalHours))
}

if ($Check) { Write-Host 'режим -Check: ничего не остановлено'; exit 0 }

foreach ($g in $guard) {
    $pid_ = ($g -split '\|')[0]
    Stop-Process -Id ([int]$pid_) -Force
    Write-Host ("  остановлен сторож pid {0}" -f $pid_)
}
Start-Sleep -Seconds 3

$after = Rows $queueMarks
if ($null -eq $after) { Write-Host 'зонд после снятия не состоялся'; exit 3 }
$afterQ = @($after).Count
$engAfter = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue).Count
$guardAfter = @(Rows $watchMarks | Where-Object { $_ -match '\|powershell\.exe\|' }).Count
Write-Host ("после: очередей-планировщиков {0} (было {1}), движков {2} (было {3}), сторожей {4}" -f
    $afterQ, $beforeQ, $engAfter, $engBefore, $guardAfter)
if ($afterQ -lt $beforeQ) {
    Write-Host 'ОТКАЗ: очереди исчезли - снятие сторожа затронуло съёмку, разбираться вручную'
    exit 1
}
Write-Host 'ИТОГ: зависший сторож снят, съёмка и журнал окон нетронуты; стадии 2 и 10 не подняты'
exit 0
