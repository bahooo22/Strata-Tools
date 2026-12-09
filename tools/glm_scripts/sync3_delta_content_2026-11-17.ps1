# Содержание дельты апстрима для БУДУЩЕГО тела коммита: read-only, головы и индекс не трогает.
#
# Зачем. Тело обязано описывать этот дифф цифрами из numstat, а окно мержа начнётся ночью, когда
# писать текст по памяти поздно. Здесь снимается ровно то, что потом пойдёт в «Что изменено?»:
# merge-base, покоммитный shortstat и разделение на «трогает компилируемые пути» / «не трогает».
# ВНИМАНИЕ: цифры этого замера НЕ подставляются в тело - тело пишется по E:/tmp/sync3_numstat.txt
# (staged-дельта после merge --no-commit), здесь только смысл правок.
#
# Запуск: pwsh -NoProfile -File sync3_delta_content_2026-11-17.ps1
# Коды: 0 - список снят; 3 - не состоялся git-вызов.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$UP = 'refs/remotes/origin/master'

function G([string[]]$A) {
    # Штатный stderr git ('From https://...') не считается ошибкой: признак отказа - только код.
    $out = & git -C $Llama @A 2>&1
    $lines = @($out | ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { [string]$_ }
    })
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = ($lines -join "`n"); Lines = $lines }
}

Write-Host ("часы: {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Date))
Write-Host ''
Write-Host '=== 0. база мержа и размер дельты ==='
$mb = (G @('merge-base', 'HEAD', $UP)).Text
if ($mb -eq '') { Write-Host '  merge-base не снят'; exit 3 }
Write-Host ("  merge-base = {0}" -f ($mb.Substring(0, 9)))
$behind = (G @('rev-list', '--count', ("HEAD.." + $UP))).Text
Write-Host ("  коммитов апстрима без нас: $behind")
Write-Host ''
Write-Host '=== 1. покоммитно: shortstat + пути ==='
# Одной точкой, без конвейеров: 'A..B' подаётся двумя отдельными элементами массива - склейка в
# один аргумент давала 'fatal: ambiguous argument' на прошлом вечере.
$ids = @(G @('rev-list', ("HEAD.." + $UP))).Lines | Where-Object { $_ }
foreach ($id in ($ids | Select-Object -First 100)) {
    $one = (G @('log', '-1', '--format=%h %s', $id)).Text
    $sum = (G @('show', '--shortstat', '--format=', $id)).Lines | Where-Object { $_ -match 'changed' }
    $paths = @(G @('show', '--name-only', '--format=', $id)).Lines | Where-Object { $_ }
    $comp = @($paths | Where-Object {
        $_ -match '^(ggml/src/ggml-cuda|ggml/src/ggml-blas|src/|include/|common/|tools/(server|define|llama-)|examples/mtmd/)' })
    Write-Host ("  {0}" -f $one)
    Write-Host ("      {0}; файлов {1}; в компилируемых путях {2}" -f ($sum -join ' '), @($paths).Count, @($comp).Count)
    foreach ($p in @($comp) | Select-Object -First 6) { Write-Host ("        {0}" -f $p) }
}
Write-Host ''
Write-Host '=== 2. суммарный shortstat всей дельты (для сверки с numstat мержа) ==='
$s2 = G @('diff', '--shortstat', $mb, $UP)
foreach ($l in $s2.Lines) { if ($l) { Write-Host "  $l" } }
Write-Host '  то же по компилируемым путям:'
$s3 = G @('diff', '--shortstat', $mb, $UP, '--', 'ggml/src/ggml-cuda', 'src', 'include', 'common', 'tools/server')
foreach ($l in $s3.Lines) { if ($l) { Write-Host "    $l" } }
Write-Host ''
Write-Host '=== 3. ОЖИДАЕМАЯ staged-дельта мержа (diff --numstat HEAD...UP от merge-base) ==='
# Трёхточие здесь нужно НАМЕРЕННО: merge --no-commit кладёт в индекс изменение theirs относительно
# БАЗЫ мержа, а не относительно HEAD, и именно эта дельта даёт +N/-M для тела. Сверяется в окне с
# фактическим git diff --cached --numstat; при расхождении правое берег (факт), не этот прогноз.
$pred = G @('diff', '--numstat', ('HEAD...' + $UP))
if ($pred.Rc -ne 0) { Write-Host ("  rc={0}: {1}" -f $pred.Rc, $pred.Text); exit 3 }
$pa = 0; $pd = 0; $pb = 0
foreach ($l in @($pred.Lines | Where-Object { $_ })) {
    $p = $l -split "`t"
    if ($p[0] -eq '-' -or $p[1] -eq '-') { $pb++; Write-Host ("      БИНАРНЫЙ {0}" -f $p[2]); continue }
    $pa += [int]$p[0]; $pd += [int]$p[1]
    Write-Host ("      {0,-6}{1,-6}{2}" -f ('+' + $p[0]), ('-' + $p[1]), $p[2])
}
Write-Host ("  прогноз: записей {0}; суммарно +{1}/-{2}; бинарных {3}" -f @($pred.Lines | Where-Object { $_ }).Count, $pa, $pd, $pb)
Write-Host ''
Write-Host 'ИТОГ: список снят, головы и индекс не изменены (fetch здесь не выполнялся)'
exit 0
