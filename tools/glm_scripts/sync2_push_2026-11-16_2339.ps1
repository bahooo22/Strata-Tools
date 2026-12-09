# НЕ ЗАПУСКАН. Приготовлен на окно после прогонов: мерж + пуш без сборки оставляют форк вперёд
# несобранного дерева, а приёмка синков всегда строилась на сборке rc=0 и маркерах.
#
# Синк номер два + пуш, БЕЗ компиляции. Идут прогоны сетки — ничего не собирается и не запускается.
#
# Хронология: после влития 4303cd94a апстрим ggml-org ушёл на d998c676f (5 коммитов).
# merge-tree по ним дал rc=0 (чисто) и дерево f4ceb0dc42, поэтому мержим и пушим, а сборку
# переносим на окно после прогонов (указание пользователя: не компилировать).
#
# Пуш только refs/heads/master -> fork master:master. sync1617-replay не пушим: её 22 коммита
# написаны апстримными авторами, это носитель перезапуска замера, а не наша голова.
#
# Запуск: pwsh -NoProfile -File sync2_push_2026-11-16_2339.ps1
# Коды: 0 = мерж+пуш приняты побайтово; 1 = приёмка не сошлась; 2 = мерж дал конфликты
#        (мерж откачен, ничего не запушено); 3 = не состоялся fetch/ls-remote/commit/push.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$GitDir = 'C:/Projects/Strata-3060Ti/llama.cpp/.git/worktrees/llama-master'
$MsgFile = "$GitDir/MSG_master_sync2_5commits_2026-11-16"
$Numstat = 'E:/tmp/sync2_numstat.txt'
$Store = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm'
$Leak = 'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
$Py = 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe'

function G([string[]]$A) {
    $out = & git -C $Llama @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function Say([string]$s) { Write-Host $s }

Say '=== 0. префлайт: стенд занят, сборки не планируется ==='
$pat = 'grid16_run|grid16_tune|live_strata|live_llama|serve\.server|kit502|build_kit'
$busy = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -match $pat) })
$eng = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue)
Say ("  прогонов/сборок по сигнатуре: {0}; живых движков: {1}" -f $busy.Count, $eng.Count)
foreach ($p in ($busy | Select-Object -First 8)) {
    $cl = ($p.CommandLine -replace '\s+', ' ')
    if ($cl.Length -gt 150) { $cl = $cl.Substring(0, 150) + '…' }
    Say ("    pid {0}: {1}" -f $p.ProcessId, $cl)
}
$head0 = (G @('rev-parse', '--short', 'HEAD')).Text
$dirty = @(G @('status', '--porcelain')).Lines | Where-Object { $_ }
Say ("  HEAD = $head0; грязных записей = {0} (ждём 0)" -f $dirty.Count)
foreach ($d in ($dirty | Select-Object -First 10)) { Say "    $d" }
if ($dirty.Count -gt 0) { Say '  дерево занято чужой правкой — мерж не начинается'; exit 3 }

Say ''
Say '=== 1. fetch + подтверждение, что мерж чистый ==='
foreach ($r in 'fork', 'origin') {
    $f = G @('fetch', '--no-tags', $r, 'master:refs/remotes/' + $r + '/master')
    Say ("  fetch $r/master rc={0}" -f $f.Rc)
    if ($f.Rc -ne 0) { Say '  fetch не состоялся'; exit 3 }
}
$upTip = (G @('rev-parse', '--short', 'refs/remotes/origin/master')).Text
$forkTip = (G @('rev-parse', '--short', 'refs/remotes/fork/master')).Text
Say ("  верхушка апстрима: $upTip; верхушка форка: $forkTip (локальная $head0)")
$mt = G @('merge-tree', '--write-tree', '--name-only', 'refs/heads/master', 'refs/remotes/origin/master')
$mtConf = @($mt.Lines | Select-Object -Skip 1 | Where-Object { $_ })
Say ("  merge-tree: rc={0} (0 = чисто), дерево {1}, конфликтных путей {2}" -f $mt.Rc, $(if ($mt.Lines.Count) { $mt.Lines[0].Substring(0, 9) } else { '—' }), @($mtConf).Count)
foreach ($c in $mtConf) { Say "    $c" }
if ($mt.Rc -ne 0) { Say '  мерж не чистый — останавливаюсь, ничего не трогаю'; exit 2 }

Say ''
Say '=== 2. страховка и сам мерж (в индекс, без коммита) ==='
$bk = G @('update-ref', 'refs/tags/backup/llama-master-pre-sync2-2026-11-16', 'refs/heads/master')
Say ("  backup/llama-master-pre-sync2-2026-11-16 = $head0, rc={0} (локально, не пушится)" -f $bk.Rc)
$mg = G @('merge', '--no-commit', '--no-ff', 'refs/remotes/origin/master')
Say ("  git merge --no-commit rc={0}" -f $mg.Rc)
foreach ($l in $mg.Lines) { if ($l) { Say "    $l" } }
$unres = @(G @('diff', '--name-only', '--diff-filter=U')).Lines | Where-Object { $_ }
Say ("  неразрешённых файлов: {0} (ждём 0)" -f $unres.Count)
if ($unres.Count -gt 0) {
    foreach ($u in $unres) { Say "    $u" }
    $ab = G @('merge', '--abort')
    Say ("  конфликт — мерж откачен, rc_abort={0}" -f $ab.Rc)
    exit 2
}

Say ''
Say '=== 3. numstat того, что лёг в индекс (цифры для тела) ==='
$ns = G @('diff', '--cached', '--numstat')
Set-Content -LiteralPath $Numstat -Value ($ns.Lines -join "`n") -Encoding UTF8
$a = 0; $d = 0; $bin = 0; $rows = 0
foreach ($l in $ns.Lines) {
    if (-not $l) { continue }
    $p = $l -split "`t"
    $rows++
    if ($p[0] -eq '-' -or $p[1] -eq '-') { $bin++; continue }
    $a += [int]$p[0]; $d += [int]$p[1]
}
Say ("  записей: {0}; суммарно +{1}/-{2}; бинарных: {3}" -f $rows, $a, $d, $bin)
Say '  --- файлы ---'
foreach ($l in ($ns.Lines | Where-Object { $_ } | Sort-Object)) { Say "    $l" }
Say '  --- что внутри дельты (5 коммитов) ---'
foreach ($l in (G @('log', '--oneline', '--no-decorate', 'HEAD..refs/remotes/origin/master')).Lines | Where-Object { $_ }) {
    Say "    $l"
}
Say '  --- пересечение с нашими правками: файлы, которые трогали МЫ (53 коммита) ---'
$oursFiles = @(G @('diff', '--name-only', '4303cd94a', '42d80425a')).Lines | Where-Object { $_ }
Say ("  наших файлов в наборе: {0}" -f @($oursFiles).Count)
$hit = @(($ns.Lines | Where-Object { $_ }) | ForEach-Object {
    $p = $_ -split "`t"; $p[$p.Count - 1]
} | Where-Object { $_ -in $oursFiles })
Say ("  из них попали в эту дельту: {0}" -f @($hit).Count)
foreach ($h in $hit) { Say "    $h" }

Say ''
Say '=== 4. тело коммита, скан, коммит (отдельный носитель: commit_from_body) ==='
if (-not (Test-Path -LiteralPath $MsgFile)) {
    Say "  файл тела не найден: $MsgFile — коммит не делается (мерж оставлен в индексе)"
    exit 3
}
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$scan = & $Py -X utf8 $Leak --prose $MsgFile 2>&1
$rcScan = $LASTEXITCODE
Say ("  leakcheck по телу: rc={0}; строк вывода: {1}" -f $rcScan, @($scan).Count)
foreach ($l in ($scan | Select-Object -First 8)) { Say "    $l" }
if ($rcScan -ne 0) { Say '  находки в теле — коммит не делается'; exit 1 }
$cm = G @('-c', 'user.name=BaHooo', '-c', 'user.email=160755864+bahooo22@users.noreply.github.com',
         'commit', '-F', $MsgFile)
Say ("  git commit -F: rc={0}" -f $cm.Rc)
foreach ($l in $cm.Lines) { if ($l) { Say "    $l" } }
if ($cm.Rc -ne 0) { Say '  коммит не состоялся'; exit 3 }
$newHead = (G @('rev-parse', '--short', 'HEAD')).Text
$parents = (G @('rev-parse', '--short', 'HEAD^1', 'HEAD^2')).Lines -join ' + '
$treeNew = (G @('rev-parse', 'HEAD^{tree}')).Text
Say ("  новый HEAD = $newHead; родители = $parents; дерево = $($treeNew.Substring(0,10))")
$mtTree = if ($mt.Lines.Count) { $mt.Lines[0] } else { '' }
$fail = 0
if ($treeNew -eq $mtTree) { Say '  дерево совпало с предсказанием merge-tree — побайтово то, что мерили' }
else { Say "  РАСХОЖДЕНИЕ: merge-tree сулил $mtTree, получили $treeNew"; $fail = 1 }
$body = @(G @('log', '-1', '--format=%B')).Lines
Say ("  тело коммита: {0} строк" -f @($body).Count)
$scan2 = & $Py -X utf8 $Leak --prose "$GitDir/MSG_master_sync2_5commits_2026-11-16" 2>&1
Say ("  повторный скан файла тела: rc={0}" -f $LASTEXITCODE)

Say ''
Say '=== 5. пуш fork master:master (явный refspec) и приёмка ==='
$ps = G @('push', 'fork', 'master:master')
Say ("  rc={0}" -f $ps.Rc)
foreach ($l in $ps.Lines) { if ($l) { Say "    $l" } }
if ($ps.Rc -ne 0) { Say '  пуш не состоялся'; exit 3 }
$full = (G @('rev-parse', 'HEAD')).Text
$remote = G @('ls-remote', 'fork', 'refs/heads/master')
if ($remote.Rc -ne 0) { Say '  ls-remote не состоялся'; exit 3 }
$srvFull = (($remote.Text) -split "`t")[0]
if ($srvFull -eq $full) { Say ("  форк/master == локальная master (полный хеш) — OK") }
else { Say "  РАСХОЖДЕНИЕ: форк $srvFull / локальная $full"; $fail = 1 }
foreach ($p in 'HEAD^1', 'HEAD^2') {
    $a = G @('merge-base', '--is-ancestor', $p, 'refs/remotes/fork/master')
    Say ("  предок $p на сервере: rc={0} (0 = да)" -f $a.Rc)
    if ($a.Rc -ne 0) { $fail = 1 }
}
$bkSrv = @(G @('ls-remote', '--tags', 'fork')).Lines | Where-Object {
    $_ -match 'refs/tags/backup/llama-master-pre-sync'
}
Say ("  наших страховок на форке: {0} (ждём 0)" -f $bkSrv.Count)
if ($bkSrv.Count -gt 0) { $fail = 1 }

Say ''
Say '=== 6. состояние после: сколько впереди/позади и чего ещё не хватает ==='
$ab = (G @('rev-list', '--left-right', '--count', 'refs/heads/master...refs/remotes/origin/master')).Text
Say ("  master vs origin/master (левое = мы впереди, правое = апстрим впереди): $ab")
$abf = (G @('rev-list', '--left-right', '--count', 'refs/heads/master...refs/remotes/fork/master')).Text
Say ("  master vs fork/master: $abf (ждём 0 0)")
Say '  ветки, которых нет на форке (перечисляю, не пушу):'
$fb = G @('ls-remote', '--heads', 'fork')
$forkNames = @($fb.Lines | Where-Object { $_ -match "`t" } | ForEach-Object { (($_ -split "`t")[1]) -replace '^refs/heads/', '' })
$lb = (G @('for-each-ref', '--format=%(refname:short)', 'refs/heads')).Lines | Where-Object { $_ -and ($_ -notmatch '^backup/') }
foreach ($b in $lb) {
    if ($b -in $forkNames) { continue }
    $n = (G @('rev-list', '--count', "refs/remotes/fork/master..refs/heads/$b")).Text
    $who = (G @('log', '--format=%an', "refs/remotes/fork/master..refs/heads/$b")).Lines |
        Group-Object | Sort-Object Count -Descending | Select-Object -First 3 |
        ForEach-Object { "$($_.Name)×$($_.Count)" }
    Say ("    {0}: {1} комм. сверх fork/master; авторы: {2}" -f $b, $n, ($who -join ', '))
}

Say ''
Say '=== 7. что теперь НЕ собрано (сборку переносим на окно после прогонов) ==='
Say '  tree sync1636 = pre-sync база; master теперь на d998c676f + наши 54. Следующая сборка'
Say '  (kit502) — когда прогоны сетки закончатся; до неё живые серверы остаются на sync1636.'

Say ''
if ($fail -ne 0) { Say 'ИТОГ: приёмка с расхождениями'; exit 1 }
Say 'ИТОГ: синк номер два закоммичен и запушен, дерево совпало с merge-tree, компиляции не было'
exit 0
