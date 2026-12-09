# Контроль: что в архиве-переносе лежит свежая копия каждого носителя, а не то, что было на момент
# сборки. Сразу после сборки архив мог быть зелёным, но если ПОСЛЕ него правил любой отгружаемый
# файл - на удалённую машину уедит старая редакция, и никакая приёмка на моей машине этого не
# покажет. Мера сравнивает sha256 записи архива с его оригиналом и не даёт «зелёному» вердикту
# состояться на молчаливом пропуске: отсутствующий оригинал - находка, а не «skip».
#
# Два вида оригиналов: тексты, которые я держу в glm\scripts (зонд, инструкция, раздаточный лист),
# и правленые файлы комплекта, у которых нет копии в scripts - их оригинал живёт внутри архива-
# входа добора (E:\tmp\kit-webui-fix.zip), оттуда же они попали в перенос.
#
# Коды: 0 - все копии идентичны; 1 - находка (расхождение либо отсутствующий оригинал);
# 2 - проверка не состоялась (нет переноса, нет входа добора, нет tar.exe, пустой список).
#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$Zip = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session\kit572-transfer-2026-11-15.zip',
    [string]$SrcZip = 'E:\tmp\kit-webui-fix.zip',
    [string]$Scripts = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

# from: 'scripts' - оригинал файлом в glm\scripts; 'dobor' - оригинал записью внутри входа добора.
$map = @(
    @{ in = 'kit572_foreign_ceiling_probe_2026-11-14.ps1'; from = 'scripts'; src = 'kit572_foreign_ceiling_probe_2026-11-14.ps1' },
    @{ in = 'HOWTO-RU.md';                        from = 'scripts'; src = 'kit572_transfer_howto_2026-11-15.md' },
    @{ in = 'kit572_probe_handout_2026-11-15.md'; from = 'scripts'; src = 'kit572_probe_handout_2026-11-15.md' },
    @{ in = 'kit/recommend.py';                   from = 'dobor';   src = 'kit/recommend.py' },
    @{ in = 'kit/start.ps1';                      from = 'dobor';   src = 'kit/start.ps1' },
    @{ in = 'kit/serve/server.py';                from = 'dobor';   src = 'kit/serve/server.py' },
    @{ in = 'kit/strata_cli/cli.py';              from = 'dobor';   src = 'kit/strata_cli/cli.py' }
)

$tar = 'C:\Windows\System32\tar.exe'
if (-not (Test-Path -LiteralPath $tar))  { Write-Host 'проверка не состоялась: нет tar.exe'; exit 2 }
if (-not (Test-Path -LiteralPath $Zip))  { Write-Host "проверка не состоялась: нет архива $Zip"; exit 2 }
if (-not (Test-Path -LiteralPath $SrcZip)) { Write-Host "проверка не состоялась: нет входа добора $SrcZip"; exit 2 }

function Get-FromZip([string]$zip, [string]$entry, [string]$dst) {
    <# Распаковка одной записи. Каталог создаётся ПОЛНЫМ путём: у -C должен быть каталог, а не его
       родитель, иначе bsdtar отвечает «could not chdir» и все семь записей выглядят отсутствующими.
       Обратные слеши bsdtar принимает как есть (он их и пишет в листинг), поэтому путь на диске
       нормализуется до слешей Windows - иначе Test-Path промахнётся. #>
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    $out = & $tar -x -f $zip -C $dst $entry 2>&1
    if ($LASTEXITCODE -ne 0) { return @{ ok = $false; why = (@($out) -join ' ') } }
    $file = Join-Path $dst ($entry -replace '/', '\')
    if (-not (Test-Path -LiteralPath $file)) { return @{ ok = $false; why = 'распаковалось, но файла на месте нет' } }
    return @{ ok = $true; file = $file }
}

$tmp = Join-Path $env:TEMP ('kit572-verify-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
# Разделители в листинге bsdtar - не гарантия: вложенные записи этого переноса лежат через прямой
# слеш (замерено 15.11 по -t), а в листинге комплекта из Actions те же пути печатались обратными.
# Поэтому имя записи берётся из фактического листинга, а не из списка: матчинг по нормализованному
# слешу, и «нет такой записи» означает отсутствие файла, а не мою догадку о слеше.
$listZip = @(& $tar -t -f $Zip 2>&1 | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
if (-not $listZip.Count) { Write-Host 'проверка не состоялась: листинг переноса пуст'; exit 2 }
function Resolve-Entry([string[]]$listing, [string]$want) {
    $n = $want -replace '\\', '/'
    foreach ($e in $listing) { if (($e -replace '\\', '/') -eq $n) { return $e } }
    return $null
}
$fail = 0
$checked = 0
try {
    foreach ($p in $map) {
        $entry = Resolve-Entry $listZip $p.in
        if (-not $entry) { Write-Host "[FAIL] в переносе нет записи $($p.in) (листинг её не содержит)"; $fail++; continue }
        $orig = $null
        if ($p.from -eq 'scripts') {
            $orig = Join-Path $Scripts $p.src
            # Нет оригинала - это моя ошибка в списке, а не «не измерялось»: молча пропускать запись
            # значит получить зелёный вердикт над разрушенным контролем.
            if (-not (Test-Path -LiteralPath $orig)) { Write-Host "[FAIL] оригинал не найден: $orig"; $fail++; continue }
        }
        $a = Get-FromZip $Zip $entry (Join-Path $tmp 'dst')
        if (-not $a.ok) { Write-Host "[FAIL] в переносе нет записи $($p.in): $($a.why)"; $fail++; continue }
        if ($p.from -eq 'dobor') {
            $b = Get-FromZip $SrcZip $p.src (Join-Path $tmp 'src')
            if (-not $b.ok) { Write-Host "[FAIL] во входе добора нет $($p.src): $($b.why)"; $fail++; continue }
            $orig = $b.file
        }
        $h1 = (Get-FileHash -LiteralPath $a.file -Algorithm SHA256).Hash
        $h2 = (Get-FileHash -LiteralPath $orig -Algorithm SHA256).Hash
        $checked++
        if ($h1 -eq $h2) {
            Write-Host ("  ok   {0} - {1} байт, sha256 {2}" -f $p.in, (Get-Item -LiteralPath $a.file).Length, $h1.Substring(0, 16))
        } else {
            Write-Host ("  [FAIL] {0}: в переносе {1}, оригинал {2} - копия отстала" -f $p.in, $h1.Substring(0, 16), $h2.Substring(0, 16))
            $fail++
        }
    }
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host ("вход: {0} {1} байт, носителей в списке: {2}" -f (Split-Path $Zip -Leaf), (Get-Item -LiteralPath $Zip).Length, $map.Count)
if (-not $checked) { Write-Host 'проверка не состоялась: ни одного сравнения'; exit 2 }
Write-Host "вердикт: сравнено=$checked находок=$fail"
if ($fail) { exit 1 }
exit 0
