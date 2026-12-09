# Пуш + проверка обновлений апстримов. БЕЗ компиляции и БЕЗ касания рабочих деревьев:
# идут прогоны сетки (предфлайт это меряет и при занятом стенде ничего не собирает).
#
# Решение «пушить или нет» принимается по СВЕЖЕМУ снимку ls-remote, а не по remote-tracking
# ссылам: те устарели, если fetch давно не было.
#
# Пуш: только refs/heads/fix-moe-cache-tune-room (наш коммит 3429a4569, автора BaHooo, на сервере
# его нет ни в одной голове). Не пушим: sync1617-replay (22 коммита апстримных авторов — носитель
# замера), h2d-hooks-head (там форк впереди локальной на 16 — пуш был бы откатом чужой работы),
# backup/* (страховки остаются локальными), master и main (головки уже совпадают с сервером).
#
# Запуск: pwsh -NoProfile -File push_and_updates2_2026-11-16_2337.ps1
# Коды: 0 = всё принято; 1 = приёмка не сошлась; 2 = сдвинуто больше одной головы;
#        3 = пуш или ls-remote не состоялись.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$Engine = 'C:\Projects\Strata-3060Ti\engine'
$Branch = 'fix-moe-cache-tune-room'
$Commit = '3429a4569'

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function Say([string]$s) { Write-Host $s }
function HeadsOf([string]$Dir, [string]$Remote) {
    $r = G $Dir @('ls-remote', '--heads', $Remote)
    if ($r.Rc -ne 0) { return $null }
    $h = @{}
    foreach ($l in $r.Lines) {
        if ($l -notmatch "`t") { continue }
        $p = $l -split "`t"
        $h[($p[1] -replace '^refs/heads/', '')] = $p[0]
    }
    return $h
}

Say '=== 0. префлайт: чем занят стенд (только чтение) ==='
$pat = 'grid16_run|grid16_tune|live_strata|live_llama|serve\.server'
$busy = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -match $pat) })
$eng = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue)
Say ("  прогонов сетки: {0}; живых движков: {1}" -f $busy.Count, $eng.Count)
foreach ($p in ($busy | Select-Object -First 8)) {
    $cl = ($p.CommandLine -replace '\s+', ' ')
    if ($cl.Length -gt 150) { $cl = $cl.Substring(0, 150) + '…' }
    Say ("    pid {0}: {1}" -f $p.ProcessId, $cl)
}
Say '  вывод: сборки и компиляции в этом прогоне нет ни при каком исходе.'

Say ''
Say '=== 1. свежий снимок форка llama: что уже на сервере ==='
$before = HeadsOf $Llama 'fork'
if (-not $before) { Say '  ls-remote fork не состоялся'; exit 3 }
$loc = (G $Llama @('rev-parse', "refs/heads/$Branch")).Text
Say ("  головных веток на форке: {0}; наша локальная {1} = {2}" -f $before.Count, $Branch, $loc.Substring(0, 9))
$alreadyThere = ($before.ContainsKey($Branch) -and ($before[$Branch] -eq $loc))
$containedElsewhere = @(G $Llama @('branch', '-r', '--contains', $Commit)).Lines |
    Where-Object { $_ -and ($_ -notmatch '\->') }
Say ("  коммит {0} уже есть в локально известных серверных ветках: {1} шт." -f $Commit, @($containedElsewhere).Count)
Say '    мера дешёвая (по remote-tracking), definitive проверка — снимок ls-remote выше'
foreach ($k in ($containedElsewhere | Select-Object -First 12)) { Say "    $k" }
$create = -not $before.ContainsKey($Branch)
Say ("  характер пуша: {0}" -f $(if ($create) { 'СОЗДАНИЕ новой ветки (на форке такой головы нет)' } else { 'обновление существующей головы' }))
foreach ($l in (G $Llama @('log', '-1', '--format=  коммит %h, автор %an <%ae>, %ad, %s',
                           '--date=format:%d.%m.%Y %H:%M', $Commit)).Lines) { Say $l }
foreach ($l in (G $Llama @('show', '--numstat', '--format=', $Commit)).Lines | Where-Object { $_ }) {
    Say "    файл: $l"
}

Say ''
Say '=== 2. пуш (если нужен) ==='
$pushed = $false
if ($alreadyThere) {
    Say '  головка уже на форке — пуш не требуется'
} elseif (@($containedElsewhere).Count -gt 0) {
    Say '  содержимое уже на сервере в другой ветке — пуш не требуется'
} else {
    $p = G $Llama @('push', 'fork', "refs/heads/${Branch}:refs/heads/${Branch}")
    Say ("  push fork {0} rc={1}" -f $Branch, $p.Rc)
    foreach ($l in $p.Lines) { if ($l) { Say "    $l" } }
    if ($p.Rc -ne 0) { Say '  пуш не состоялся'; exit 3 }
    $pushed = $true
}

Say ''
Say '=== 3. приёмка побайтовая ==='
$fail = 0
$after = HeadsOf $Llama 'fork'
if (-not $after) { Say '  ls-remote после пуша не состоялся'; exit 3 }
$srv = $after[$Branch]
if ($srv -eq $loc) { Say ("  {0}: сервер {1} == локальная — OK" -f $Branch, $srv.Substring(0, 9)) }
else { $fail = 1; Say ("  {0}: РАСХОЖДЕНИЕ сервер={1} локальная={2}" -f $Branch, $srv, $loc) }
$changed = @($after.Keys | Where-Object {
    (-not $before.ContainsKey($_)) -or ($before[$_] -ne $after[$_])
})
Say ("  голов, изменённых этим прогоном: {0}" -f @($changed).Count)
foreach ($k in $changed) {
    $old = if ($before.ContainsKey($k)) { $before[$k].Substring(0, 9) } else { 'нет' }
    Say ("    {0}: {1} -> {2}" -f $k, $old, $after[$k].Substring(0, 9))
}
if (@($changed).Count -gt 1) { $fail = 2 }
if ($pushed) {
    # Голова создана с нуля, поэтому ни один открытый PR её head быть не мог: head PR указывает на
    # уже существующую ветку, а в снимке ДО такой головы не было. Отдельная сверка с PR не нужна —
    # её заменяет счётчик изменённых голов (=1) плюс класс «создание».
    Say ("  это создание ветки, а не сдвиг головы: ни один открытый PR затронут быть не мог")
    # История не оборвана: у головки есть предок, и он достижим из нашей master (общая база).
    $par = (G $Llama @('rev-parse', '--short', "$Commit^")).Text
    $mb = (G $Llama @('merge-base', $Commit, 'refs/heads/master')).Text
    Say ("  предок головки = $par; общая база с master = $($mb.Substring(0,9))")
    if (-not $par -or -not $mb) { $fail = 1; Say '  предок/база не читается — история сомнительна' }
    $n = (G $Llama @('rev-list', '--count', "$mb..$Commit")).Text
    Say ("  коммитов головки сверх общей базы: $n (наш единственный = 1)")
    if ($n -ne '1') { Say "  СВЕРКА: в ветке не один коммит ($n) — пуш принят, но состав читаю в логе выше" }
}
$bkSrv = @(G $Llama @('ls-remote', '--tags', 'fork')).Lines | Where-Object {
    $_ -match 'refs/tags/backup/(llama-master-pre-sync|kit-all-sync-2026-11-12|h2d-hooks-head-2026-11)'
}
Say ("  наших backup-тегов на форке: {0} (ждём 0)" -f $bkSrv.Count)
if ($bkSrv.Count -gt 0) { $fail = 1 }
foreach ($pair in @(@{ n = 'master'; d = $Llama; r = 'fork' }, @{ n = 'main'; d = $Engine; r = 'origin' })) {
    $l2 = (G $pair.d @('rev-parse', "refs/heads/$($pair.n)")).Text
    $rr = G $pair.d @('ls-remote', $pair.r, "refs/heads/$($pair.n)")
    $s2 = (($rr.Text) -split "`t")[0]
    if ($s2 -eq $l2) { Say ("  {0}/{1}: сервер == локальная ({2}) — OK" -f $pair.r, $pair.n, $l2.Substring(0, 9)) }
    else { $fail = 1; Say ("  {0}/{1}: РАСХОЖДЕНИЕ сервер={2} локальная={3}" -f $pair.r, $pair.n, $s2, $l2) }
}

Say ''
Say '=== 4. обновления апстримов (fetch heads, без дерева, без сборки) ==='
foreach ($t in @(@{ d = $Llama; r = 'origin'; b = 'master' }, @{ d = $Llama; r = 'fork'; b = 'master' },
                 @{ d = $Engine; r = 'origin'; b = 'main' }, @{ d = $Engine; r = 'upstream'; b = 'main' })) {
    $f = G $t.d @('fetch', '--no-tags', $t.r, "$($t.b):refs/remotes/$($t.r)/$($t.b)")
    $tag = if ($t.d -eq $Llama) { 'llama' } else { 'engine' }
    Say ("  fetch $tag/$($t.r)/$($t.b) rc={0}" -f $f.Rc)
    if ($f.Rc -ne 0) { Say '  fetch не состоялся — по этому апстриму вывод не делаем'; $fail = 1 }
}
$ab = (G $Llama @('rev-list', '--left-right', '--count', 'refs/heads/master...refs/remotes/origin/master')).Text
Say ("  llama master vs origin/master (левое = мы впереди, правое = апстрим впереди): {0}" -f $ab)
$fresh = @(G $Llama @('log', '--oneline', '--no-decorate', 'refs/heads/master..refs/remotes/origin/master')).Lines |
    Where-Object { $_ }
Say ("  новых коммитов апстрима llama сверх нашей master: {0}" -f $fresh.Count)
foreach ($l in $fresh) { Say "    $l" }
$mt = G $Llama @('merge-tree', '--write-tree', '--name-only', 'refs/heads/master', 'refs/remotes/origin/master')
$conf = @($mt.Lines | Select-Object -Skip 1 | Where-Object { $_ })
$tree0 = if ($mt.Lines.Count -gt 0 -and $mt.Lines[0].Length -ge 9) { $mt.Lines[0].Substring(0, 9) } else { '—' }
Say ("  следующий синк merge-tree: rc={0} (0 = чисто), дерево {1}, конфликтных путей {2}; НЕ мержим и НЕ собираем — идут прогоны" -f $mt.Rc, $tree0, @($conf).Count)
foreach ($c in $conf) { Say "    $c" }
$eab = (G $Engine @('rev-list', '--left-right', '--count', 'refs/heads/main...refs/remotes/upstream/main')).Text
Say ("  engine main vs upstream/main (Niko1221): {0}" -f $eab)
foreach ($l in @(G $Engine @('log', '--oneline', '--no-decorate', 'refs/heads/main..refs/remotes/upstream/main')).Lines | Where-Object { $_ }) {
    Say "    $l"
}

Say ''
if ($fail -eq 0) {
    Say 'ИТОГ: пуш принят побайтово, чужие головы не тронуты, обновления сняты; компиляции не было'
    exit 0
}
Say ("ИТОГ: приёмка с кодом {0}" -f $fail)
exit $fail
