# =============================================================================
# sync17: собрать меры вечера в хранилище glm\2026-11-17_session (копия, не перенос).
# =============================================================================
# Почему копия, а не mv: исходники остаются на местах до приёмки - E:\tmp чистят и
# другие диалоги, а каталог мер сборки (C:\Projects\...\dist) нужен штатным меркам
# приёмки по своим путям. Приёмка - побайтовая: SHA256 источника и копии обязаны совпасть.
# Режимы: по умолчанию - только список (DryRun, ничего не пишет); -Copy - копирует.
# Запуск: pwsh -NoProfile -ExecutionPolicy Bypass -File sync17_collect_2026-11-17.ps1 [-Copy]
#requires -Version 7.0
[CmdletBinding()]
param(
    [switch] $Copy,
    [string] $Tag = 'sync1715'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$Store = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session"
# Дата, а не только имя: в E:\tmp живут вчерашние замеры с теми же префиксами (sync1611-*,
# sync1622-* - их имя тоже начинается на sync16), а чужие файлы в хранилище этого вечера
# быть не должно. Собственный вывод этой мерки (sync17_*) исключён, чтобы не копировать себя.
$Today = (Get-Date).Date
$SrcTmp = @(Get-ChildItem -LiteralPath 'E:\tmp' -File -Filter 'sync1*.out' -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -ge $Today -and $_.Name -notlike 'sync17_*' })
$SrcDist = @(Get-ChildItem -LiteralPath "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-$Tag" `
        -File -ErrorAction SilentlyContinue)

function Sec([string]$Text) {
    Write-Output ''
    Write-Output ('###### ' + $Text + ' ######')
}

Sec ("1. кандидаты: E:\tmp (мерки) {0} шт., dist\gpu-infer-kit-{1} (прогон) {2} шт." -f
    $SrcTmp.Count, $Tag, $SrcDist.Count)
$rows = @()
foreach ($f in $SrcTmp) {
    $rows += [pscustomobject]@{ src = $f.FullName; dst = (Join-Path $Store ('measure-logs\' + $f.Name)) }
}
foreach ($f in $SrcDist) {
    $rows += [pscustomobject]@{ src = $f.FullName; dst = (Join-Path $Store ("local-build\$Tag\" + $f.Name)) }
}
foreach ($r in $rows) {
    $len = (Get-Item -LiteralPath $r.src).Length
    Write-Output ("  {0,12} Б  {1}" -f $len, $r.src)
}
$total = ($rows | ForEach-Object { (Get-Item -LiteralPath $_.src).Length } | Measure-Object -Sum).Sum
Write-Output ("  итого {0} файлов, {1} Б" -f $rows.Count, [int]$total)

if (-not $Copy) {
    Sec '2. режим DryRun'
    Write-Output '  ничего не записано; для копирования нужен явный -Copy'
    return
}

Sec '2. копирование и побайтовая приёмка'
$bad = @()
foreach ($r in $rows) {
    $dstDir = Split-Path $r.dst -Parent
    if (-not (Test-Path -LiteralPath $dstDir)) {
        $null = New-Item -ItemType Directory -Path $dstDir -Force
    }
    Copy-Item -LiteralPath $r.src -Destination $r.dst -Force
    $a = (Get-FileHash -LiteralPath $r.src -Algorithm SHA256).Hash
    $b = (Get-FileHash -LiteralPath $r.dst -Algorithm SHA256).Hash
    $ok = ($a -eq $b)
    if (-not $ok) { $bad += $r.src }
    Write-Output ("  {0}  {1}" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $r.dst)
}
Write-Output ("  расхождений хэшей: {0}" -f $bad.Count)
if ($bad.Count) { Write-Output ('  битые копии: ' + ($bad -join ', ')); exit 1 }
Write-Output '  приёмка: все копии побайтово равны источникам'
