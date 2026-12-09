#Requires -Version 7.0
<#
.SYNOPSIS
    Покаталожный замер обрезки интерпретатора для pack_kit.ps1 (задача #361, шаг C).

.DESCRIPTION
    Блок :255-273 в pack_kit.ps1 описывает, сколько байт и файлов вырезано из каждого каталога
    install_only-носителя CPython. Итог там устарел (118 546 618 Б / 2827 файлов), живые числа
    прогона - 114 281 369 Б / 2612 файлов вырезано и 35 592 476 Б / 772 файла в архив. Править
    итог без покаталожной разбивки нельзя: сумма строк перестала бы сходиться.

    Скрипт находит архив cpython-*-install_only.tar.gz на дисках, распаковывает во временный
    каталог (tar.exe по полному пути - GNU tar из Git Bash не знает zip/путей), применяет ТЕ ЖЕ
    правила вырезания, что pack_kit.ps1 ($RUNTIME_CUT_DIRS / _ANY / _GLOBS / _EXT / _FILES),
    считает вырезанное и остаток по каталогам и сверяет итоги с живым замером. Сходимость итога -
    контроль самой меры: если не сходится, разбивке верить нельзя.

    Коды возврата: 0 - замер снят и итог сошёлся; 1 - итог разошёлся (печатается дельта);
    2 - не состоялось (нет архива, распаковка или tar провалились).
#>
[CmdletBinding()]
param(
    [string]$WorkDir = 'E:\tmp\kit495',
    [int]$MaxDepth = 5,
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit495-cut-breakdown.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit495-cut-breakdown.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit495-cut-breakdown.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}

# Правила дословно из pack_kit.ps1 (:274-283)
$CUT_DIRS = @("tcl", "include", "libs", "Lib\venv", "Lib\ensurepip", "Lib\tkinter",
              "Lib\idlelib", "Lib\turtledemo", "Lib\lib2to3")
$CUT_ANY = @("__pycache__")
$CUT_GLOBS = @("Lib\site-packages\pip*")
$CUT_EXT = @(".pdb")
$CUT_FILES = @("DLLs\tcl86t.dll", "DLLs\tk86t.dll", "DLLs\_tkinter.pyd",
               "DLLs\_testbuffer.pyd", "DLLs\_testcapi.pyd", "DLLs\_testclinic.pyd",
               "DLLs\_testconsole.pyd", "DLLs\_testimportmultiple.pyd",
               "DLLs\_testinternalcapi.pyd", "DLLs\_testmultiphase.pyd",
               "DLLs\_testsinglephase.pyd", "DLLs\_ctypes_test.pyd")
$LIVE_CUT_BYTES = 114281369; $LIVE_CUT_FILES = 2612
$LIVE_KEEP_BYTES = 35592476; $LIVE_KEEP_FILES = 772

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Say '=== шаг 1: поиск install_only-архива ==='
$roots = @('C:\tmp', 'E:\tmp', (Join-Path $env:LOCALAPPDATA 'Temp'),
           'C:\Projects\Strata-3060Ti\engine', 'C:\Projects\Strata-3060Ti\engine-kit-kitall')
$found = @()
foreach ($r in $roots) {
    if (-not (Test-Path -LiteralPath $r -PathType Container)) { continue }
    $found += @(Get-ChildItem -LiteralPath $r -Recurse -Depth $MaxDepth -File -Filter '*install_only.tar.gz' -ErrorAction SilentlyContinue)
}
if ($found.Count -eq 0) { Say 'ОТКАЗ: архив install_only.tar.gz не найден в типовых местах'; Save-Log; exit 2 }
$arc = $found | Sort-Object Length -Descending | Select-Object -First 1
Say ("  архив: {0} ({1} Б)" -f $arc.FullName, $arc.Length)

Say ''
Say '=== шаг 2: распаковка ==='
$tree = Join-Path $WorkDir 'python'
if (Test-Path -LiteralPath $tree) { Remove-Item -LiteralPath $tree -Recurse -Force }
New-Item -ItemType Directory -Force -Path $tree | Out-Null
$tar = 'C:\Windows\System32\tar.exe'
& $tar -xzf $arc.FullName -C $tree 2>&1 | Out-Null
$tarRc = $LASTEXITCODE
if ($tarRc -ne 0) { Say ("ОТКАЗ: tar rc={0}" -f $tarRc); Save-Log; exit 2 }
# install_only кладёт дерево в подкаталог python/ - поднимаем его на уровень выше
$inner = Join-Path $tree 'python'
if (Test-Path -LiteralPath $inner -PathType Container) { $root = $inner } else { $root = $tree }
$all = @(Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue)
$allBytes = ($all | Measure-Object -Property Length -Sum).Sum
Say ("  корень: {0}; файлов {1} / {2} Б" -f $root, $all.Count, $allBytes)

Say ''
Say '=== шаг 3: правила вырезания и разбивка по каталогам ==='
function Get-Rel([string]$p) { return ($p.Substring($root.Length).TrimStart('\')) }
$cut = @(); $keep = @()
foreach ($f in $all) {
    $rel = Get-Rel $f.FullName
    $seg = $rel -split '\\'
    $isCut = $false
    foreach ($d in $CUT_DIRS) { if ($rel -eq $d -or $rel.StartsWith($d + '\')) { $isCut = $true; break } }
    if (-not $isCut) { foreach ($a in $CUT_ANY) { if ($seg -contains $a) { $isCut = $true; break } } }
    if (-not $isCut) { foreach ($g in $CUT_GLOBS) { if ($rel -like $g) { $isCut = $true; break } } }
    if (-not $isCut) { if ($CUT_EXT -contains [System.IO.Path]::GetExtension($f.Name)) { $isCut = $true } }
    if (-not $isCut) { if ($CUT_FILES -contains $rel) { $isCut = $true } }
    if ($isCut) { $cut += [pscustomobject]@{ Rel = $rel; Len = $f.Length } }
    else { $keep += [pscustomobject]@{ Rel = $rel; Len = $f.Length } }
}
$cutBytes = ($cut | Measure-Object -Property Len -Sum).Sum
$keepBytes = ($keep | Measure-Object -Property Len -Sum).Sum
Say ("  ВЫРЕЗАНО: {0} файлов / {1} Б; ОСТАТОК: {2} файлов / {3} Б" -f $cut.Count, $cutBytes, $keep.Count, $keepBytes)
Say ''
Say '  по верхнему каталогу (вырезано):'
$groups = $cut | Group-Object { (($_.Rel -split '\\')[0]) } | Sort-Object { ($_.Group | Measure-Object -Property Len -Sum).Sum } -Descending
foreach ($g in $groups) {
    $b = ($g.Group | Measure-Object -Property Len -Sum).Sum
    Say ("    {0,-28} {1,8} Б / {2,5}" -f $g.Name, $b, $g.Count)
}
Say ''
Say '  по правилам:'
foreach ($d in $CUT_DIRS) {
    $g = @($cut | Where-Object { $_.Rel -eq $d -or $_.Rel.StartsWith($d + '\') })
    if (-not $g.Count) { Say ("    {0,-28} 0 Б / 0" -f $d); continue }
    Say ("    {0,-28} {1,8} Б / {2,5}" -f $d, ($g | Measure-Object -Property Len -Sum).Sum, $g.Count)
}
foreach ($a in $CUT_ANY) {
    $g = @($cut | Where-Object { ($_.Rel -split '\\') -contains $a })
    Say ("    {0,-28} {1,8} Б / {2,5}" -f $a, ($g | Measure-Object -Property Len -Sum).Sum, $g.Count)
}
foreach ($gl in $CUT_GLOBS) {
    $g = @($cut | Where-Object { $_.Rel -like $gl })
    Say ("    {0,-28} {1,8} Б / {2,5}" -f $gl, ($g | Measure-Object -Property Len -Sum).Sum, $g.Count)
}

Say ''
Say '=== шаг 4: сверка с живым замером ==='
$dCutB = [long]$cutBytes - $LIVE_CUT_BYTES
$dCutF = $cut.Count - $LIVE_CUT_FILES
$dKeepB = [long]$keepBytes - $LIVE_KEEP_BYTES
$dKeepF = $keep.Count - $LIVE_KEEP_FILES
Say ("  вырезано: замер {0} Б / {1}, живой {2} / {3}  -> дельта {4} Б / {5}" -f $cutBytes, $cut.Count, $LIVE_CUT_BYTES, $LIVE_CUT_FILES, $dCutB, $dCutF)
Say ("  остаток:  замер {0} Б / {1}, живой {2} / {3}  -> дельта {4} Б / {5}" -f $keepBytes, $keep.Count, $LIVE_KEEP_BYTES, $LIVE_KEEP_FILES, $dKeepB, $dKeepF)
if ($dCutB -eq 0 -and $dCutF -eq 0 -and $dKeepB -eq 0 -and $dKeepF -eq 0) {
    Say ''
    Say 'ВЫВОД: разбивка сходится с живым итогом - её можно вписывать в pack_kit.ps1 :255-273.'
    Save-Log; exit 0
}
Say ''
Say 'ВЫВОД: разбивка НЕ сходится с живым итогом - вписывать нельзя, сперва объяснить дельту.'
Save-Log
exit 1
