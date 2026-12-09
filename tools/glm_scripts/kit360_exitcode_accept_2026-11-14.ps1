# Приёмка #360: отказ комплекта обязан называть код возврата движка числом, а не пустотой.
#
# На боевом логе 5080 ветка Страты упала сразу после загрузки, и текст был
# «Сервер завершился с кодом .» - пустота вместо кода 2. Причина по зонду 14.11
# (E:/tmp/kit360_exitcode_probe_2026-11-14.ps1, запуск без -Wait как в start.ps1): у объекта
# Start-Process -PassThru свойство ExitCode молча пустое, пока не включено
# $proc.EnableRaisingEvents; обращение к $proc.Handle и WaitForExit() после HasExited кода
# не дают (оба варианта дали пусто).
#
# Два прогона одним скриптом, потому что зелёный вывод без краснеющего контроля - не мерка:
#   КОНТРОЛЬ  C:\Projects\Strata-3060Ti\dist\gpu-infer-kit\kit\start.ps1 - носитель ДО правки
#             (печатает $($proc.ExitCode) прямо, без Get-ProcExitCode) - обязан покраснеть;
#   ОСНОВНОЙ  свежая копия починенного исходника в staging-раскладке - обязан позеленеть.
# Раскладка staging повторяет архив: <root>\bin\ и <root>\kit\, поэтому Resolve-Bin в
# start.ps1 находит каталог третьим кандидатом ($root\..\bin). В исходном дереве стенда
# bin\ лежит на два уровня выше (engine\bin), и живой запуск оттуда отказывает по другой
# причине - не по коду возврата - поэтому копия раскладки, а не прогон по месту.
#
# Ожидаемый код НЕ хардкодится. Первая версия сверяла «1», снятое с урезанной команды
# where.exe --native dummy.gguf, а живой комплект передаёт полный набор флагов и получает
# 2 - приёмка краснела на исправленном носителе (замер 14.11). Теперь база снимается так:
# из вывода комплекта берётся напечатанная строка «Запуск:», разбирается на exe + хвост, и
# ровно эта команда повторяется здесь же независимо (-Wait -PassThru). Сверяется конкретное
# число, полученное из того же вызова, который совершил комплект, поэтому прогон основного
# носителя идёт ПЕРВЫМ, а контроль - на уже снятой базе.
#
# Файл обязан лежать в UTF-8 с BOM: PowerShell 5.1 без BOM читает скрипт как cp1251 и рвёт
# парсер на кириллических строках (замер 14.11 - UnexpectedToken). Прогонять так:
#   python E:/tmp/ps1_bom_run_2026-11-14.py E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit360_exitcode_accept_2026-11-14.ps1
#
# Коды возврата: 0 - правка подтверждена и контроль покраснел; 1 - вывод не сошёлся;
# 2 - прогон не состоялся (нет модели, нет носителя, база не снята).

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$src = 'C:\Projects\Strata-3060Ti\engine\packaging\kit'
$stage = 'E:\tmp\kit360-stage'
$gguf = 'D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf'
$oldStart = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit\kit\start.ps1'
$fake = 'C:\Windows\System32\where.exe'

foreach ($p in @($gguf, $oldStart, (Join-Path $src 'start.ps1'))) {
    if (-not (Test-Path -LiteralPath $p)) {
        Write-Host "[NOT MEASURED] нет входа: $p"
        exit 2
    }
}

# ---- раскладка архива из починенного исходника (копия на каждый прогон, не правка на месте)
if (Test-Path -LiteralPath $stage) {
    if ((Resolve-Path -LiteralPath $stage).Path -ne $stage) {
        Write-Host "[NOT MEASURED] $stage разрешается не туда - уборка не проводится"
        exit 2
    }
    Remove-Item -LiteralPath $stage -Recurse -Force
}
New-Item -ItemType Directory -Path (Join-Path $stage 'bin') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $stage 'kit') -Force | Out-Null
foreach ($f in @('start.ps1', 'recommend.py', 'detect.py', 'classify.py', 'gguf_meta.py', 'models.json')) {
    Copy-Item -LiteralPath (Join-Path $src $f) -Destination (Join-Path $stage (Join-Path 'kit' $f)) -Force
}
$staged = Join-Path $stage 'kit\start.ps1'
Write-Host ("staging: {0} (start.ps1 {1} байт, исходник {2} байт)" -f `
        $staged, (Get-Item -LiteralPath $staged).Length, (Get-Item -LiteralPath (Join-Path $src 'start.ps1')).Length)

function Invoke-Run([string]$scriptPath) {
    $lines = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $scriptPath `
            -Gguf $gguf -Engine strata -ExeStrata $fake -Yes -NoBrowser 2>&1
    $code = $LASTEXITCODE
    return @{ text = ($lines | Out-String); rc = $code }
}

# Разбор напечатанной команды: токен в кавычках (внутри могут быть пробелы) либо токен до
# следующего пробела. Это обрат к Quote-Arg из start.ps1, поэтому разбор ему симметричен.
function Split-CommandLine([string]$line) {
    $items = New-Object System.Collections.Generic.List[string]
    $i = 0
    while ($i -lt $line.Length) {
        while ($i -lt $line.Length -and $line[$i] -eq ' ') { $i += 1 }
        if ($i -ge $line.Length) { break }
        if ($line[$i] -eq '"') {
            $j = $line.IndexOf('"', $i + 1)
            if ($j -lt 0) { throw "незакрытая кавычка в строке запуска: $line" }
            $items.Add($line.Substring($i + 1, $j - $i - 1))
            $i = $j + 1
        } else {
            $j = $line.IndexOf(' ', $i)
            if ($j -lt 0) { $j = $line.Length }
            $items.Add($line.Substring($i, $j - $i))
            $i = $j
        }
    }
    return , $items.ToArray()
}

# Проверки. Вложенность обязательна через запятую-унарный оператор: без неё $a += @('метка',$b)
# приклеивает ДВА элемента вместо одного, и foreach перебирает буквы метки (замер 14.11 -
# вывод «[PASS] в» / «[FAIL] False», вердикт ничего не утверждал).
function Get-Checks([string]$text, [int]$rc, [int]$base) {
    $r = @()
    $r += ,@("в тексте назван код «Сервер завершился с кодом $base»",
             [bool]($text -match ('Сервер завершился с кодом ' + $base + '\b')))
    $r += ,@("в [FAIL] назван тот же код $base",
             [bool]($text -match ('\[FAIL\] сервер не поднялся \(код ' + $base + '\)')))
    $r += ,@('пустого «с кодом .» и «(код )» в выводе нет',
             [bool](-not ($text -match 'кодом \s*\.' -or $text -match 'код \s*\)')))
    $r += ,@('отказ комплекта вернулся кодом 1', [bool]($rc -eq 1))
    return $r
}

function Show-Tail([string]$text) {
    ($text -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 8) |
        ForEach-Object { Write-Host "  | $_" }
}

function Show-Checks($checks) {
    foreach ($c in $checks) {
        $tag = 'FAIL'
        if ($c[1]) { $tag = 'PASS' }
        Write-Host "  [$tag] $($c[0])"
    }
}

$bad = 0

# ---- ОСНОВНОЙ: починенный исходник обязан позеленеть. Он же даёт базу сравнения -
# напечатанную команду запуска, которую здесь повторяют независимо.
Write-Host ""
Write-Host "===== ОСНОВНОЙ ПРОГОН (починенный исходник, ожидание: всё зелёное) ====="
$main = Invoke-Run $staged
Show-Tail $main.text

$launchLine = $null
foreach ($l in ($main.text -split "`r?`n")) {
    if ($l -match '^\s*Запуск:\s*(.+)$') { $launchLine = $Matches[1].Trim() }
}
if (-not $launchLine) {
    Write-Host "[NOT MEASURED] в выводе нет строки «Запуск:» - независимую базу снять нечем"
    exit 2
}
$toks = Split-CommandLine $launchLine
if ($toks.Count -lt 2 -or $toks[0] -ne $fake) {
    Write-Host "[NOT MEASURED] строка разобралась не так: first=$($toks[0]) count=$($toks.Count)"
    exit 2
}
$probe = Start-Process -FilePath $toks[0] `
        -ArgumentList (($toks[1..($toks.Count - 1)] | ForEach-Object { '"' + $_ + '"' }) -join ' ') `
        -NoNewWindow -Wait -PassThru
$base = $probe.ExitCode
if ($null -eq $base -or $base -eq '') {
    Write-Host "[NOT MEASURED] независимый прогон команды ($($toks.Count - 1) флага) не вернул код"
    exit 2
}
Write-Host "независимая база кода движка: $base (та же команда, что напечатал комплект)"

$mc = Get-Checks $main.text $main.rc ([int]$base)
Show-Checks $mc
foreach ($c in $mc) { if (-not $c[1]) { $bad = 1 } }

# ---- КОНТРОЛЬ: носитель ДО правки обязан покраснеть на той же базе, иначе проверки слепы
Write-Host ""
Write-Host "===== КОНТРОЛЬ (прежний носитель, ожидание: красные проверки) ====="
$ctl = Invoke-Run $oldStart
Show-Tail $ctl.text
$cc = Get-Checks $ctl.text $ctl.rc ([int]$base)
Show-Checks $cc
if ($cc[0][1] -or $cc[1][1] -or $cc[2][1]) {
    Write-Host "КОНТРОЛЬ НЕ СОСТОЯЛСЯ: прежний носитель прошёл проверки зелёным - проверки слепы"
    $bad = 2
} else {
    Write-Host "контроль краснел как ожидалось (прежний носитель провален проверками)"
}

Write-Host ""
if ($bad -eq 2) {
    Write-Host "ACCEPT FAILED: контроль не отличает прежний носитель - мерка непригодна"
    exit 1
}
if ($bad -eq 1) {
    Write-Host "ACCEPT FAILED: код возврата по-прежнему не назван числом"
    exit 1
}
Write-Host "ACCEPT OK: отказ называет код движка числом ($base); прежний носитель те же проверки валит"
exit 0
