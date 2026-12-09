# Пуш единственной незакрытой своей работы + финальная приёмка обновлений.
# Идут прогоны сетки: не собираем, не компилируем, рабочих деревьев не касаемся.
# Пуш только refs/heads/fix-moe-cache-tune-room (наш коммит 3429a4569, ветки нет на форке);
# sync1617-replay не пушим — её 22 коммита написаны апстримными авторами, это носитель замера.
# Запуск: pwsh -NoProfile -File push_pending_2026-11-16_0010.ps1
# Коды: 0 = приёмка зелёная; 2 = расхождение после пуша; 3 = пуш не состоялся.

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$Engine = 'C:\Projects\Strata-3060Ti\engine'
$Harness = 'C:\Projects\Strata-3060Ti\harness'
$Unlock = 'C:\Projects\Strata-3060Ti\unlock'

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function Say([string]$s) { Write-Host $s }

Say '=== 0. префлайт: стенд занят, поэтому компиляции нет ==='
$eng = @(Get-Process -Name 'strata-q36', 'llama-server' -ErrorAction SilentlyContinue)
$py = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'queue|grid|live_' })
Say ("  движков: {0}; питонов прогонов: {1}" -f $eng.Count, $py.Count)

Say ''
Say '=== 1. пуш недостающей своей ветки (явный refspec) ==='
$loc = (G $Llama @('rev-parse', '--short', 'refs/heads/fix-moe-cache-tune-room')).Text
Say "  локальная fix-moe-cache-tune-room = $loc (коммит 3429a4569, автор BaHooo)"
$prevSrv = (G $Llama @('ls-remote', 'fork', 'refs/heads/fix-moe-cache-tune-room')).Text
Say ("  на форке до пуша: {0}" -f $(if ($prevSrv.Trim()) { $prevSrv } else { 'ветки нет' }))
$p = G $Llama @('push', 'fork', 'refs/heads/fix-moe-cache-tune-room:refs/heads/fix-moe-cache-tune-room')
Say ("  rc={0}" -f $p.Rc)
$p.Lines | ForEach-Object { Say "    $_" }
if ($p.Rc -ne 0) { Say '  пуш не состоялся'; exit 3 }

Say ''
Say '=== 2. приёмка побайтовая: то же полное значение на сервере ==='
$fail = 0
$fullLoc = (G $Llama @('rev-parse', 'refs/heads/fix-moe-cache-tune-room')).Text
$line = (G $Llama @('ls-remote', 'fork', 'refs/heads/fix-moe-cache-tune-room')).Text
$fullSrv = (($line -split "`t")[0])
if ($fullSrv -eq $fullLoc) { Say "  совпало: $fullLoc" }
else { $fail++; Say "  РАСХОЖДЕНИЕ: локальная $fullLoc, сервер $fullSrv" }
$anc = G $Llama @('merge-base', '--is-ancestor', 'refs/remotes/fork/master', 'refs/heads/fix-moe-cache-tune-room')
Say ("  fork/master является предком ветки: rc={0} (0 = да)" -f $anc.Rc)
if ($anc.Rc -ne 0) { $fail++ }

Say ''
Say '=== 3. что теперь на сервере по нашим головным веткам ==='
foreach ($b in 'master', 'kit-all-sync', 'h2d-hooks-head', 'bench-3060ti', 'h2d-hooks', 'pr-h2d-event-lifetime') {
    $l = (G $Llama @('rev-parse', "refs/heads/$b")).Text
    $r = G $Llama @('ls-remote', 'fork', "refs/heads/$b")
    $s = (($r.Text) -split "`t")[0]
    $verdict = if (-not $s) { 'НЕТ НА ФОРКЕ' } elseif ($s -eq $l) { 'совпадает' } else { 'РАСХОЖДЕНИЕ' }
    Say ("  {0,-22} локальная {1}  форк {2}  -> {3}" -f $b, $l.Substring(0, 9), $s.Substring(0, [Math]::Min(9, $s.Length)), $verdict)
}
Say '  (sync1617-replay сознательно не пушится: 22 её коммита — апстримные авторы, носитель замера)'

Say ''
Say '=== 4. обновления апстримов после fetch ==='
$ab = (G $Llama @('rev-list', '--left-right', '--count', 'refs/remotes/fork/master...refs/remotes/origin/master')).Text
Say "  llama fork/master vs origin/master: $ab (левое = наше впереди, правое = апстрим впереди)"
foreach ($c in (G $Llama @('log', '--oneline', '--no-decorate', 'refs/heads/master..refs/remotes/origin/master')).Lines | Where-Object { $_ }) {
    Say "    новый: $c"
}
$eab = (G $Engine @('rev-list', '--left-right', '--count', 'refs/heads/main...refs/remotes/upstream/main')).Text
Say "  engine main vs upstream/main: $eab"
foreach ($d in @(@{ n = 'engine'; p = $Engine }, @{ n = 'harness'; p = $Harness }, @{ n = 'unlock'; p = $Unlock })) {
    $rem = (G $d.p @('remote')).Text.Trim()
    if (-not $rem) { Say ("  {0}: remote нет" -f $d.n); continue }
    $st = (G $d.p @('status', '-sb')).Lines | Select-Object -First 1
    Say ("  {0}: {1}" -f $d.n, $st)
}

Say ''
if ($fail -gt 0) { Say "ИТОГ: расхождений $fail"; exit 2 }
Say 'ИТОГ: пуш принят побайтово, расхождений нет, сборки не было'
exit 0
