#Requires -Version 7.0
<#
.SYNOPSIS
    Второй цикл, задача #8: гейт маркеров по бинарникам сборки штатным patch_markers.py.

.DESCRIPTION
    Носитель ничего не изобретает: зовёт packaging/kit/ci/patch_markers.py движка strata по двум exe
    (carriers из реестра) и движка llama по трём dll, и разбирает ЕГО строку вердикта. Ожидаемые
    числа берутся из реестра patch-markers.json (длина list и commits_with_marker), а не из памяти:
    замер 16.11 - strata 24 маркеров / 12 коммитов, llama 5 / 3.
    Семантика кодов patch_markers: 0 - пропавших нет, 1 - есть пропавшие, 2 - проверка не состоялась
    (нет бинарника, не передан носитель, битый реестр). Поэтому здесь: любой rc=2 => «не состоялось»,
    rc=1 => провал, rc=0 дополнительно проверяется по числам (молчаливый ноль на пустом наборе
    невозможен: скрипт сам требует все carriers, но сверка числами - страховка от сдвига реестра).
    -PreflightOnly проверяет входы и ничего не запускает; коды те же 0/1/2.
    -Tag и -BuildStrata/-BuildLlama нужны для одной вещи: прогнать этот же носитель на дереве
    первого цикла (sync1622) и показать, что зелёный вердикт читается правильно, пока сборки
    второго цикла нет.

    Коды: 0 - оба движка зелёные; 1 - хотя бы один провален; 2 - проверка не состоялась.
#>
[CmdletBinding()]
param(
    [string]$Tag = 'sync1636',
    [string]$BuildStrata = 'F:\tmp\sync1636-build-strata',
    [string]$BuildLlama = 'F:\tmp\sync1636-build-llama\bin',
    [switch]$PreflightOnly
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Root      = 'C:\Projects\Strata-3060Ti'
$Engine    = Join-Path $Root 'engine'
$Py        = Join-Path $Engine '.venv\Scripts\python.exe'
$Script    = Join-Path $Engine 'packaging\kit\ci\patch_markers.py'
$Registry  = Join-Path $Engine 'packaging\kit\ci\patch-markers.json'
$Work      = 'E:\tmp\sync1740'
$Store     = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'

$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    $w = Join-Path $Work ("markers-{0}.log" -f $Tag)
    Set-Content -LiteralPath $w -Value $txt -Encoding UTF8
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try { Set-Content -LiteralPath (Join-Path $Store ("markers-{0}-2026-11-16.log" -f $Tag)) -Value $txt -Encoding UTF8 -ErrorAction Stop }
        catch { Say "  копия в хранилище НЕ записана: $($_.Exception.Message)" }
    }
    Say "  журнал: $w"
}

function Run-Marker([string]$engineName, [string[]]$bins, [string]$outJson) {
    # rc со процесса, вывод в файл - не из пайпа (память: пайп съедает код).
    $log = Join-Path $Work ("markers-{0}-{1}.out" -f $Tag, $engineName)
    $argv = @('-X', 'utf8', $Script, '--engine', $engineName)
    foreach ($b in $bins) { $argv += @('--bin', $b) }
    $argv += @('--out', $outJson)
    Say ''
    Say ("=== patch_markers --engine {0} ===" -f $engineName)
    Say ("  {0} {1}" -f $Py, ($argv -join ' '))
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $Py; $psi.WorkingDirectory = $Engine; $psi.UseShellExecute = $false
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $o = $p.StandardOutput.ReadToEnd(); $e = $p.StandardError.ReadToEnd(); $p.WaitForExit()
    $txt = $o + "`r`n--- stderr ---`r`n" + $e
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    Set-Content -LiteralPath $log -Value $txt -Encoding UTF8
    foreach ($l in @($txt -split "`r?`n" | Where-Object { $_ -ne '' })) { Say ("    | {0}" -f $l.TrimEnd()) }
    Say ("  rc={0}, вывод: {1}" -f $p.ExitCode, $log)
    return [pscustomobject]@{ rc = $p.ExitCode; text = $txt; log = $log }
}

# строка вердикта штатная: "<engine>: маркеров N/T, коммитов с подтверждённым маркером C из K"
function Get-Verdict([string]$text) {
    $m = [regex]::Match($text, 'маркеров\s+(\d+)/(\d+),\s+коммитов\s+с\s+подтверждённым\s+маркером\s+(\d+)\s+из\s+(\d+)')
    if (-not $m.Success) { return $null }
    return [pscustomobject]@{ found = [int]$m.Groups[1].Value; total = [int]$m.Groups[2].Value
                              cov = [int]$m.Groups[3].Value; commits = [int]$m.Groups[4].Value }
}

Say "=== задача #8: гейт маркеров, комплект $Tag ==="
$fail = 0
foreach ($p in @($Py, $Script, $Registry)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "  ОТКАЗ: нет входа $p"; $fail++ }
}
if ($fail -ne 0) { Say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: замечаний $fail"; Save-Log; exit 2 }

# ожидания - из реестра, носители тоже оттуда: ничего не подставлять руками
$reg = Get-Content -LiteralPath $Registry -Raw | ConvertFrom-Json
$exp = @{ }
foreach ($name in 'strata', 'llama') {
    $e = $reg.engines.$name
    if (-not $e) { Say "  ОТКАЗ: в реестре нет движка $name"; $fail++; continue }
    $exp[$name] = [pscustomobject]@{ total = @($e.list).Count; commits = [int]$e.commits_with_marker
                                     carriers = @($e.carriers) }
    Say ("  реестр: {0} - маркеров {1}, коммитов с маркером {2}, носители: {3}" -f `
        $name, $exp[$name].total, $exp[$name].commits, ($exp[$name].carriers -join ', '))
}
$bins = [ordered]@{ }
foreach ($name in 'strata', 'llama') {
    # без break: проверить ВСЕ входы обоих движков за один прогон, иначе «замечаний 2» недооценивает
    # отсутствие сборки llama и предполёт врёт в меньшую сторону
    $dir = $(if ($name -eq 'strata') { $BuildStrata } else { $BuildLlama })
    $list = @($exp[$name].carriers | ForEach-Object { Join-Path $dir $_ })
    foreach ($b in $list) {
        if (-not (Test-Path -LiteralPath $b)) { Say "  ОТКАЗ: шаг 2 не дал бинарник $b"; $fail++ }
        elseif ((Get-Item -LiteralPath $b).Length -eq 0) { Say "  ОТКАЗ: $b 0 Б"; $fail++ }
        else { Say ("  вход: {0} {1} Б" -f (Split-Path $b -Leaf), (Get-Item -LiteralPath $b).Length) }
    }
    $bins[$name] = $list
}
if ($fail -ne 0) { Say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: замечаний $fail"; Save-Log; exit 2 }
Say 'предполёт зелёный'
if ($PreflightOnly) { Say 'режим -PreflightOnly: patch_markers НЕ запускаю'; Save-Log; exit 0 }

$results = [ordered]@{ }
foreach ($name in 'strata', 'llama') {
    $outJson = Join-Path $Work ("markers-{0}-{1}.json" -f $Tag, $name)
    $r = Run-Marker $name $bins[$name] $outJson
    $v = Get-Verdict $r.text
    $want = $exp[$name]
    # Состояния - строки ('ok'/'fail'/'nofit'), не bool: $true -eq 'nofit' в PowerShell приводит
    # строку к bool (любая непустая = $true) и помечает зелёный прогон как «нет входа» -
    # дефект 16.11 пойман на боевом прогоне sync1622, где оба движка были 24/24 и 5/5.
    if ($r.rc -eq 2) { Say "  {0}: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (rc=2)" -f $name; $results[$name] = 'nofit' }
    elseif ($null -eq $v) { Say "  {0}: ОТКАЗ: rc={1}, но строка вердикта не разобрана - мерке не верю" -f $name, $r.rc; $results[$name] = 'fail' }
    elseif ($r.rc -ne 0 -or $v.found -ne $want.total -or $v.cov -ne $want.commits) {
        Say ("  {0}: ПРОВАЛ - маркеров {1}/{2} (ждём {3}/{3}), коммитов {4}/{5} (ждём {6}/{6}), rc={7}" -f `
            $name, $v.found, $v.total, $want.total, $v.cov, $v.commits, $want.commits, $r.rc)
        $results[$name] = 'fail'
    } else {
        Say ("  {0}: OK - маркеров {1}/{2}, коммитов {3}/{4}, rc=0" -f $name, $v.found, $v.total, $v.cov, $v.commits)
        $results[$name] = 'ok'
    }
}

Say ''
Say '=== сводка гейта маркеров ==='
foreach ($k in $results.Keys) {
    Say ("  {0,-7} {1}" -f $k, $(switch ($results[$k]) { 'ok' { 'OK' } 'nofit' { 'НЕТ ВХОДА' } default { 'ПРОВАЛ' } }))
}
Save-Log
$vals = @($results.Values)
if (@($vals | Where-Object { $_ -eq 'nofit' }).Count -gt 0) { Say 'гейт не состоялся'; exit 2 }
if (@($vals | Where-Object { $_ -ne 'ok' }).Count -eq 0) { Say 'гейт маркеров зелёный'; exit 0 }
Say 'гейт маркеров провален'; exit 1
