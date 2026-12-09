# Префлайт носителя перед запуском: BOM, разбор парсером, скан утечек, размер.
# Режим -Prose добавляет флаг --prose (для прозы: .md, тела коммитов); без него — позиционный скан кода.
# Запуск: pwsh -NoProfile -File check_carrier_2026-11-16_2339.ps1 -Path <файл> [-Prose]
# Коды: 0 = носитель готов; 1 = находки скана; 2 = ошибки парсера; 3 = файл не найден.

param(
    [Parameter(Mandatory = $true)][string]$Path,
    [switch]$Prose
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path -LiteralPath $Path)) { Write-Host "  файла нет: $Path"; exit 3 }
$full = (Resolve-Path -LiteralPath $Path).Path
$bytes = [System.IO.File]::ReadAllBytes($full)
$hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
Write-Host ("  файл: {0} ({1} байт, BOM до: {2})" -f $full, $bytes.Length, $hasBom)
if (-not $hasBom) {
    $bom = [byte[]](0xEF, 0xBB, 0xBF)
    $out = New-Object byte[] ($bytes.Length + 3)
    [Array]::Copy($bom, 0, $out, 0, 3)
    [Array]::Copy($bytes, 0, $out, 3, $bytes.Length)
    [System.IO.File]::WriteAllBytes($full, $out)
    Write-Host ("  BOM дописан, размер стал {0} байт" -f ((Get-Item -LiteralPath $full).Length))
}

$errs = @(); $toks = @()
if ($full -match '\.ps1$') {
    $t = $null; $e = $null
    # Сигнатура: ParseFile(имя, [ref]Token[] tokens, [ref]ParseError[] errors) — порядок аргументов
    # именно такой; переставить местами = меряет токены как ошибки (пустые Message, ложный rc=2).
    [void][System.Management.Automation.Language.Parser]::ParseFile($full, [ref]$t, [ref]$e)
    $toks = @($t); $errs = @($e)
    Write-Host ("  парсер: токенов {0}, ошибок {1}" -f $toks.Count, $errs.Count)
    foreach ($x in $errs) { Write-Host ("    стр.{0}: {1}" -f $x.Extent.StartLineNumber, $x.Message) }
} else {
    Write-Host '  парсер: пропущен (не .ps1)'
}
$lines = @(Get-Content -LiteralPath $full).Count
Write-Host ("  строк: {0}" -f $lines)

$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
if ($Prose) {
    $scan = & 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe' -X utf8 `
        'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py' --prose $full 2>&1
} else {
    $scan = & 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe' -X utf8 `
        'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py' $full 2>&1
}
$rc = $LASTEXITCODE
Write-Host ("  leakcheck по носителю: rc={0}, строк вывода {1}" -f $rc, @($scan).Count)
foreach ($l in ($scan | Select-Object -First 20)) { Write-Host "    $l" }

if (@($errs).Count -gt 0) { Write-Host 'ИТОГ: носитель не разбивается — парсер даёт ошибки'; exit 2 }
if ($rc -ne 0) { Write-Host 'ИТОГ: скан нечист (или проверка не состоялась, rc=2)'; exit 1 }
Write-Host 'ИТОГ: носитель готов к запуску'
exit 0
