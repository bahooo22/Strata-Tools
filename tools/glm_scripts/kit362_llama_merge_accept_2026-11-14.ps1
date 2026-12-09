# Приёмка мержа origin/master в kit-all-sync (llama-kit, worktree репы llama.cpp).
# Мерка обязана различать: 0 = всё зелёное, 1 = находки, 2 = проверка не состоялась.
$ErrorActionPreference = 'Continue'
# PS 5.1 печатает консоль в OEM-кодовой странице; обёртка читает вывод как UTF-8, поэтому
# кириллица мерки должна уходить в UTF-8 явно.
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$repo = 'C:\Projects\Strata-3060Ti\llama-kit'
$ours = 'b206f728c'          # tip kit-all-sync до мержа
$base = '81f21f4b2'          # прежний merge-base с origin/master
$scratch = 'E:\tmp\kit362-merge-ours.patch'
$bad = 0

function G([string[]]$args_) {
    & git -C $repo @args_ 2>&1
}

# Байтовый дамп git-вывода в файл: через cmd-перенаправление, иначе PS 5.1 перекодирует
# кириллицу из cp866 в UTF-16 и патч станет неприменимым.
function Dump([string[]]$args_, [string]$dest) {
    $q = ($args_ | ForEach-Object { '"' + ($_ -replace '"', '\"') + '"' }) -join ' '
    & cmd.exe /c "git -C ""$repo"" $q > ""$dest"""
    return $LASTEXITCODE
}

$tail = 'E:\tmp\kit362-apply.log'

# Вывод git apply идёт в stderr; в PS 5.1 он превращается в ErrorRecord и пачкает отчёт,
# поэтому перенаправление делаю cmd'ом в файл и печатаю хвост с кодом возврата.
function Run-Apply([string]$patchFile, [switch]$BeVerbose) {
    $v = if ($BeVerbose) { '--verbose' } else { '' }
    & cmd.exe /c "git -C ""$repo"" apply --reverse --check $v ""$patchFile"" > ""$tail"" 2>&1"
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $tail -ErrorAction SilentlyContinue)
    Write-Host ("  вывод меры: {0} строк, rc={1}" -f $lines.Count, $rc)
    ($lines | Select-Object -Last 5) | ForEach-Object { Write-Host "  | $_" }
    return $rc
}

if (-not (Test-Path -LiteralPath $scratch)) {
    New-Item -ItemType Directory -Path (Split-Path -LiteralPath $scratch) -Force | Out-Null
}

# ---- префлайт: мерж активен, незакрытых конфликтов нет
$gitdir = (G @('rev-parse', '--git-dir')) | Select-Object -First 1
if (-not [System.IO.Path]::IsPathRooted($gitdir)) { $gitdir = Join-Path $repo $gitdir }
$mergeHead = Join-Path $gitdir 'MERGE_HEAD'
if (-not (Test-Path -LiteralPath $mergeHead)) {
    Write-Host '[NOT MEASURED] MERGE_HEAD нет - мерж не активен, мерить нечего'
    exit 2
}
$conflicts = @(G @('diff', '--name-only', '--diff-filter=U'))
Write-Host ("MERGE_HEAD = {0}" -f (Get-Content -LiteralPath $mergeHead -Raw).Trim())
Write-Host ("конфликтов незакрытых: {0}" -f $conflicts.Count)
if ($conflicts.Count -gt 0) {
    Write-Host '[NOT MEASURED] есть незакрытые конфликты - приёмку проводить после разбора'
    exit 2
}

# ---- размер входа: staged numstat
$num = @(G @('diff', '--cached', '--numstat')) | Where-Object { $_ -match '\t' }
$add = 0; $del = 0
foreach ($l in $num) { $p = $l -split "`t"; $add += [int]$p[0]; $del += [int]$p[1] }
Write-Host ("вход: путей={0} +{1} -{2}" -f $num.Count, $add, $del)
if ($num.Count -lt 50) {
    Write-Host '[NOT MEASURED] вход подозрительно мал - numstat не снят'
    exit 2
}

# ---- апстримные и наши коммиты
$up = @(G @('rev-list', '--count', "$base..MERGE_HEAD"))
$ourN = @(G @('rev-list', '--count', "$base..$ours"))
Write-Host ("коммитов апстрима: {0}; наших: {1}" -f $up[0], $ourN[0])

# ---- маркеры наших хуков в СЛИТОМ дереве
Write-Host ''
Write-Host '===== МАРКЕРЫ НАШИХ ПРАВОК (рабочее дерево после мержа) ====='
$markers = @(
    'ggml_cuda_upload_stream_enabled',
    'GGML_CUDA_GRAPH_NODES',
    'upload_stream',
    'H2D',
    'n_copies'
)
foreach ($m in $markers) {
    $rows = @(G @('grep', '-c', $m, '--', 'ggml', 'common', 'src', 'tools'))
    $files = 0; $hits = 0
    foreach ($r in $rows) {
        if ($r -match ':(\d+)$') { $files++; $hits += [int]$Matches[1] }
    }
    Write-Host ("  {0,-34} файлов={1} вхождений={2}" -f $m, $files, $hits)
    if ($hits -eq 0) { Write-Host "  [FAIL] маркер $m в слитом дереве пропал"; $bad = 1 }
}

# ---- реверс-контроль: наш патч обязан сниматься реверсом со слитого дерева
Write-Host ''
Write-Host '===== РЕВЕРС-КОНТРОЛЬ ====='
$null = Dump @('diff', $base, $ours, '--', 'ggml/src/ggml-cuda', 'common', 'src', 'tools', 'tests') $scratch
$patchBytes = (Get-Item -LiteralPath $scratch).Length
Write-Host ("патч наших правок: $patchBytes байт")
if ($patchBytes -lt 1000) {
    Write-Host '[NOT MEASURED] патч пуст - мерить реверс нечем'
    exit 2
}
$rcApply = Run-Apply $scratch -BeVerbose
Write-Host "git apply --reverse --check rc=$rcApply"
if ($rcApply -ne 0) { $bad = 1 }

# ---- саботаж: тот же патч с подменённым путью обязан покраснеть, иначе реверс ничего не проверяет
Write-Host ''
Write-Host '===== САБОТАЖ (патч с подменённым путём, ожидание: красный) ====='
$ok = [System.IO.File]::ReadAllText($scratch)
$sab = $ok -replace 'ggml/src/ggml-cuda/common\.cuh', 'ggml/src/ggml-cuda/NO_SUCH_FILE.cuh'
if ($sab -eq $ok) {
    Write-Host '[NOT MEASURED] подмена не сработала (эталонного пути нет в патче) - саботажа нет'
    exit 2
}
[System.IO.File]::WriteAllText($scratch, $sab)
$rcSab = Run-Apply $scratch
Write-Host "саботаж rc=$rcSab"
if ($rcSab -eq 0) {
    Write-Host 'КОНТРОЛЬ НЕ СОСТОЯЛСЯ: битый путь прошёл реверс - мерка мертва'
    $bad = 2
}

Remove-Item -LiteralPath $scratch -Force -ErrorAction SilentlyContinue
Write-Host ''
if ($bad -eq 2) { Write-Host 'ACCEPT FAILED: мерка слепа'; exit 1 }
if ($bad -eq 1) { Write-Host 'ACCEPT FAILED: наш патч не снимается реверсом со слитого дерева'; exit 1 }
Write-Host 'ACCEPT OK: мерж сохранил наши правки, реверс-контроль зелёный, саботаж красный'
exit 0
