<#
Мера П.2 задачи #361: что именно делает вендор доступным автономному интерпретатору комплекта -
переменную окружения PYTHONPATH или файл pythonNN._pth.

Требование пользователя дословно: «embeddable игнорирует PYTHONPATH при наличии python314._pth -
vendor обязан быть дописан в ._pth (разрешение от каталога python.exe), а не задан переменной
среды». Прогон kit414 по носителю дал 3384 записи и 0 файлов ._pth: в комплекте лежит
python-build-standalone install_only, а не embeddable. Нуля в списке записей мало - надо измерить
сам МЕХАНИЗМ, потому что правка планов обрезки, переезд на другую сборку или 3.14 способны
принести ._pth, и тогда start.ps1 молча потерял бы вендор.

Первый вариант этой меры был с дефектом, который поймали прогоном (glm/2026-11-14_session/
kit416-pth-diag.txt): синтетический ._pth скопирован из embeddable-канона («python3xx.zip, .,
Lib\site-packages»), а в install_only stdlib лежит в каталоге Lib и zip-архива нет - интерпретатор
падал на «No module named 'encodings'» и прогон измерял битый носитель, а не поиск модулей.
Здесь базовый ._pth содержит Lib, поэтому stdlib живёт и различается ровно один момент - судьба
вендора.

Прогоны (каждый ожидание проверяет отдельно, итог даётся только при полном совпадении):
  A ._pth нет, PYTHONPATH пуст      -> импорт вендора ПАДАЕТ   (при текущем носителе вендор доходит
                                      исключительно через переменную)
  B ._pth нет, PYTHONPATH=vendor    -> импорт вендора ПРОХОДИТ (механизм start.ps1 на текущем
                                      носителе законен)
  C ._pth есть, PYTHONPATH=vendor   -> импорт вендора ПАДАЕТ, при этом stdlib и нативные модули
                                      живы: это и есть «переменная игнорируется», а не «всё сломано»
  D ._pth есть + строка вендора, PYTHONPATH пуст -> ПРОХОДИТ   (путь разрешается ОТ КАТАЛОГА
                                      python.exe - форма, которую требует пользователь)
  E ._pth есть + строка вендора, PYTHONPATH=несуществующий -> ПРОХОДИТ (значение переменной
                                      безразлично: она не участвует)

Коды выхода: 0 - механизм измерен и совпал с ожиданиями, 1 - расхождение прогона,
2 - проверка не состоялась (нет носителя, дайджест не совпал, распаковка не удалась).
#>
param(
    [string]$Archive = "",
    [string]$Work = "E:\tmp\kit415-pth-mech"
)

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not $Archive) {
    $cache = Join-Path ([System.IO.Path]::GetTempPath()) 'strata-packaging-cache'
    $Archive = Join-Path $cache 'cpython-3.12.15_20261009-x86_64-pc-windows-msvc-install_only.tar.gz'
}
$EXPECT_SHA = "194c8f0d9e0de6f1c4576e5dfa67819a48c764be87608b74b8ad43387a57b93b"

Write-Host "носитель : $Archive"
if (-not (Test-Path -LiteralPath $Archive -PathType Leaf)) {
    Write-Host "ИТОГ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ - носителя нет на диске"
    exit 2
}
$fi = Get-Item -LiteralPath $Archive
$sha = (Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash.ToLower()
Write-Host ("размер  : {0:N0} Б, sha256 = {1}" -f $fi.Length, $sha)
if ($sha -ne $EXPECT_SHA) {
    Write-Host "ИТОГ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ - дайджест не совпал с заложенным в pack_kit.ps1"
    exit 2
}

# Раскладка повторяет комплект один в один: kit\runtime\python (содержимое архивного каталога
# python) и kit\vendor\py3-none-any - иначе измерение относится к другой папке.
if (Test-Path -LiteralPath $Work) { Remove-Item -LiteralPath $Work -Recurse -Force }
$stage = Join-Path $Work 'kit'
New-Item -ItemType Directory -Path (Join-Path $stage 'runtime') -Force | Out-Null
& 'C:\Windows\System32\tar.exe' -x -f $Archive -C (Join-Path $stage 'runtime')
if ($LASTEXITCODE -ne 0) {
    Write-Host "ИТОГ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ - распаковка носителя не удалась (rc=$LASTEXITCODE)"
    exit 2
}
$runtime = Join-Path $stage 'runtime\python'
$py = Join-Path $runtime 'python.exe'
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
    Write-Host "ИТОГ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ - после распаковки нет $py"
    exit 2
}
# Имя файла режима берём из версии распакованного интерпретатора, а не угадываем.
$vi = ((& $py -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>&1) | Out-String).Trim()
$vmn = ((& $py -c "import sys; print('%d%d' % sys.version_info[:2])" 2>&1) | Out-String).Trim()
$tag = "python$vmn._pth"
Write-Host ("интерпретатор : python {0}, файл режима назывался бы {1}" -f $vi, $tag)
Write-Host ("записей ._pth в распакованном дереве : {0}" -f
            @(Get-ChildItem -LiteralPath $runtime -Filter '*._pth' -File).Count)

# Синтетический pure-пакет вместо jinja2: мера про МЕХАНИЗМ поиска, ей безразлично чьё имя
# импортируется - зато прогон не зависит от сети и от того, скачаны ли колёса.
$vendor = Join-Path $stage 'vendor\py3-none-any'
New-Item -ItemType Directory -Path (Join-Path $vendor 'kit415probe') -Force | Out-Null
Set-Content -LiteralPath (Join-Path $vendor 'kit415probe\__init__.py') -Value "MARK = 'vendor'" -Encoding ascii

$logs = @()
function Invoke-Py([string]$Label, [string]$Code) {
    Push-Location $runtime
    try { $out = ((& $py -c $Code 2>&1) | Out-String) } finally { Pop-Location }
    $rc = $LASTEXITCODE
    $tail = @(($out -split "`r?`n") | Where-Object { $_ -ne '' })
    $script:logs += "----- $Label (rc=$rc)`n" + ($tail -join "`n")
    $brief = if ($tail.Count -gt 0) { $tail[-1] } else { "" }
    if ($brief.Length -gt 78) { $brief = $brief.Substring(0, 78) + '...' }
    return @{ rc = $rc; tail = $brief; all = ($tail -join ' || ') }
}
function Set-Pp([string]$Value) {
    if ($Value) { Set-Item -Path 'Env:PYTHONPATH' -Value $Value }
    else { Remove-Item -LiteralPath 'Env:PYTHONPATH' -ErrorAction SilentlyContinue }
}

$VENDOR_IMP = "import kit415probe; print('VENDOR-OK', kit415probe.MARK)"
# Нативные модулы - отдельная проба: они лежат в DLLs, и если ._pth их не перечисляет, то
# «vendor дописан, а морда всё равно падает» - правка обязана это учитывать.
$NATIVE = "import json, socket, ssl, sqlite3; print('NATIVE-OK')"
$FLAGS = "import sys; print('flags', 'isolated=%d' % sys.flags.isolated, " +
         "'safe_path=%d' % sys.flags.safe_path); print('path', sys.path)"

$rows = @()
function Probe([string]$Step, [string]$Want, $R) {
    $script:rows += [pscustomobject]@{ step = $Step; want = $Want; rc = $R.rc; tail = $R.tail }
}

# ---------------- A: ._pth нет, переменной нет -> вендор недоступен ----------------
Set-Pp ""
Probe "A  ._pth нет, PYTHONPATH пуст" 'FAIL' (Invoke-Py "A vendor" $VENDOR_IMP)

# ---------------- B: ._pth нет, PYTHONPATH=vendor -> вендор доступен ----------------
Set-Pp $vendor
$r = Invoke-Py "B flags/path" $FLAGS
Write-Host ("   B sys.flags/path: {0}" -f $r.all)
Probe "B  ._pth нет, PYTHONPATH=vendor" 'OK' (Invoke-Py "B vendor" $VENDOR_IMP)

# ---------------- C: ._pth есть, PYTHONPATH верный -> переменная игнорируется ----------
# Базовый ._pth: zip (в install_only его нет, строка просто не используется), каталог exe, Lib
# (stdlib в этом носителе) и site-packages. Без Lib интерпретатор не инициализируется вовсе -
# ровно та ошибка, из-за которой первый вариант меры дал ложно красные C..E.
$base = @("python$vmn.zip", ".", "Lib", "Lib\site-packages", "DLLs")
$pth = Join-Path $runtime $tag
Set-Content -LiteralPath $pth -Value $base -Encoding ascii
Write-Host ("создан {0}: {1}" -f $tag, ((Get-Content -LiteralPath $pth) -join ' | '))
Set-Pp $vendor
$r = Invoke-Py "C flags/path" $FLAGS
Write-Host ("   C sys.flags/path: {0}" -f $r.all)
Probe "C2 ._pth есть, stdlib+нативные (socket/ssl/sqlite3)" 'OK' (Invoke-Py "C native" $NATIVE)
Probe "C  ._pth есть, PYTHONPATH=vendor (верный!)" 'FAIL' (Invoke-Py "C vendor" $VENDOR_IMP)

# ---------------- D: путь вендора дописан в ._pth относительно каталога exe ------------
$rel = '..\..\vendor\py3-none-any'
Set-Content -LiteralPath $pth -Value ($base + $rel) -Encoding ascii
Set-Pp ""
Probe "D  ._pth + '$rel', PYTHONPATH пуст" 'OK' (Invoke-Py "D vendor" $VENDOR_IMP)

# ---------------- E: ._pth исправлен, PYTHONPATH недостижим -> переменная не читается ---
Set-Pp (Join-Path $Work 'no-such-dir')
Probe "E  ._pth + '$rel', PYTHONPATH=несуществующий" 'OK' (Invoke-Py "E vendor" $VENDOR_IMP)

# ---------------- F: обратный контроль к D - ._pth БЕЗ строки вендора ------------------
Set-Content -LiteralPath $pth -Value $base -Encoding ascii
Set-Pp $vendor
Probe "F  ._pth без строки вендора, PYTHONPATH=vendor" 'FAIL' (Invoke-Py "F vendor" $VENDOR_IMP)

Remove-Item -LiteralPath $pth -Force -ErrorAction SilentlyContinue
Set-Pp ""

$rows | Format-Table -AutoSize | Out-String -Width 220 | Write-Host
Write-Host "`n================ полные логи прогонов ================"
foreach ($l in $logs) { Write-Host $l }

$bad = @($rows | Where-Object {
    $ok = if ($_.want -eq 'OK') { $_.rc -eq 0 } else { $_.rc -ne 0 }
    -not $ok
})
if ($bad.Count -gt 0) {
    Write-Host (("ИТОГ: РАСХОЖДЕНИЕ - {0} прогон(ов) из {1} дали не то, что ожидаемо; модель поиска " +
                "в этом носителе отличается, вывод о PYTHONPATH/._pth не даётся") -f $bad.Count, $rows.Count)
    exit 1
}
$verdict = ("ИТОГ: механизм измерен, {0} прогонов совпали с ожиданиями. Пока в kit\runtime\python " +
            "нет файла ._pth, вендор доходит ИСКЛЮЧИТЕЛЬНО через PYTHONPATH (A падает, B жив). " +
            "Как только ._pth появляется, sys.path сворачивается в его строки (isolated=1, " +
            "import site=0), верная переменная окружения игнорируется молча (C и F падают), а " +
            "stdlib и нативные модули живут - значит на упаковке путь вендора обязан дописываться " +
            "в сам ._pth относительно каталога python.exe (D жив, E безразлична переменная).") -f $rows.Count
Write-Host $verdict
exit 0
