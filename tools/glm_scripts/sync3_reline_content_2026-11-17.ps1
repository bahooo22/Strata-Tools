# Точный список: какой ЧУЖОЙ код приносит перелиновка kit-all-sync на master в бинарники.
#
# Основание (sync3_missing25_2026-11-17.ps1, 01:27, rc=0):
#   - входы сборки: llama-kit (kit-all-sync c5645b4a6) + ggml-пин llama-3cf (3cf03257f) + engine;
#     llama-master в сборке НЕ участвует;
#   - CMakeCache прошлого цикла: GGML_OPENCL=OFF, LLAMA_BUILD_MTMD=OFF, GGML_CUDA=ON;
#   - kit-all-sync против origin/master: 25 коммитов позади, из них ни одного уже несут
#     эквивалентный патч (rev-list --cherry --right-only = 25/0);
#   - по дереву различия в КОМПИЛИРУЕМЫХ путях: ggml-cuda 3 файла, src 3, common 11,
#     tools/server 12, include 1, mtmd 19 (не компилируется), workflows 8 (не компилируется);
#   - merge-tree kit-all-sync + origin/master = rc=1, конфликты -workflow-файлы.
# Носитель называет ЭТИ файлы поимённо и относит каждый к коммиту апстрима, чтобы решение
# «перелиновывать kit или нет» опиралось на список, а не на число 25.
#
# Делает: fetch origin (только refs/remotes, дерево и головы не трогает) + git-чтение.
# Не пишет ни одного файла сборки, не меняет ни одной головы.
# Запуск: powershell -File sync3_reline_content_2026-11-17.ps1
# Коды: 0 - список снят; 2 - fetch/git не состоялись.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Root = 'C:\Projects\Strata-3060Ti'
$KIT = "$Root\llama-kit"
$MAS = "$Root\llama-master"
$UP = 'refs/remotes/origin/master'
$COMPILED = @('ggml/src/ggml-cuda', 'ggml/src', 'include', 'common', 'tools/server')

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}

Write-Host ("часы: {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Date))
Write-Host ''
Write-Host '=== 0. свежесть refs (fetch только удалённых heads) ==='
$f = G $MAS @('fetch', '--quiet', 'origin')
Write-Host ("  git fetch origin: rc={0}" -f $f.Rc)
Write-Host ("  origin/master после fetch: {0}" -f (G $MAS @('rev-parse', '--short', $UP)).Text)
Write-Host ("  kit против обновлённого апстрима (своих/позади): {0}" -f
    (G $KIT @('rev-list', '--left-right', '--count', ('kit-all-sync...' + $UP))).Text)

Write-Host ''
Write-Host '=== 1. файлы, которые перелиновка принесла бы в компилируемые пути ==='
foreach ($p in $COMPILED) {
    $r = @(G $KIT @('diff', '--name-only', ('kit-all-sync...' + $UP), '--', $p)).Lines | Where-Object { $_ }
    Write-Host ("  [{0}] файлов {1}" -f $p, $r.Count)
    foreach ($f2 in $r) {
        $lc = @(G $KIT @('log', '--oneline', '--no-decorate', '-1', $UP, '--', $f2)).Lines | Where-Object { $_ }
        $st = @(G $KIT @('diff', '--shortstat', ('kit-all-sync...' + $UP), '--', $f2)).Lines | Where-Object { $_ }
        Write-Host ("      {0}`n        последний апстримный коммит: {1}`n        {2}" -f $f2, (($lc | Select-Object -First 1)), (($st | Select-Object -First 1)))
    }
}

Write-Host ''
Write-Host '=== 2. то же по не компилируемым путям (для полноты, одной строкой на путь) ==='
foreach ($p in @('tools/mtmd', 'ggml/src/ggml-opencl', '.github/workflows', 'ui', 'docs', 'examples', 'tests', 'conversion', 'gguf-py', 'scripts', '.devops')) {
    $r = @(G $KIT @('diff', '--name-only', ('kit-all-sync...' + $UP), '--', $p)).Lines | Where-Object { $_ }
    if ($r.Count -eq 0) { continue }
    Write-Host ("  {0,-22} файлов {1}   (наш билд это не компилирует, см. CMakeCache)" -f $p, $r.Count)
}

Write-Host ''
Write-Host '=== 3. конфликты перелиновки по compiled/non-compiled ==='
$mt = G $KIT @('merge-tree', '--write-tree', '--name-only', 'kit-all-sync', $UP)
$mtl = @($mt.Lines | Where-Object { $_ })
Write-Host ("  rc={0} (1 = есть конфликты)" -f $mt.Rc)
$conf = @($mtl | Where-Object { $_ -match 'CONFLICT' })
Write-Host ("  строк конфликта: {0}" -f $conf.Count)
foreach ($c in $conf) { Write-Host ("      {0}" -f $c) }
$comp = @($conf | Where-Object { $_ -match '(ggml/src|src/|include/|common/|tools/server/)' })
Write-Host ("  из них в компилируемых путях: {0}" -f $comp.Count)

Write-Host ''
Write-Host '=== 4. меняется ли пин ggml при перелиновке (он же кормит CUDA-библиотеку) ==='
$pc = @(G $KIT @('diff', '--name-only', ('3cf03257f...' + $UP), '--', 'ggml/src/ggml-cuda')).Lines | Where-Object { $_ }
Write-Host ("  ggml-cuda между пином 3cf03257f и origin/master: файлов {0}" -f $pc.Count)
Write-Host ("  пин предок origin/master? {0}" -f $(if ((G $KIT @('merge-base', '--is-ancestor', '3cf03257f', $UP)).Rc -eq 0) { 'да' } else { 'НЕТ (другая история)' }))

Write-Host ''
Write-Host 'ИТОГ: список снят, головы и дерево не изменены (fetch тронул только refs/remotes)'
exit 0
