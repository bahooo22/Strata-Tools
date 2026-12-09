# Пуш + сверка обновлений апстримов, БЕЗ компиляции и БЕЗ касания рабочих деревьев.
# Идут прогоны сетки: ничего не checkout-им, не merge-им, не собираем.
# Запуск: pwsh -NoProfile -File push_and_updates_2026-11-16_2319.ps1
# Коды: 0 = приёмка зелёная; 2 = пуш не прошёл побайтовую сверку; 3 = fetch не состоялся.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$Engine = 'C:\Projects\Strata-3060Ti\engine'

function GitIn([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function Say([string]$s) { Write-Host $s }

Say '=== 0. префлайт: чем занят стенд (только чтение) ==='
$procs = Get-CimInstance Win32_Process -Filter "Name='pwsh.exe' OR Name='python.exe' OR Name='strata-q36.exe' OR Name='llama-server.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine }
$sched = @($procs | Where-Object { $_.CommandLine -match 'queue' })
$eng = @($procs | Where-Object { $_.Name -in 'strata-q36.exe', 'llama-server.exe' })
Say ("  планировщиков очередей: {0}; движков: {1}" -f $sched.Count, $eng.Count)
foreach ($p in $sched) { Say ("    pid {0}: {1}" -f $p.ProcessId, ($p.CommandLine -replace '\s+', ' ')) }

Say ''
Say '=== 1. fetch: heads апстримов и форка (без тегов, без worktree) ==='
$fetchTargets = @(
    @{ Dir = $Llama;  Remote = 'fork';   Ref = 'master' },
    @{ Dir = $Llama;  Remote = 'origin'; Ref = 'master' },
    @{ Dir = $Engine; Remote = 'origin'; Ref = 'main' },
    @{ Dir = $Engine; Remote = 'upstream'; Ref = 'main' }
)
$fetchFail = 0
foreach ($t in $fetchTargets) {
    $r = GitIn $t.Dir @('fetch', '--no-tags', $t.Remote, "$($t.Ref):refs/remotes/$($t.Remote)/$($t.Ref)")
    if ($r.Rc -ne 0) { $fetchFail++; Say ("  ОТКАЗ fetch {0}/{1} rc={2}: {3}" -f $t.Dir, $t.Remote, $r.Rc, $r.Text) }
    else { Say ("  fetch {0}/{1}: ok" -f (Split-Path $t.Dir -Leaf), $t.Remote) }
}
if ($fetchFail -gt 0) { Say 'fetch не состоялся полностью — вывода про обновления не делаем'; exit 3 }

Say ''
Say '=== 2. что уехало вперёд в апстримах (новые коммиты) ==='
# llama: апстрим ggml-org
$ab = GitIn $Llama @('rev-list', '--left-right', '--count', 'refs/remotes/fork/master...refs/remotes/origin/master')
if ($ab.Text -match '^(\d+)\s+(\d+)$') {
    Say ("  llama: fork/master vs origin/master = {0} впереди / {1} позади" -f $Matches[1], $Matches[2])
}
$mast = GitIn $Llama @('rev-parse', '--short', 'refs/heads/master')
$forkRef = GitIn $Llama @('rev-parse', '--short', 'refs/remotes/fork/master')
$origRef = GitIn $Llama @('rev-parse', '--short', 'refs/remotes/origin/master')
Say ("  локальная master = {0}; fork/master = {1}; origin/master = {2}" -f $mast.Text, $forkRef.Text, $origRef.Text)
# engine
$eab = GitIn $Engine @('rev-list', '--left-right', '--count', 'refs/remotes/origin/main...refs/remotes/upstream/main')
if ($eab.Text -match '^(\d+)\s+(\d+)$') {
    Say ("  engine: origin/main (форк) vs upstream/main (Niko1221) = {0} впереди / {1} позади" -f $Matches[1], $Matches[2])
}
$eloc = GitIn $Engine @('rev-parse', '--short', 'refs/heads/main')
$eren = GitIn $Engine @('rev-parse', '--short', 'refs/remotes/origin/main')
Say ("  engine: локальная main = {0}; origin/main = {1}" -f $eloc.Text, $eren.Text)

Say ''
Say '=== 3. пуш того, чего нет на сервере (явный refspec, по одному) ==='
$pushed = @()
if ($mast.Text -ne $forkRef.Text) {
    Say '  llama master != fork/master -> пуш fork master:master'
    $p = GitIn $Llama @('push', 'fork', 'master:master')
    Say ("  rc={0}" -f $p.Rc); $pushed += 'llama fork master'
} else { Say '  llama: на форке уже локальная головка — пуш не нужен' }
if ($eloc.Text -ne $eren.Text) {
    Say '  engine main != origin/main -> пуш origin main:main'
    $p = GitIn $Engine @('push', 'origin', 'main:main')
    Say ("  rc={0}" -f $p.Rc); $pushed += 'engine origin main'
} else { Say '  engine: на форке уже локальная головка — пуш не нужен' }

Say ''
Say '=== 4. приёмка побайтовая: ls-remote после (сверка полного хеша) ==='
$fail = 0
$checks = @(
    @{ Dir = $Llama;  Remote = 'fork';   Ref = 'master'; Local = 'refs/heads/master' },
    @{ Dir = $Engine; Remote = 'origin'; Ref = 'main';   Local = 'refs/heads/main' }
)
foreach ($c in $checks) {
    $remoteLine = GitIn $c.Dir @('ls-remote', $c.Remote, $c.Ref)
    $srv = (($remoteLine.Text) -split "`t")[0]
    $loc = (GitIn $c.Dir @('rev-parse', $c.Local)).Text
    if ($srv -and ($srv -eq $loc)) { Say ("  {0}/{1}: сервер {2} == локальная {2} — OK" -f $c.Remote, $c.Ref, $loc.Substring(0, 9)) }
    else { $fail++; Say ("  {0}/{1}: РАСХОЖДЕНИЕ сервер={2} локальная={3}" -f $c.Remote, $c.Ref, $srv, $loc) }
    # предок ли прежняя апстримная головка (история не оборвана)
    $anc = GitIn $c.Dir @('merge-base', '--is-ancestor', "refs/remotes/origin/master", 'refs/heads/master')
    if ($c.Dir -eq $Llama) {
        if ($anc.Rc -eq 0) { Say '    история связная: origin/master является предком локальной master' }
        else { $fail++; Say '    РАСХОЖДЕНИЕ: origin/master не предок локальной master' }
    }
}
# страховки на сервере: backup-теги пушить нельзя
$tagsSrv = GitIn $Llama @('ls-remote', '--tags', 'fork')
$bk = @($tagsSrv.Lines | Where-Object { $_ -match 'refs/tags/backup/' })
Say ("  backup-тегов на форке llama: {0} (ждём 0)" -f $bk.Count)
if ($bk.Count -gt 0) { $fail++ }

Say ''
Say '=== 5. что ещё НЕ на сервере (только перечень, пуш не делаем) ==='
$localBranches = (GitIn $Llama @('for-each-ref', '--format=%(refname:short)', 'refs/heads')).Lines |
    Where-Object { $_ -and ($_ -notmatch 'backup/') }
$remoteBranches = (GitIn $Llama @('for-each-ref', '--format=%(refname:lstrip=3)', 'refs/remotes/fork')).Lines |
    Where-Object { $_ }
$onlyLocal = @($localBranches | Where-Object { $_ -notin $remoteBranches })
Say ("  llama: веток без upstream-копии на форке: {0}" -f $onlyLocal.Count)
foreach ($b in ($onlyLocal | Select-Object -First 25)) {
    $cnt = GitIn $Llama @('rev-list', '--count', "refs/remotes/fork/master..refs/heads/$b")
    Say ("    {0}: {1} комм. сверх fork/master" -f $b, $cnt.Text)
}
# harness / unlock: есть ли remote
foreach ($d in 'harness', 'unlock') {
    $rr = GitIn "C:\Projects\Strata-3060Ti\$d" @('remote')
    if (-not $rr.Text.Trim()) { Say ("  {0}: remote нет — пуш некуда" -f $d); continue }
    $st = GitIn "C:\Projects\Strata-3060Ti\$d" @('status', '-sb')
    Say ("  {0}: {1}" -f $d, ($st.Lines -join ' | '))
}

Say ''
if ($fail -gt 0) { Say ("ИТОГ: расхождений {0}" -f $fail); exit 2 }
Say 'ИТОГ: приёмка зелёная, расхождений нет'
exit 0
