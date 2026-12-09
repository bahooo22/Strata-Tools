# Приёмка синка ПОСЛЕ исправления метрики + разбор дельты апстрима.
# Правки метрики: (1) предок сверяется с ВЛИТЫМ коммитом 4303cd94a, а не со свежепришедшей
# верхушкой origin/master; (2) вместо «backup-тегов на сервере = 0» (у апстрима их 23, форк
# унаследовал их при создании) проверяется отсутствие НАШИХ backup-тегов.
# Только чтение + ls-remote; ничего не пушим, не компилируем, дерево не трогаем.
# Запуск: pwsh -NoProfile -File acceptance_fix_2026-11-16_2321.ps1
# Коды: 0 = всё зелёное; 2 = есть настоящее расхождение; 3 = не состоялся fetch/ls-remote.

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

$fail = 0

Say '=== 1. предок влитого коммита (не верхней границы апстрима) ==='
$mergedTip = '4303cd94a'
$anc = GitIn $Llama @('merge-base', '--is-ancestor', $mergedTip, 'refs/heads/master')
if ($anc.Rc -eq 0) { Say "  $mergedTip является предком локальной master — история не оборвана" }
else { $fail++; Say "  РАСХОЖДЕНИЕ: $mergedTip не предок master (rc=$($anc.Rc))" }
$fresh = (GitIn $Llama @('rev-parse', '--short', 'refs/remotes/origin/master')).Text
Say "  верхушка апстрима сейчас: $fresh (после нашего мержа пришло ещё 5)"

Say ''
Say '=== 2. наши backup-теги на сервере (ждём: ни одного) ==='
$ours = (GitIn $Llama @('tag', '-l')).Lines | Where-Object {
    $_ -match '^backup/(llama-master-pre-sync|kit-all-sync|h2d-hooks-head)-'
}
Say ("  наших backup-тегов локально: {0}" -f @($ours).Count)
$remoteTags = (GitIn $Llama @('ls-remote', '--tags', 'fork')).Lines
$leaked = @()
foreach ($t in $ours) {
    $hit = @($remoteTags | Where-Object { $_ -match "/$([regex]::Escape($t))`$" })
    if ($hit.Count -gt 0) { $leaked += $t }
}
if ($leaked.Count -eq 0) { Say '  на форке наших страховок нет — OK' }
else { $fail++; Say ("  ПРОТЕКЛО НА СЕРВЕР: " + ($leaked -join ', ')) }
$allSrv = @($remoteTags | Where-Object { $_ -match 'refs/tags/' }).Count
$allUp = @(GitIn $Llama @('ls-remote', '--tags', 'origin')).Lines | Where-Object { $_ -match 'refs/tags/' }
Say ("  тегов на форке {0}, на апстриме {1} — форк унаследовал чужие (в т.ч. 23 backup/* от апстрима)" -f $allSrv, @($allUp).Count)

Say ''
Say '=== 3. побайтовая приёмка запушенных головок ==='
$pairs = @(
    @{ Dir = $Llama; Remote = 'fork'; Ref = 'master';   Local = 'refs/heads/master' },
    @{ Dir = $Engine; Remote = 'origin'; Ref = 'main';  Local = 'refs/heads/main' }
)
foreach ($p in $pairs) {
    $srvLine = GitIn $p.Dir @('ls-remote', $p.Remote, $p.Ref)
    if ($srvLine.Rc -ne 0) { $fail++; Say ("  ls-remote {0}/{1} НЕ СОСТОЯЛСЯ rc={2}" -f $p.Remote, $p.Ref, $srvLine.Rc); continue }
    $srv = (($srvLine.Text) -split "`t")[0]
    $loc = (GitIn $p.Dir @('rev-parse', $p.Local)).Text
    if ($srv -and ($srv -eq $loc)) { Say ("  {0}/{1}: сервер == локальная ({2}) — OK" -f $p.Remote, $p.Ref, $loc.Substring(0, 9)) }
    else { $fail++; Say ("  {0}/{1}: РАСХОЖДЕНИЕ сервер={2} локальная={3} — ЕСТЬ ЧТО ПУШИТЬ" -f $p.Remote, $p.Ref, $srv, $loc) }
}

Say ''
Say '=== 4. какие локальные ветки вообще не представлены на форке ==='
$lb = (GitIn $Llama @('for-each-ref', '--format=%(refname:short)', 'refs/heads')).Lines | Where-Object { $_ }
$rb = (GitIn $Llama @('ls-remote', '--heads', 'fork')).Lines | ForEach-Object { (($_ -split "`t")[1] -replace '^refs/heads/', '') } | Where-Object { $_ }
foreach ($b in $lb) {
    if ($b -match '^backup/') { continue }
    if ($b -in $rb) {
        $loc = (GitIn $Llama @('rev-parse', "refs/heads/$b")).Text
        $srvLine = GitIn $Llama @('ls-remote', 'fork', "refs/heads/$b")
        $srv = (($srvLine.Text) -split "`t")[0]
        $mark = if ($srv -eq $loc) { 'совпадает' } else { 'РАСХОЖДЕНИЕ' }
        Say ("  {0}: есть на форке, {1}" -f $b, $mark)
    } else {
        $n = (GitIn $Llama @('rev-list', '--count', "refs/remotes/fork/master..refs/heads/$b")).Text
        Say ("  {0}: НА ФОРКЕ НЕТ ({1} комм. сверх fork/master)" -f $b, $n)
    }
}

Say ''
Say '=== 5. свежие 5 коммитов апстрима: файлы и пересечение с нашим путём ==='
$range = "$mergedTip..refs/remotes/origin/master"
$log = (GitIn $Llama @('log', '--oneline', '--no-decorate', $range)).Lines | Where-Object { $_ }
foreach ($l in $log) { Say "  $l" }
$names = (GitIn $Llama @('diff', '--name-only', $range)).Lines | Where-Object { $_ }
Say ("  затронуто файлов: {0}" -f @($names).Count)
foreach ($f in $names) { Say "    $f" }
Say '  --- пересечение с нашим путём (наш профиль / страта / ggml-cuda / moe / serve) ---'
$hot = @($names | Where-Object { $_ -match '(?i)(ggml-cuda|cuda/mma|moe|llama-server|server/|chat_templates|jinja|convert_hf|llama-model|llama-arch)' })
Say ("  горячих файлов: {0}" -f @($hot).Count)
foreach ($f in $hot) { Say "    $f" }

Say ''
if ($fail -gt 0) { Say "ИТОГ: настоящих расхождений $fail"; exit 2 }
Say 'ИТОГ: приёмка зелёная (метрика исправлена), расхождений нет'
exit 0
