# Разбор противоречия в мере prs_issues_state: llama #29941 и #30449 помечены MERGED,
# но строка «мерж-коммит dd266785c/b6334e37e НЕТ в refs/remotes/origin/master».
# Только чтение: cat-file, merge-base, for-each-ref, время last-fetch. Никаких fetch/pull.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File sync6_merged_ancestry_probe_2026-11-17.ps1

$ErrorActionPreference = 'Stop'
$Repo = 'C:\Projects\Strata-3060Ti\llama.cpp'

function G([string[]]$a) {
    $out = & git -C $Repo @a 2>&1
    $rc = $LASTEXITCODE
    return , @($rc, ($out -join ' / '))
}

Write-Output "дерево: $Repo"
$r = G @('remote', '-v')
Write-Output ("remote -v: " + $r[1])

foreach ($ref in @('refs/remotes/origin/master', 'refs/remotes/upstream/master', 'master', 'HEAD')) {
    $r = G @('rev-parse', '--verify', '-q', $ref)
    $tip = G @('log', '-1', '--format=%h %cd %s', '--date=iso-local', $ref)
    Write-Output ("{0,-32} rev-parse rc={1} :: {2}" -f $ref, $r[0], $r[1])
    Write-Output ("{0,-32} tip :: {1}" -f '', $tip[1])
}

Write-Output ''
Write-Output '=== все refs со словом master (кто на что реально указывает) ==='
$r = G @('for-each-ref', '--format=%(refname) -> %(objectname:short) %(committerdate:iso-local)', 'refs')
($r[1] -split ' / ') | Where-Object { $_ -match 'master|HEAD' } | ForEach-Object { Write-Output "  | $_" }

Write-Output ''
Write-Output '=== каждый мерж-коммит: есть ли объект и чьим предком проходит ==='
foreach ($sha in @('dd266785c', 'b6334e37e')) {
    Write-Output "--- $sha"
    $r = G @('cat-file', '-e', "$sha^{commit}")
    Write-Output ("  cat-file rc=$($r[0]) (0 = объект ЕСТЬ в локальном дереве)")
    $r = G @('log', '-1', '--format=%h %cd %s', '--date=iso-local', $sha)
    Write-Output ("  коммит: " + $r[1])
    foreach ($ref in @('refs/remotes/origin/master', 'refs/remotes/upstream/master', 'master')) {
        $r = G @('merge-base', '--is-ancestor', $sha, $ref)
        Write-Output ("  is-ancestor vs {0,-32} rc={1} (0 = ЕСТЬ)" -f $ref, $r[0])
    }
}

Write-Output ''
Write-Output '=== есть ли в origin/master коммит с тем же номером/subject (поиск по log, не по sha) ==='
foreach ($n in @('29941', '30449')) {
    $r = G @('log', '--format=%h %cd %s', '--date=iso-local', '--grep', "#$n", 'refs/remotes/origin/master')
    Write-Output ("  --grep=#$n rc=$($r[0]) :: " + $r[1])
}
$r = G @('log', '--format=%h %cd %s', '--date=iso-local', '--grep', 'MMQ memory fault', 'refs/remotes/origin/master')
Write-Output ("  --grep=MMQ memory fault rc=$($r[0]) :: " + $r[1])
$r = G @('log', '--format=%h %cd %s', '--date=iso-local', '--grep', 'pinned host buffer', 'refs/remotes/origin/master')
Write-Output ("  --grep=pinned host buffer rc=$($r[0]) :: " + $r[1])
Write-Output ''
Write-Output '=== кто вообще содержит эти объекты (for-each-ref --contains) ==='
foreach ($sha in @('dd266785c', 'b6334e37e')) {
    $r = G @('for-each-ref', '--format=%(refname)', "--contains", $sha, 'refs')
    $refs = (($r[1] -split ' / ') | Where-Object { $_ -match 'refs/' })
    Write-Output ("  $sha :: refs {0}, первые: {1}" -f @($refs).Count, ((@($refs) | Select-Object -First 6) -join ', '))
    $r = G @('log', '-1', '--format=%h parents=[%p] committer=%cd', '--date=iso-local', $sha)
    Write-Output ('  ' + $r[1])
}

Write-Output ''
Write-Output '=== глубина истории: shallow/grafts и сколько коммитов видно у origin/master ==='
$r = G @('rev-parse', '--is-shallow-repository')
Write-Output ("  --is-shallow-repository: " + $r[1])
$r = G @('log', '--oneline', 'refs/remotes/origin/master')
Write-Output ("  коммитов видно у origin/master: " + @($r[1] -split ' / ' | Where-Object { $_ }).Count)
$r = G @('log', '--oneline', 'refs/remotes/fork/master')
Write-Output ("  коммитов видно у fork/master: " + @($r[1] -split ' / ' | Where-Object { $_ }).Count)
$r = G @('merge-base', 'refs/remotes/origin/master', 'dd266785c')
Write-Output ("  merge-base(origin/master, dd266785c) rc=$($r[0]) :: " + $r[1])
$r = G @('log', '-1', '--format=%h %cd %s', '--date=iso-local', 'refs/remotes/fork/master')
Write-Output ("  fork/master tip: " + $r[1])
$r = G @('cat-file', '-p', 'refs/remotes/origin/master')
Write-Output ("  origin/master тип объекта (grafted? ): " + (($r[1] -split ' / ')[0..2] -join ' | '))

Write-Output ''
Write-Output '=== то же для ноги Strata: глубина истории и мерж-коммит #5044 ==='
$Repo2 = 'C:\Projects\Strata-3060Ti\engine'
function G2([string[]]$a) {
    $out = & git -C $Repo2 @a 2>&1
    $rc = $LASTEXITCODE
    return , @($rc, ($out -join ' / '))
}
Write-Output "дерево: $Repo2"
$r = G2 @('remote', '-v')
Write-Output ("remote -v: " + $r[1])
$r = G2 @('rev-parse', '--is-shallow-repository')
Write-Output ("  --is-shallow-repository: " + $r[1])
foreach ($ref in @('refs/remotes/upstream/main', 'refs/remotes/origin/main', 'main')) {
    $r = G2 @('rev-parse', '--verify', '-q', $ref)
    $t = G2 @('log', '-1', '--format=%h %cd %s', '--date=iso-local', $ref)
    Write-Output ("  {0,-30} rc={1} tip :: {2}" -f $ref, $r[0], $t[1])
    $c = G2 @('log', '--oneline', $ref)
    Write-Output ("  {0,-30} коммитов видно: {1}" -f '', @($c[1] -split ' / ' | Where-Object { $_ }).Count)
}
$r = G2 @('cat-file', '-e', 'b3c633868^{commit}')
Write-Output ("  cat-file b3c633868 rc=$($r[0])")
$r = G2 @('merge-base', '--is-ancestor', 'b3c633868', 'refs/remotes/upstream/main')
Write-Output ("  is-ancestor b3c633868 vs refs/remotes/upstream/main rc=$($r[0])")
$r = G2 @('log', '--format=%h %cd %s', '--date=iso-local', '--grep', '#5044', 'refs/remotes/upstream/main')
Write-Output ("  --grep=#5044 в upstream/main rc=$($r[0]) :: " + $r[1])

Write-Output ''
Write-Output '=== время последней загрузки апстрима (только время, без fetch) ==='


foreach ($p in @('.git/FETCH_HEAD', '.git/ORIG_HEAD')) {
    $f = Join-Path $Repo $p
    if (Test-Path $f) {
        Write-Output ("  {0} правка {1}" -f $p, (Get-Item $f).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss'))
    } else { Write-Output "  $p - нет файла" }
}
$r = G @('log', '-1', '--format=%h %cd %s', '--date=iso-local', 'refs/remotes/origin/master')
Write-Output ("  origin/master tip: " + $r[1])
