#Requires -Version 7.0
<#
.SYNOPSIS
    Падение комплектного llama-server и mmap: значения mmap-опций из --help и прогон с каждым.

.DESCRIPTION
    Класс дефекта (первичники kit374/375/392/394 в glm\2026-11-14_session): комплектный
    llama-server.exe без -m жив и отдаёт встроенную морду (HTTP 200), с -m умирает с 0xC0000005
    на первых миллисекундах. Кандидат - путь чтения GGUF через mmap. Kit375 подавал --no-mmap и
    получил «error: invalid argument»: в этой сборке переключателя mmap нет вовсе, есть значения
    опций -lm/--load-mode (auto/none/mmap/mlock/mmap+mlock/dio) и -lzm/--lazy-mode (on/auto/off).
    Мера берёт и имена, и значения из --help проверяемого exe, поэтому не выдумывает аргумент и не
    путает «аргумент не принят» с «аргумент не помог».

    Шаг 1 - разбор --help по блокам: блоки описаний со словом mmap, их длинные имена и
    перечисленные значения; отдельно для kit и master (различие само по себе находка - сборки из
    разных состояний апстрима).
    Шаг 2 - прогон kit с каждой парой «имя + значение» на крошечной GGUF: исход «умер (код)» /
    «жив (n_ctx из /props)». Контроль без аргумента меряется первым: если контроль жив, прогон
    ничего не различил и вывод недействителен.

    Коды возврата: 0 - найден вход, меняющий исход (есть живая форма при мёртвом контроле);
    1 - ни одно значение не меняет исход, контроль мёртв (дефект не в mmap-пути);
    2 - прогон не состоялся (нет входов, пустой съём --help, нет ни одного mmap-блока в --help).
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'E:\tmp\kit380-bin-all',
    [string]$MasterExe = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin\llama-server.exe',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [int]$PortStart = 8171,
    [int]$WaitSec = 150,
    [string]$WorkDir = 'E:\tmp\kit478',
    [switch]$SelfTest
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

function Say([string]$t) { Write-Host $t }
function Not-Measured([string]$why) {
    Write-Host ''
    Write-Host "ОТКАЗ: $why - проверка не состоялась"
    exit 2
}

if ($SelfTest) {
    & pwsh -NoProfile -NonInteractive -File $PSCommandPath -KitBin 'E:\tmp\нет-такого-каталога' *>&1 |
        ForEach-Object { Say "    | $_" }
    $r = $LASTEXITCODE
    Say "rc(нет входа) = $r (ожидался 2)"
    exit $(if ($r -eq 2) { 0 } else { 1 })
}

$kitExe = Join-Path $KitBin 'llama-server.exe'
if (-not (Test-Path -LiteralPath $kitExe -PathType Leaf)) { Not-Measured "нет комплектного exe: $kitExe" }
if (-not (Test-Path -LiteralPath $Model -PathType Leaf)) { Not-Measured "нет модели: $Model" }
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

# --help llama-server пишет на stdout и возвращается 0. Съём — через .NET Process: у
# Start-Process -Wait -PassThru здесь пустой ExitCode, а файл перенаправления дочитывается до
# закрытия рукояти, поэтому Get-Content давал 0 строк на 61 511 Б текста (ложное «флагов нет»).
function Get-HelpText([string]$label, [string]$exe) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    $psi.Arguments = '--help'
    $psi.WorkingDirectory = (Split-Path -Parent $exe)
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit(120000)) { try { $p.Kill() } catch { }; Not-Measured "${label}: --help не завершился за 120 с" }
    $p.WaitForExit()
    $o = $outTask.Result; $e = $errTask.Result
    ($o | Set-Content -LiteralPath (Join-Path $WorkDir ("help-$label.out")) -Encoding UTF8)
    ($e | Set-Content -LiteralPath (Join-Path $WorkDir ("help-$label.err")) -Encoding UTF8)
    # Возврат БЕЗ обёртки @(): PowerShell разворачивает одноэлементный массив в скаляр, и вызывающий
    # [0] индексировал hashtable по ключу 0 -> $null. Отсюда ложное «--help вернул 0 строк (rc=)».
    return @{ Rc = $p.ExitCode; Lines = @($o -split "`r?`n" | Where-Object { $_ -ne '' });
              Err = @($e -split "`r?`n" | Where-Object { $_ -ne '' }) }
}

Say '=== шаг 1: mmap-опции и их значения из --help ==='
# Разбор по блокам: строка-заголовок опции и её описание до следующего заголовка. Имя И список
# значений берутся из текста help, а не из догадки: в этой сборке mmap - не переключатель, а
# значение -lm/--load-mode (auto/none/mmap/mlock/mmap+mlock/dio), и именно поэтому прежний
# «--no-mmap» давал invalid argument, а прогон с булевой формой мерил не то.
function Split-HelpBlocks([string[]]$lines) {
    $blocks = @()
    $cur = $null
    foreach ($l in $lines) {
        $m = [regex]::Match($l, '^\s*(?:-[A-Za-z0-9]+,\s*)?--[a-z0-9][a-z0-9-]*($|\s)')
        if ($m.Success) {
            if ($cur) { $blocks += $cur }
            $names = @([regex]::Matches($l, '--([a-z0-9][a-z0-9-]*)') | ForEach-Object { $_.Groups[1].Value })
            $cur = @{ Names = @($names | Where-Object { $_ -ne 'help' } | Sort-Object -Unique); Desc = @($l) }
        } elseif ($cur) {
            $cur.Desc += $l
        }
    }
    if ($cur) { $blocks += $cur }
    return $blocks
}
$forms = @()
foreach ($pair in @(@{ label = 'kit'; exe = $kitExe }, @{ label = 'master'; exe = $MasterExe })) {
    if (-not (Test-Path -LiteralPath $pair.exe -PathType Leaf)) {
        Say ("  {0}: exe нет ({1}) - не меряется" -f $pair.label, $pair.exe); continue
    }
    $h = Get-HelpText $pair.label $pair.exe
    # Пустой съём - НЕ «флагов нет»: без этого различия сломанный съём печатал бы верный rc=2 по
    # неверной причине, а это ровно та ложная green-ветка, которую мера обязана исключать.
    if ($h.Lines.Count -eq 0 -and $h.Err.Count -eq 0) {
        Not-Measured "$($pair.label): --help вернул 0 строк (rc=$($h.Rc)) - съём не состоялся, а не «опций нет»"
    }
    $blocks = @(Split-HelpBlocks $h.Lines | Where-Object { ($_.Desc -join ' ') -match 'mmap' })
    Say ("  {0}: rc={1}, строк --help={2}, блоков с mmap={3}" -f $pair.label, $h.Rc, $h.Lines.Count, $blocks.Count)
    foreach ($b in $blocks) {
        $vals = @($b.Desc | ForEach-Object { [regex]::Match($_, '^\s+-\s+([A-Za-z0-9_+]+):') } |
                   Where-Object { $_.Success } | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
        Say ("      | --{0} : значения [{1}]" -f ($b.Names -join '/'), ($vals -join ', '))
    }
    if ($pair.label -eq 'kit') {
        foreach ($b in $blocks) {
            if (-not $b.Names) { continue }
            $vals = @($b.Desc | ForEach-Object { [regex]::Match($_, '^\s+-\s+([A-Za-z0-9_+]+):') } |
                       Where-Object { $_.Success } | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
            $forms += @{ Name = $b.Names[0]; Values = $vals }
        }
    }
}
if (-not $forms.Count) {
    Not-Measured 'в --help комплектной сборки нет ни одного блока опций со словом mmap - мерить нечем'
}

# Исход прогона: «умер» / «жив» по факту готовности /props.
function Invoke-Leg([string]$label, [string[]]$extra, [int]$port) {
    $a = @('-m', $Model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1', '--port', [string]$port,
           '--threads', '8') + $extra
    Say ''
    Say ("  {0}: llama-server {1}" -f $label, ($a -join ' '))
    $o = Join-Path $WorkDir ("leg-$label.out"); $e = Join-Path $WorkDir ("leg-$label.err")
    $p = Start-Process -FilePath $kitExe -ArgumentList $a -NoNewWindow -PassThru `
        -WorkingDirectory $KitBin -RedirectStandardOutput $o -RedirectStandardError $e
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $nctx = 'нет'; $alive = $false
    while ($sw.Elapsed.TotalSeconds -lt $WaitSec) {
        if ($p.HasExited) { break }
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/props" -UseBasicParsing -TimeoutSec 5 -SkipHttpErrorCheck
            if ($r.StatusCode -eq 200) {
                $alive = $true
                try { $nctx = [string]((($r.Content) | ConvertFrom-Json).n_ctx) } catch { }
                break
            }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if ($alive) {
        Say ("      жив через {0} с, n_ctx={1}" -f [int]$sw.Elapsed.TotalSeconds, $nctx)
        try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { }
        Start-Sleep -Milliseconds 300
        return 'жив'
    }
    $code = -1; try { $code = $p.ExitCode } catch { }
    $tail = @((Get-Content -LiteralPath $e -Tail 3 -Encoding UTF8 -ErrorAction SilentlyContinue) +
              (Get-Content -LiteralPath $o -Tail 3 -Encoding UTF8 -ErrorAction SilentlyContinue))
    Say ("      умер через {0} с, код={1} (0x{2:X8}); хвост: {3}" -f [int]$sw.Elapsed.TotalSeconds, $code, $code, ($tail -join ' // '))
    return 'умер'
}

Say ''
Say '=== шаг 2: прогон kit, контроль без флага обязано быть мёртвым ==='
$rc = Invoke-Leg 'control' @() ($PortStart)
if ($rc -ne 'умер') { Not-Measured "контроль без флага дал '$rc' - база не мёртвая, различать нечего" }
$changed = @()
$idx = 1
foreach ($f in $forms) {
    # Нога = имя + значение из перечисления в help; если значений нет - одиночный флаг. «auto»
    # меряю наравне с остальными: это дефолт, и смерть на явном auto означает, что дело не в
    # выборе режима, а в том, что разбор этой опции вообще happens.
    $legs = New-Object System.Collections.Generic.List[object]
    if ($f.Values.Count) {
        foreach ($val in $f.Values) { $legs.Add(@("--$($f.Name)", $val)) }
    } else {
        $legs.Add(@("--$($f.Name)"))
    }
    foreach ($v in $legs) {
        $label = ($v -join '-') -replace '[^a-zA-Z0-9+-]', ''
        $r = Invoke-Leg ("f{0}-{1}" -f $idx, $label) $v ($PortStart + $idx)
        if ($r -eq 'жив') { $changed += ($v -join ' ') }
        $idx++
    }
}
Say ''
Say ("=== сводка: контроль={0}, ног проверено={1}, с другим исходом: {2} ===" -f $rc, $idx - 1, $changed.Count)
foreach ($c in $changed) { Say ("  РАЗЛИЧИЕ: {0}" -f $c) }
if ($changed.Count) {
    Say 'ВЫВОД: mmap-путь подтверждён - сборка живёт на перечисленных значениях, контроль мёртв.'
    exit 0
}
Say 'ВЫВОД: ни одно mmap-значение из --help не меняет исход - дефект не в mmap-чтении GGUF.'
exit 1
