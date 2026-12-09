#requires -Version 7
# Инвентарь веток обоих серверов стенда перед сведением рабочих патчей в main/master.
#
#   pwsh -NoProfile -ExecutionPolicy Bypass -File sync7_branch_sweep_2026-11-17.ps1
#
# Только чтение: ни checkout, ни merge, ни fetch. Зачем: прежде чем сливать ветки, надо по
# первичнику знать (1) на каком кончике стоит каждое дерево и не занято ли оно чужой работой,
# (2) какие ветки реально несут дельту против основной (git cherry по patch-id, а не «на глаз»),
# (3) какие уже влиты и сливать нечего, (4) есть ли index.lock - в общем дереве работают
# параллельные диалоги и IDE.
# Вывод в cp866 при перенаправлении нечитаем, поэтому UTF-8 ставим до первой печати.

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Trees = [ordered]@{
    'Strata (engine)' = @{ dir = 'C:\Projects\Strata-3060Ti\engine';    main = 'main' }
    'llama (llama.cpp)' = @{ dir = 'C:\Projects\Strata-3060Ti\llama.cpp'; main = 'master' }
}

function G([string]$Repo, [string[]]$a) {
    $out = & git -C $Repo @a 2>&1
    $rc = $LASTEXITCODE
    return , @($rc, ($out -join "`n"))
}

function Sec([string]$s) { Write-Output ''; Write-Output "### $s" }

foreach ($label in $Trees.Keys) {
    $dir = $Trees[$label].dir
    $mainBranch = $Trees[$label].main
    Sec "$label : $dir"
    if (-not (Test-Path (Join-Path $dir '.git'))) {
        Write-Output "    !! это не git-дерево (нет .git) - нога пропущена"
        continue
    }

    # 0) замки и чужие процессы: merge при живом index.lock или чужом checkout ломает работу соседа
    $locks = @(Get-ChildItem (Join-Path $dir '.git') -Filter '*.lock' -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    Write-Output ("    замки в .git: " + $(if ($locks.Count) { $locks -join ', ' } else { 'нет' }))
    $r = G $dir @('rev-parse', '--abbrev-ref', 'HEAD')
    Write-Output ("    HEAD: " + $r[1] + " | кончик HEAD = " + ((G $dir @('rev-parse', '--short', 'HEAD'))[1]))
    $r = G $dir @('rev-parse', '--is-shallow-repository')
    Write-Output ("    история обрезана (shallow): " + $r[1])
    $r = G $dir @('status', '--porcelain')
    $dirty = @(($r[1] -split "`n" | Where-Object { $_.Trim() }))
    Write-Output ("    грязных записей в рабочем дереве: " + $dirty.Count)
    foreach ($d in ($dirty | Select-Object -First 12)) { Write-Output ("      " + $d) }
    if ($dirty.Count -gt 12) { Write-Output ("      ... ещё " + ($dirty.Count - 12)) }
    $r = G $dir @('worktree', 'list')
    Write-Output '    worktree (кто удерживает какую ветку):'
    foreach ($ln in (($r[1] -split "`n") | Where-Object { $_.Trim() })) { Write-Output ("      " + $ln) }

    # 1) основная ветка: существует ли локально и где её кончик
    $r = G $dir @('rev-parse', '--verify', '-q', "refs/heads/$mainBranch")
    if ($r[0] -ne 0) { Write-Output "    !! локальной ветки refs/heads/$mainBranch НЕТ"; continue }
    $mainTip = (G $dir @('rev-parse', '--short', "refs/heads/$mainBranch"))[1]
    $r = G $dir @('log', '-1', '--format=%h %ci %s', "refs/heads/$mainBranch")
    Write-Output "    $mainBranch = $($r[1])"

    # 2) все ветки: локальные и удалённые, с датой, треком и субъектом
    $r = G $dir @('for-each-ref',
        '--format=%(refname)|%(objectname:short)|%(committerdate:iso8601-local)|%(upstream:short)|%(upstream:track)|%(subject)',
        'refs/heads', 'refs/remotes')
    $refs = @(($r[1] -split "`n") | Where-Object { $_.Trim() -and $_ -notmatch 'HEAD$' })
    Write-Output ("    ссылок (локальные + удалённые, без HEAD): " + $refs.Count)

    # 3) по каждой ЛОКАЛЬНОЙ ветке кроме основной - реальная дельта patch-id против основной
    Sec "$label : дельта локальных веток против $mainBranch (git cherry по patch-id)"
    $locals = @($refs | Where-Object { ($_ -split '\|')[0] -like 'refs/heads/*' })
    foreach ($line in $locals) {
        $f = $line -split '\|'
        $refName = $f[0]
        if ($refName -eq "refs/heads/$mainBranch") { continue }
        $r = G $dir @('rev-list', '--count', "$mainBranch..$refName")
        $nCommits = $r[1]
        $r = G $dir @('cherry', '-v', $mainBranch, $refName)
        $plus = @(($r[1] -split "`n") | Where-Object { $_ -match '^\+ ' })
        $r = G $dir @('diff', '--numstat', "$mainBranch...$refName")
        $add = 0; $del = 0; $files = @()
        foreach ($ln in ($r[1] -split "`n")) {
            if ($ln -notmatch "`t") { continue }
            $c = $ln -split "`t"
            if ($c[0] -match '^\d+$') { $add += [int]$c[0] }
            if ($c[1] -match '^\d+$') { $del += [int]$c[1] }
            $files += $c[2]
        }
        $r = G $dir @('log', '-1', '--format=%h %ci %s', $refName)
        Write-Output ''
        Write-Output ("    ветка " + $refName + " | " + $r[1])
        Write-Output ("      коммитов после ${mainBranch}: $nCommits | не влитых по patch-id: " + $plus.Count +
                      " | дельта дерева: +" + $add + "/-" + $del + ' в ' + $files.Count + ' файлах')
        foreach ($p in ($plus | Select-Object -First 8)) { Write-Output ('      + ' + $p.Substring(2)) }
        if ($plus.Count -gt 8) { Write-Output ('      ... ещё ' + ($plus.Count - 8)) }
        foreach ($fn in ($files | Select-Object -First 25)) { Write-Output ('        файл: ' + $fn) }
        if ($files.Count -gt 25) { Write-Output ('        ... ещё файлов: ' + ($files.Count - 25)) }
    }

    # 4) удалённые ветки форка: наши патчи, живущие только на форке (например fix-moe-cache-tune-room)
    Sec "$label : удалённые ветки форка/апстрима с дельтой против $mainBranch"
    $remotes = @($refs | Where-Object { ($_ -split '\|')[0] -like 'refs/remotes/*' })
    foreach ($line in $remotes) {
        $f = $line -split '\|'
        $refName = $f[0]
        $r = G $dir @('cherry', '-v', $mainBranch, $refName)
        $plus = @(($r[1] -split "`n") | Where-Object { $_ -match '^\+ ' })
        if (-not $plus.Count) { continue }
        $r = G $dir @('log', '-1', '--format=%h %ci %s', $refName)
        $own = if ($refName -match 'fork/') { 'НАШ форк' } else { 'чужой remote' }
        Write-Output ('    ' + $refName + ' | ' + $own + ' | не влито по patch-id: ' + $plus.Count + ' | ' + $r[1])
    }

    # 5) что вообще не запушено ни на один remote (потеря при удалении ветки)
    Sec "$label : коммиты, не видимые ни на одном remote"
    $r = G $dir @('log', '--branches', '--format=%h %ci %s')
    $mine = @(($r[1] -split "`n") | Where-Object { $_.Trim() })
    $r = G $dir @('log', '--branches', '--not', '--remotes', '--format=%h %ci %d %s')
    $un = @(($r[1] -split "`n") | Where-Object { $_.Trim() })
    Write-Output ("    записей по --branches: " + $mine.Count + " | из них ни на одном remote: " + $un.Count)
    foreach ($ln in ($un | Select-Object -First 40)) { Write-Output ('      ' + $ln) }
    if ($un.Count -gt 40) { Write-Output ('      ... ещё ' + ($un.Count - 40)) }
}

Sec 'Процессы стенда (merge не должен переехать через живую сборку/съёмку)'
$pat = 'strata|q36|llama|ggml|server\.exe|cmake|MSBuild|nvcc|cicc|link'
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $pat })
if (-not $procs.Count) { Write-Output '    ни одного процесса движка/сборки - дерево свободно' }
foreach ($p in $procs) {
    Write-Output ("    pid " + $p.Id + " | " + $p.ProcessName + " | старт " +
                  ('{0:yyyy-MM-dd HH:mm:ss}' -f $p.StartTime) + " | " + $p.Path)
}

Sec 'Журналы сетки: идёт ли сейчас съёмка'
foreach ($j in @('C:\Projects\Strata-3060Ti\docs\measure\grid16-2026-11-16.jsonl',
                 'C:\Projects\Strata-3060Ti\docs\measure\grid16-2026-11-17.jsonl')) {
    if (-not (Test-Path $j)) { Write-Output "    нет файла: $j"; continue }
    $it = Get-Item $j
    $lines = @(Get-Content $j -Encoding UTF8 -ErrorAction SilentlyContinue | Where-Object { $_.Trim() })
    Write-Output ("    " + $it.Name + " | записей " + $lines.Count + " | изменён " +
                  ('{0:yyyy-MM-dd HH:mm:ss}' -f $it.LastWriteTime) + " | размер " + $it.Length + " Б")
    if ($lines.Count) { Write-Output ('      последняя: ' + $lines[-1].Substring(0, [Math]::Min(220, $lines[-1].Length))) }
}

Write-Output ''
Write-Output '=== КОНЕЦ ИНВЕНТАРЯ (изменений не производилось) ==='
