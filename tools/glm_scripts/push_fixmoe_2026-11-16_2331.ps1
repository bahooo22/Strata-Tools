# Пуш единственной незакрытой по содержанию своей работы + приёмка побайтовая.
# Идут прогоны сетки: ни сборки, ни компиляции, рабочих деревьев не касаемся.
# Кандидат определён меркой unpushed_and_overlap: ветка fix-moe-cache-tune-room — наш коммит
# 3429a4569 (BaHooo, 11.11, moe-cache-tune: stop double-counting already excluded buffers)
# отсутствует на форке и не содержится ни в одной серверной ветке.
# Не пушим: sync1617-replay (её 22 коммита написаны апстримными авторами — это носитель замера),
# backup/* (страховки остаются локальными), h2d-hooks-head (там впереди форк, пуш был бы ff в обратную сторону).
# Запуск: pwsh -NoProfile -File push_fixmoe_2026-11-16_2331.ps1
# Коды: 0 = принят побайтово; 1 = приёмка не сошлась; 2 = чужие головы сдвинуты; 3 = пуш не состоялся;
#        4 = пуш тронул ветку-голову открытого PR.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$Branch = 'fix-moe-cache-tune-room'
$Commit = '3429a4569'

function G([string[]]$A) {
    $out = & git -C $Llama @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function Say([string]$s) { Write-Host $s }
# ls-remote --heads -> хеш-таблица имя=полный хеш
function Heads([string]$Remote) {
    $h = @{}
    foreach ($l in (G @('ls-remote', '--heads', $Remote)).Lines) {
        if ($l -notmatch "`t") { continue }
        $p = $l -split "`t"
        $h[($p[1] -replace '^refs/heads/', '')] = $p[0]
    }
    return $h
}

Say '=== 0. префлайт: правда ли идут прогоны (только чтение процессов) ==='
$eng = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue)
$sched = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -match 'grid16_run|live_strata|live_llama|serve\.server|grid16_tune') })
Say ("  движков: {0}; прогонов/серверов: {1}" -f $eng.Count, $sched.Count)
foreach ($p in ($sched | Select-Object -First 10)) {
    $cl = ($p.CommandLine -replace '\s+', ' ')
    if ($cl.Length -gt 150) { $cl = $cl.Substring(0, 150) + '…' }
    Say ("    pid {0}: {1}" -f $p.ProcessId, $cl)
}

Say ''
Say '=== 1. кандидат: только что пушим ==='
$chk = G @('cat-file', '-e', $Commit)
if ($chk.Rc -ne 0) { Say '  коммит-кандидат не найден — пуш отменяется'; exit 3 }
$loc = (G @('rev-parse', "refs/heads/$Branch")).Text
$anc = G @('merge-base', '--is-ancestor', $Commit, "refs/heads/$Branch")
Say ("  {0}: локальная головка {1}, кандидат в ней: rc={2} (0 = да)" -f $Branch, (G @('rev-parse', '--short', "refs/heads/$Branch")).Text, $anc.Rc)
if ($anc.Rc -ne 0) { Say '  кандидат не в этой ветке — пуш отменяется'; exit 3 }
$log = (G @('log', '--format=%h %an %ad %s', '--date=format:%d.%m %H:%M', "refs/remotes/fork/master..refs/heads/$Branch")).Lines |
    Where-Object { $_ }
foreach ($l in $log) { Say "    $l" }

$headsBefore = Heads 'fork'
Say ("  голов на форке до пуша: {0}" -f $headsBefore.Count)
if ($headsBefore.ContainsKey($Branch) -and ($headsBefore[$Branch] -eq $loc)) {
    Say '  на форке уже наша головка — пуш не нужен'
    exit 0
}

Say ''
Say '=== 2. пуш (явный refspec, одна команда) ==='
$p = G @('push', 'fork', "refs/heads/${Branch}:refs/heads/${Branch}")
Say ("  rc={0}" -f $p.Rc)
foreach ($l in $p.Lines) { if ($l) { Say "    $l" } }
if ($p.Rc -ne 0) { Say '  пуш не состоялся'; exit 3 }

Say ''
Say '=== 3. приёмка побайтовая: головка == локальная (полным значением) ==='
$fail = 0
$headsAfter = Heads 'fork'
$srv = $headsAfter[$Branch]
if ($srv -eq $loc) { Say ("  {0}: сервер == локальная ({1}) — OK" -f $Branch, $loc.Substring(0, 9)) }
else { $fail = 1; Say ("  {0}: РАСХОЖДЕНИЕ сервер={1} локальная={2}" -f $Branch, $srv, $loc) }
# предок ли влитая апстримная база (история не оборвана)
$ancBase = G @('merge-base', '--is-ancestor', '4303cd94a', "refs/remotes/fork/$Branch")
Say ("  влитая база 4303cd94a является предком серверной головки: rc={0} (0 = да)" -f $ancBase.Rc)
if ($ancBase.Rc -ne 0) { $fail = 1 }

Say ''
Say '=== 4. не сдвинулись ли чужие головы (сравнение снимков до и после) ==='
$shifted = [System.Collections.Generic.List[string]]::new()
foreach ($k in $headsAfter.Keys) {
    $a = $headsAfter[$k]
    if (-not $headsBefore.ContainsKey($k)) {
        $shifted.Add("новая: $k = " + $a.Substring(0, 9))
        continue
    }
    if ($headsBefore[$k] -ne $a) {
        $shifted.Add("$k = " + $headsBefore[$k].Substring(0, 9) + ' -> ' + $a.Substring(0, 9))
    }
}
foreach ($k in $headsBefore.Keys) {
    if (-not $headsAfter.ContainsKey($k)) { $shifted.Add('исчезла: ' + $k) }
}
if ($shifted.Count -eq 1) { Say ('  изменена ровно одна голова: ' + $shifted[0]) }
elseif ($shifted.Count -eq 0) { Say '  ни одна голова не изменена - пуш не виден, приёмка провалена'; $fail = 1 }
else {
    Say ("  СДВИНУТО {0} голов (список в логе):" -f $shifted.Count)
    foreach ($s in $shifted) { Say ('    ' + $s) }
    $fail = 2
}

Say ''
Say '=== 5. не зацеплен ли открытый PR (головка ветки == head PR) ==='
# PR-головы форка, перечисленные ранее в работе: h2d-hooks, pr-*, kit-all и master.
# Ветка, которую пушим, head открытого PR не является.
$prBranches = (G @('for-each-ref', '--format=%(refname:short)', 'refs/heads')).Lines | Where-Object {
    $_ -and ($_ -match '^(h2d-hooks|pr-|kit-all|master)')
}
$hit = @($shifted | Where-Object { $s = $_; ($prBranches | Where-Object { $s -match "^$_" }).Count -gt 0 })
if ($hit.Count -gt 0) { Say '  ЗАЦЕПЛЕНА PR-ГОЛОВА:'; $hit | ForEach-Object { Say "    $_" }; exit 4 }
Say ("  ни одна из {0} PR-голов не тронута — OK" -f @($prBranches).Count)

Say ''
Say '=== 6. обновления апстримов (read-only, без сборки) ==='
foreach ($r in 'fork', 'origin') {
    $f = G @('fetch', '--no-tags', $r, 'master:refs/remotes/' + $r + '/master')
    Say ("  fetch {0}/master rc={1}" -f $r, $f.Rc)
    if ($f.Rc -ne 0) { Say '  fetch не состоялся — вывод про обновления не делаем'; exit 3 }
}
$ab = (G @('rev-list', '--left-right', '--count', 'refs/remotes/fork/master...refs/remotes/origin/master')).Text
Say ("  llama: fork/master vs origin/master (левое = мы впереди, правое = апстрим впереди): {0}" -f $ab)
$fresh = (G @('log', '--oneline', '--no-decorate', 'refs/heads/master..refs/remotes/origin/master')).Lines |
    Where-Object { $_ }
Say ("  новых апстримных коммитов сверх нашей master: {0}" -f $fresh.Count)
foreach ($l in $fresh) { Say "    $l" }
$mt = G @('merge-tree', '--write-tree', '--name-only', 'refs/heads/master', 'refs/remotes/origin/master')
$conf = @($mt.Lines | Select-Object -Skip 1 | Where-Object { $_ })
Say ("  следующий синк merge-tree: rc={0} (0 = чисто, 1 = конфликты); дерево {1}; конфликтных путей {2}" -f $mt.Rc, $mt.Lines[0].Substring(0, 9), $conf.Count)
foreach ($c in $conf) { Say "    $c" }
Say '  сборки этого синка НЕ делал (указание: не компилировать, идут прогоны).'

Say ''
if ($fail -eq 0) { Say 'ИТОГ: пуш принят побайтово, чужие головы не тронуты, обновления сняты, сборки не было'; exit 0 }
Say ("ИТОГ: приёмка с кодом {0}" -f $fail); exit $fail
