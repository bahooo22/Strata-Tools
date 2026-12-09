<#
    Запуск спящих очередей вечера 16.11 одним скриптом, идемпотентно: очередь с тем же именем
    уже жива - второй экземпляр не поднимается (два экземпляра встали бы в один порт).
    Вызов:  powershell -File start_queues_2026-11-16.ps1                    # очередь 5, 6, 7, 8, 9
            powershell -File start_queues_2026-11-16.ps1 -Names 6,9         # выборочно
            powershell -File start_queues_2026-11-16.ps1 -Names 12 -OutDir <каталог сессии>
    Порядок пробуждения задают не здесь, а метки ожидания внутри каждой очереди.
#>
param(
    [string[]]$Names = @("5", "6", "7", "8", "9"),
    [string]$OutDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session",
    [string[]]$ExtraArgs = @()
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$S = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$SESS = $OutDir
# Ключи - строки: у OrderedDictionary индекс $all[5] с целым ключом в PowerShell 5.1 отдаёт
# пусто (мерка E:\tmp\probe_ordered_index_2026-11-16.ps1: тип ключей Int32, значение пустое),
# и очередь молча не запускалась бы.
$all = [ordered]@{
    "4" = "queue_llama_backfill_2026-11-16.ps1";    "5" = "queue_needles_rest_2026-11-16.ps1"
    "6" = "queue_tune_llama_2026-11-16.ps1";        "7" = "queue_tune_strata_rest_2026-11-16.ps1"
    "8" = "queue_code_grid_2026-11-16.ps1";         "9" = "queue_ladder_rest_2026-11-16.ps1"
    "12" = "queue_eng1636_frame_2026-11-17.ps1"; "13" = "queue_gap_refill_2026-11-17.ps1"
}

. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Test-QueueAlive([string]$Leaf) {
    # Общий инлайновый зонд: дочерний powershell в старой версии совпадал с текстом собственного
    # запроса, и «уже жива» возвращалось для очередей, которых нет на стенде.
    $rows = Get-StandBusyRows -Marks @($Leaf)
    if ($null -eq $rows) { return -1 }
    # Одного упоминания имени мало: вызывающий bash несёт весь текст составной команды, и после
    # stop_ladder_queues -Names <leaf> стартер объявил «уже жива (pid-строк 3)» для мёртвой
    # очереди 9 (17.11 10:07). Планировщик опознаётся только по вызову `-File <путь к leaf>`
    # без пробела между флагом и путём.
    $rx = '-File\s+"?[^\s"]*' + [regex]::Escape($Leaf)
    return @($rows | Where-Object { ($_ -split '\|', 4)[3] -match $rx }).Count
}

foreach ($n in $Names) {
    $leaf = $all[$n]
    if (-not $leaf) { Write-Host "  ${n}: неизвестный номер очереди - пропуск"; continue }
    $path = Join-Path $S $leaf
    if (-not (Test-Path -LiteralPath $path)) { Write-Host "  $n ($leaf): нет файла"; continue }
    $alive = Test-QueueAlive $leaf
    if ($alive -lt 0) { Write-Host "  $n ($leaf): зонд живости не состоялся - не запускаю"; continue }
    if ($alive -gt 0) { Write-Host "  $n ($leaf): уже жива (pid-строк $alive) - не дублирую"; continue }
    $outLog = Join-Path $SESS "queue$n-start.out"
    $errLog = Join-Path $SESS "queue$n-start.err"
    # stdin обязан быть_REDIRECT_ в файл: без редиректа дочерняя очередь наследует handle канала
    # вызова, стартер не закрывает поток, Bash-вызов доходит до таймаута и убивает всё дерево -
    # так в 02:26:42 умер первый экземпляр очереди 12 (шапка журнала есть, .err пустой, PID нет).
    $nulIn = Join-Path $env:TEMP "qoder-empty-in.txt"
    if (-not (Test-Path -LiteralPath $nulIn)) { [IO.File]::WriteAllText($nulIn, "") }
    $argl = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $path) + @($ExtraArgs)
    $p = Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -PassThru `
        -ArgumentList $argl `
        -RedirectStandardInput $nulIn -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Write-Host ("  {0} ({1}): запущена PID {2} {3}" -f $n, $leaf, $p.Id, (Get-Date -Format 'HH:mm:ss'))
    # Рапорт «запущена PID» обязан быть проверен по факту: 17.11 в 09:48:27 очередь 12 умерла на
    # связывании параметров (MissingArgument по "FamsCsv"), а стартер отрапортовал успех - рамка
    # не началась, и потерянные часы обнаружились только меркой queue_pids (совпадений 0).
    Start-Sleep -Seconds 5
    $p.Refresh()
    $errLen = if (Test-Path -LiteralPath $errLog) { (Get-Item -LiteralPath $errLog).Length } else { 0 }
    # Start-Process с редиректом отдаёт ПУСТОЙ ExitCode даже после Refresh, а `$null -ne 0`
    # истинно: первый вариант этого контроля объявил ОТКАЗ здоровому прогону -Check очереди 9
    # (17.11 09:57:42, .err 0 Б, журнал «ПРОВЕРКА ЗЕЛЁНАЯ»). Код снимаем только после WaitForExit
    # и отличаем «код неизвестен» от «код ненулевой».
    $code = $null
    if ($p.HasExited) { $p.WaitForExit(); $code = $p.ExitCode }
    if ($errLen -gt 0 -or ($null -ne $code -and $code -ne 0)) {
        Write-Host ("  ОТКАЗ: {0} ({1}) не жива (HasExited={2}, код {3}, .err {4} Б) - съёмка не началась" -f `
                    $n, $leaf, $p.HasExited, $(if ($null -eq $code) { "неизвестен" } else { $code }), $errLen)
        if ($errLen -gt 0) {
            Get-Content -LiteralPath $errLog -Encoding Default | Select-Object -First 6 |
                ForEach-Object { Write-Host "    | $_" }
        }
        continue
    }
    if ($p.HasExited) {
        Write-Host ("  {0} ({1}): завершена сразу с rc=0 - режим проверки, съёмки нет" -f $n, $leaf)
    } else {
        Write-Host ("  {0} ({1}): жива через 5 с, PID {2}" -f $n, $leaf, $p.Id)
    }
}
Write-Host "готово"
