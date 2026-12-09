# Что не запушено (честно) + пересечение свежих апстримных коммитов с НАШИМИ правками.
# Только чтение: fetch не делаем, деревья не трогаем, не собираем. Идут прогоны сетки.
# Запуск: pwsh -NoProfile -File unpushed_and_overlap_2026-11-16_2326.ps1

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

function RemoteUrls([string]$Dir) {
    $lines = @(& git -C $Dir remote -v 2>&1 | Where-Object { $_ -match '\(fetch\)$' })
    foreach ($l in $lines) {
        $n = ($l -split '\s+')[0]; $u = ($l -split '\s+')[1]
        if ($u -match 'ggml-org|Niko1221|Zagitta') { continue }
        [pscustomobject]@{ Name = $n; Url = $u }
    }
}
function ForkRemote([string]$Dir) {
    $lines = @(& git -C $Dir remote -v 2>&1 | Where-Object { $_ -match '\(fetch\)$' })
    foreach ($l in $lines) {
        $n = ($l -split '\s+')[0]; $u = ($l -split '\s+')[1]
        if ($u -match 'ggml-org|Niko1221|Zagitta') { continue }
        return [pscustomobject]@{ Name = $n; Url = $u }
    }
    return $null
}

$Dirs = [ordered]@{
    'llama.cpp' = 'C:\Projects\Strata-3060Ti\llama-master'
    'engine'    = 'C:\Projects\Strata-3060Ti\engine'
    'harness'   = 'C:\Projects\Strata-3060Ti\harness'
    'unlock'    = 'C:\Projects\Strata-3060Ti\unlock'
}

Write-Host '=== 1. состояние каждой рабочей ветки против форка (backup/* вне меры) ==='
foreach ($name in $Dirs.Keys) {
    $dir = $Dirs[$name]
    Write-Host "--- $name ---"
    $r = ForkRemote $dir
    if (-not $r) { Write-Host '  форка нет (remote отсутствует или только апстрим) — пуш некуда'; Write-Host ''; continue }
    $remoteHeads = @{}
    $rl = @(& git -C $dir ls-remote --heads $r.Name 2>&1 | Where-Object { $_ -match "`t" })
    foreach ($l in $rl) {
        $p = $l -split "`t"
        $remoteHeads[($p[1] -replace '^refs/heads/', '')] = $p[0]
    }
    Write-Host ("  форк: {0} ({1}); головных веток на сервере: {2}" -f $r.Name, $r.Url, $remoteHeads.Count)
    $branches = @(& git -C $dir for-each-ref --format='%(refname:short)' refs/heads 2>&1 |
        Where-Object { $_ -and ($_ -notmatch '^backup/') })
    foreach ($b in $branches) {
        $loc = (& git -C $dir rev-parse "refs/heads/$b" 2>&1) -join ''
        if ($loc -notmatch '^[0-9a-f]{40}$') { Write-Host ("  {0}: НЕ READ-REF — пропуск" -f $b); continue }
        if (-not $remoteHeads.ContainsKey($b)) {
            Write-Host ("  {0,-24} локальная {1}  форк —            НЕТ НА ФОРКЕ" -f $b, $loc.Substring(0, 9))
            continue
        }
        $srv = $remoteHeads[$b]
        if ($srv -eq $loc) {
            Write-Host ("  {0,-24} локальная {1}  форк {2}  совпадает" -f $b, $loc.Substring(0, 9), $srv.Substring(0, 9))
            continue
        }
        $fwd = ((& git -C $dir rev-list --count "$srv..refs/heads/$b" 2>&1) -join '')
        $back = ((& git -C $dir rev-list --count "refs/heads/$b..$srv" 2>&1) -join '')
        $kind = 'РАСХОЖДЕНИЕ в обе стороны'
        if ([int]$fwd -gt 0 -and [int]$back -eq 0) { $kind = 'ЛОКАЛЬНАЯ ВПЕРЁД (push = fast-forward)' }
        elseif ([int]$back -gt 0 -and [int]$fwd -eq 0) { $kind = 'форк впереди (локальная отстаёт)' }
        Write-Host ("  {0,-24} локальная {1}  форк {2}  {3} +{4}/-{5}" -f $b, $loc.Substring(0, 9), $srv.Substring(0, 9), $kind, $fwd, $back)
    }
    Write-Host ''
}


Write-Host '=== 2. пересечение свежих апстримных коммитов с НАШИМИ правками (база 4303cd94a) ==='
$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$base = '4303cd94a'
$fresh = @(& git -C $Llama diff --name-only "$base..refs/remotes/origin/master" 2>&1 | Where-Object { $_ })
$mine = @(& git -C $Llama diff --name-only "$base..refs/heads/master" 2>&1 | Where-Object { $_ })
$both = @($fresh | Where-Object { $_ -in $mine })
Write-Host ("  файлов в дельте апстрима ({0} -> {1}): {2}" -f $base, 'd998c676f', $fresh.Count)
Write-Host ("  файлов в наших 53 коммитах относительно этой же базы: {0}" -f $mine.Count)
Write-Host ("  пересечение: {0}" -f $both.Count)
foreach ($f in $both) { Write-Host "    $f" }
Write-Host '  --- что говорят наши правки в пересекающихся файлах ---'
foreach ($f in $both) {
    $n = @(& git -C $Llama diff --numstat "$base..refs/heads/master" -- $f 2>&1 | Where-Object { $_ })
    $m = @(& git -C $Llama diff --numstat "$base..refs/remotes/origin/master" -- $f 2>&1 | Where-Object { $_ })
    Write-Host ("    {0}: наши {1} | апстрим {2}" -f $f, ($n -join ''), ($m -join ''))
}
Write-Host ''
Write-Host '=== 3. merge-tree следующего синка (без записи в дерево) ==='
$mt = @(& git -C $Llama merge-tree --write-tree --name-only refs/heads/master refs/remotes/origin/master 2>&1)
$rcMt = $LASTEXITCODE
Write-Host ("  rc={0} (0 = чисто, 1 = есть конфликты); первая строка =-tree: {1}" -f $rcMt, $mt[0])
$conf = @()
if ($mt.Count -gt 1) { $conf = @($mt[1..($mt.Count - 1)] | Where-Object { $_ }) }
Write-Host ("  конфликтных путей: {0}" -f $conf.Count)
foreach ($c in $conf) { Write-Host "    $c" }
