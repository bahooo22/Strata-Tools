# Цепочка «витрина» для llama-master: мерж апстрима, коммит по телу, пуш - ТРЕМЯ отдельными фазами.
#
# Основание (решение пользователя 17.11 на развилке охвата): «Только витрина, без пересборки».
# Почему без сборки - доказано, а не на глаз: мастер НЕ является входом билда. build_kit.ps1 берёт
# llama-ногу из llama-kit (-S $src, строка 1147), а ggml для Страты из пина (-DSTRATA_GGML_DIR,
# строка 1108 = llama-3cf); CMakeCache прошлого цикла подтверждает: CMAKE_HOME_DIRECTORY =
# .../llama-kit и .../engine. Значит мерж в master не меняет ни одного байта в бинарниках, и
# «компилировать после обновления» про них просто неверно. Перелиновка kit-all-sync меняла бы
# только llama-ногу (29 файлов в компилируемых путях) - она решением пользователя НЕ делается.
#
# Почему фазы раздельно. Прошлый носитель (sync2_push) делал мерж и тут же хотел коммитить, а файла
# тела не было - выходил 3 с мержем, оставленным в индексе, и имя файла тела («...5commits...»)
# устарело бы в ту же секунду, как апстрим уйдёт ещё на коммит. Здесь: фаза merge снимает НАСТОЯЩИЕ
# цифры в E:/tmp/sync3_numstat.txt и замораживает предсказание merge-tree в sync3_state.json;
# тело пишется мной по этому файлу; фаза commit сверяет индекс с застывшим состоянием (если дерево
# сдвинулось - отказ), затем leakcheck, коммит и проверка дерева против предсказания; фаза push
# отправляет одной командой и принимает по полному хешу через ls-remote.
#
# Гейт занятости. Пользовательское «тогда жди окончания прогонов» вкодировано механически: фазы,
# меняющие состояние, отказывают при живых очередях/носителях/движках, пока не передан -Force.
# Освобождение handle у снятого сторожа больше не поднимает стадии 2 и 10 (носитель
# stop_stuck_guard_2026-11-17.ps1 отработал 02:09), поэтому подъём 2 и 10 - отдельный мой запуск.
#
# Запуск: pwsh -NoProfile -File sync3_master_merge_push_2026-11-17.ps1 -Phase check|merge|commit|push [-Force]
# Коды: 0 = фаза выполнена; 1 = приёмка не сошлась; 2 = мерж/индекс нечистые (откачен или не начат);
#       3 = не состоялся git-вызов (fetch, commit, push, ls-remote); 4 = стенд занят, -Force не дан.

param(
    [Parameter(Mandatory = $true)][ValidateSet('check', 'merge', 'commit', 'push')][string]$Phase,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Llama = 'C:\Projects\Strata-3060Ti\llama-master'
$GitDir = 'C:/Projects/Strata-3060Ti/llama.cpp/.git/worktrees/llama-master'
$S = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$Store = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-17_session'
$Leak = 'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
$Py = 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe'
$MsgSlug = 'MSG_master_sync3_2026-11-17'
$MsgFile = "$GitDir/$MsgSlug"
$Numstat = 'E:/tmp/sync3_numstat.txt'
$State = 'E:/tmp/sync3_state.json'
$BackupTag = 'refs/tags/backup/llama-master-pre-sync3-2026-11-17'
$UP = 'refs/remotes/origin/master'
$FORK = 'refs/remotes/fork/master'

function G([string[]]$A) {
    # git пишет нормальный прогресс в stderr ('From https://...' у fetch, 'remote: ...' у push), а при
    # $ErrorActionPreference='Stop' каждая такая строка становится NativeCommandError и роняет носитель
    # на здоровом вызове (проверено 02:13 на fetch origin). Поэтому на время вызова - Continue, а
    # признак отказа берём ТОЛЬКО из кода возврата; ErrorRecord разворачиваем в текст, чтобы stderr
    # не терялся в отчёте. Тот же дефект латентно жил в sync2_push_2026-11-16_2339.ps1.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & git -C $Llama @A 2>&1
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    $lines = @($out | ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { [string]$_ }
    })
    [pscustomobject]@{ Rc = $rc; Text = (@($lines) -join "`n"); Lines = @($lines) }
}
function Short([string]$rev) { (G @('rev-parse', '--short', $rev)).Text }
function Say([string]$s) { Write-Host $s }

function Scan-Prose([string]$file) {
    # Тот же класс, что и у git: любая строка python в stderr при Stop уронила бы мерку, и я бы
    # прочитала это как «скан не состоялся». Код возврата снимаю сразу после сканера, не из пайпа.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUTF8 = '1'
    $out = & $Py -X utf8 $Leak --prose $file 2>&1
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    $lines = @($out | ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { [string]$_ }
    })
    [pscustomobject]@{ Rc = $rc; Lines = $lines }
}

function Count-Behind {
    # Симметричную разность тут считать нельзя: 'A...B' в git log даёт и чужие, и наши коммиты
    # (на этой же мере потерял 50 лишних строк). Здесь ровно «чего апстрим имеет, а мы нет».
    $c = G @('rev-list', '--count', ("HEAD.." + $UP))
    if ($c.Rc -ne 0) { return -1 }
    return [int]$c.Text
}

function Get-Numstat {
    $ns = G @('diff', '--cached', '--numstat')
    if ($ns.Rc -ne 0) { return $null }
    return (@($ns.Lines | Where-Object { $_ }) -join "`n")
}

function Summarize-Numstat([string]$txt) {
    $a = 0; $d = 0; $bin = 0; $rows = @($txt -split "`n" | Where-Object { $_ })
    foreach ($l in $rows) {
        $p = $l -split "`t"
        if ($p[0] -eq '-' -or $p[1] -eq '-') { $bin++; continue }
        $a += [int]$p[0]; $d += [int]$p[1]
    }
    return [pscustomobject]@{ Rows = $rows.Count; Add = $a; Del = $d; Bin = $bin }
}

function Gate-Stand([string]$what) {
    . "$S\stand_probe_2026-11-16.ps1"
    $queueMarks = @(Get-ChildItem -LiteralPath $S -Filter 'queue_*.ps1' | ForEach-Object { $_.Name })
    $marks = @($queueMarks + @('grid16_run_2026-11-16.py', 'live_strata.py', 'needle_run.py',
              'code_exec_2026-11-16.py', 'apply_best_2026-11-16.py', 'serve.server',
              'build_kit.ps1', 'kit502_local_full_build_2026-11-14.ps1'))
    $rows = Get-StandBusyRows -Marks $marks
    if ($null -eq $rows) { Say '  зонд процессов не состоялся - фаза не начинается'; return 3 }
    $keep = @($rows | Where-Object { $_ -notmatch '\|bash\.exe\|' -and $_ -notmatch '\|conhost\.exe\|' })
    $keep = @($keep | Where-Object { $_ -notmatch 'sync3_master_merge_push' })
    if (@($keep).Count -gt 0 -and -not $Force) {
        Say ("  стенд занят: процессов {0}; {1} не начинается (ждём тишины или -Force)" -f @($keep).Count, $what)
        foreach ($r in ($keep | Select-Object -First 6)) {
            $pid_, $t, $n, $cmd = $r -split '\|', 4
            $cmd = ($cmd -replace '\s+', ' '); if ($cmd.Length -gt 130) { $cmd = $cmd.Substring(0, 130) + '…' }
            Say ("    pid {0} старт {1} {2}: {3}" -f $pid_, $t, $n, $cmd)
        }
        return 4
    }
    Say ("  процессов на стенде: {0} (съёмка {1})" -f @($keep).Count, $(if ($Force) { 'игнорируется по -Force' } else { 'слита' }))
    return 0
}

function Show-Head {
    $head = Short 'HEAD'
    $dirty = @(G @('status', '--porcelain')).Lines | Where-Object { $_ }
    # Porcelain = XY: X (первая колонка) - индекс, Y (вторая) - рабочее дерево, '??' - untracked.
    # Разбор по колонкам нужен потому, что staged-пачка в фазе commit есть мой же мерж из фазы merge,
    # а чужая работа видна именно в Y или в untracked - их и запрещено пропускать.
    $idx = @($dirty | Where-Object { $_.Substring(0, 1) -ne ' ' -and $_.Substring(0, 1) -ne '?' })
    $untr = @($dirty | Where-Object { $_.Substring(0, 2) -eq '??' })
    $work = @($dirty | Where-Object { $_.Substring(1, 1) -ne ' ' } | Where-Object { $_.Substring(0, 2) -ne '??' })
    Say ("  HEAD = $head; грязных записей = {0} (индекс {1} / дерево {2} / untracked {3})" -f $dirty.Count, $idx.Count, $work.Count, $untr.Count)
    foreach ($x in (@($work) + @($untr) | Select-Object -First 10)) { Say "    $x" }
    return [pscustomobject]@{ Head = $head; Dirty = $dirty.Count; Index = $idx.Count; Work = $work.Count; Untracked = $untr.Count }
}

Say ("часы: {0:yyyy-MM-dd HH:mm:ss}; фаза = $Phase" -f (Get-Date))

Say ''
Say '=== 0. состояние дерева и сколько апстрима нас опережает ==='
$st0 = Show-Head
if ($Phase -eq 'commit') {
    # Здесь запрещены только чужие записи: staged-пачка - это мерж, положенный фазой merge, её
    # подлинность доказывают ниже MERGE_HEAD, HEAD против headBefore и посимвольная сверка с numstat.
    if ($st0.Work -gt 0 -or $st0.Untracked -gt 0) {
        Say '  в рабочем дереве есть чужие правки или файлы - фаза не начинается'; exit 3
    }
    Say ("  staged-пачка = {0} записей (проверяется на numstat фазы merge), чужого в дереве 0" -f $st0.Index)
} elseif ($st0.Dirty -gt 0 -and $Phase -ne 'check') {
    Say '  дерево занято чужой правкой - фаза не начинается'; exit 3
}
foreach ($r in 'fork', 'origin') {
    $f = G @('fetch', '--no-tags', $r, ('master:refs/remotes/' + $r + '/master'))
    Say ("  fetch $r/master rc={0}" -f $f.Rc)
    if ($f.Rc -ne 0) { Say '  fetch не состоялся'; exit 3 }
}
$upTip = Short $UP
$forkTip = Short $FORK
$behind = Count-Behind
$rl = (G @('rev-list', '--left-right', '--count', ('refs/heads/master...' + $UP))).Text
$rlf = (G @('rev-list', '--left-right', '--count', ('refs/heads/master...' + $FORK))).Text
Say ("  апстрим = $upTip; форк = $forkTip; локальный master = $($st0.Head)")
Say ("  коммитов апстрима без нас (HEAD..origin/master) = $behind")
Say ("  master vs origin/master (мы впереди / они впереди): $rl")
Say ("  master vs fork/master (мы / они): $rlf")
Say '  чем именно апстрим впереди:'
foreach ($l in (G @('log', '--oneline', '--no-decorate', $UP, '^HEAD')).Lines | Where-Object { $_ }) { Say "    $l" }

Say ''
Say '=== 1. гейт: мерж обязуется быть чистым, иначе ничего не трогаем ==='
# Пробный merge-tree снимается и в фазе check: он пишет только объекты и ничего не двигает, а мне
# важно ЗНАТЬ про конфликты до сигнала тишины, а не узнать их в 3 ночи посреди окна.
# Ранний выход «нечего мержить» законен ТОЛЬКО для фазы merge: после коммита HEAD..origin/master
# справедливо равен нулю, и та же строка в фазе push означала бы «ничего не пушим» - я в неё и
# уперлась бы на первом же вечере.
if ($Phase -eq 'merge' -and $behind -le 0) { Say '  апстрим нас не опережает - мержить нечего'; exit 0 }
$mt = G @('merge-tree', '--write-tree', '--name-only', 'refs/heads/master', $UP)
$mtTree = if ($mt.Lines.Count) { $mt.Lines[0].Trim() } else { '' }
$mtConf = @($mt.Lines | Select-Object -Skip 1 | Where-Object { $_ })
Say ("  merge-tree: rc={0} (0 = чисто), предсказанное дерево {1}, конфликтных путей {2}" -f $mt.Rc, $(if ($mtTree) { $mtTree.Substring(0, 10) } else { '—' }), @($mtConf).Count)
foreach ($c in $mtConf) { Say "    $c" }
if ($mt.Rc -ne 0) { Say '  мерж не чистый - останавливаюсь, голова и индекс не тронуты'; exit 2 }
if ($Phase -eq 'check') {
    Say ''
    Say 'ИТОГ: check - замер плюс пробный merge-tree (чисто); головы и индекс не тронуты'
    exit 0
}

if ($Phase -eq 'merge') {
    $g = Gate-Stand 'мерж'
    if ($g -ne 0) { exit $g }
    Say ''
    Say '=== 2. страховка и сам мерж (в индекс, без коммита) ==='
    $bk = G @('update-ref', $BackupTag, 'refs/heads/master')
    Say ("  {0} = {1}, rc={2} (локально, не пушится)" -f $BackupTag, $st0.Head, $bk.Rc)
    if ($bk.Rc -ne 0) { Say '  страховка не создана - мерж не начинается'; exit 3 }
    $mg = G @('merge', '--no-commit', '--no-ff', $UP)
    Say ("  git merge --no-commit rc={0}" -f $mg.Rc)
    foreach ($l in $mg.Lines) { if ($l) { Say "    $l" } }
    $unres = @(G @('diff', '--name-only', '--diff-filter=U')).Lines | Where-Object { $_ }
    Say ("  неразрешённых файлов: {0} (ждём 0)" -f @($unres).Count)
    if (@($unres).Count -gt 0) {
        foreach ($u in $unres) { Say "    $u" }
        $ab = G @('merge', '--abort')
        Say ("  конфликт - мерж откачен, rc_abort={0}" -f $ab.Rc)
        exit 2
    }
    Say ''
    Say '=== 3. numstat того, что лёгло в индекс (единственный носитель цифр для тела) ==='
    $nsTxt = Get-Numstat
    if ($null -eq $nsTxt) { Say '  numstat не снят'; exit 3 }
    Set-Content -LiteralPath $Numstat -Value $nsTxt -Encoding UTF8
    $sm = Summarize-Numstat $nsTxt
    Say ("  записей: {0}; суммарно +{1}/-{2}; бинарных: {3}; файл: {4}" -f $sm.Rows, $sm.Add, $sm.Del, $sm.Bin, $Numstat)
    Say '  --- файлы ---'
    foreach ($l in (@($nsTxt -split "`n") | Where-Object { $_ } | Sort-Object)) { Say "    $l" }
    $obj = [ordered]@{
        at = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); headBefore = $st0.Head; upTip = $upTip
        behind = $behind; mtTree = $mtTree; rows = $sm.Rows; add = $sm.Add; del = $sm.Del; bin = $sm.Bin
        nsHash = (Get-FileHash -LiteralPath $Numstat -Algorithm SHA256).Hash
        msgFile = $MsgFile
    }
    $obj | ConvertTo-Json | Set-Content -LiteralPath $State -Encoding UTF8
    Say ("  состояние заморожено: $State")
    Say ''
    Say 'ИТОГ: мерж в индексе, коммита НЕТ - по numstat пишется тело, затем -Phase commit'
    exit 0
}

Say ''
# Дальнейшие секции 2 и 3 - только фаза commit. Фаза push не трогает индекс: её задача доказать,
# что локальный HEAD есть мерж-коммит с апстримным родителем, и принять форк по полному хешу.
if ($Phase -eq 'commit') {
Say '=== 2. сверка индекса с застывшим состоянием фазы merge ==='
$g = Gate-Stand 'коммит'
if ($g -ne 0) { exit $g }
if (-not (Test-Path -LiteralPath $State)) { Say "  состояния нет: $State - фаза merge не предшествовала"; exit 3 }
$sn = Get-Content -LiteralPath $State -Raw -Encoding UTF8 | ConvertFrom-Json
$headNow = Short 'HEAD'
if ($headNow -ne $sn.headBefore) { Say "  HEAD сдвинулся: было $($sn.headBefore), стало $headNow - разбор вручную"; exit 3 }
# rev-parse -q --verify, а не 'Short': при отсутствии ref G пишет fatal в stdout-поток (2>&1), и
# проверка «строка пустая» превратилась бы в «MERGE_HEAD есть» с текстом фаталита внутри.
$mh = G @('rev-parse', '-q', '--verify', 'MERGE_HEAD')
if ($mh.Rc -ne 0) { Say '  MERGE_HEAD нет - мержа в индексе не осталось (или он уже закоммичен)'; exit 3 }
Say ("  MERGE_HEAD = {0}" -f $mh.Text.Trim())
$nsNow = Get-Numstat
if ($null -eq $nsNow) { Say '  numstat не снят'; exit 3 }
$nsNow = $nsNow.TrimEnd()
$nsWas = (Get-Content -LiteralPath $Numstat -Raw -Encoding UTF8).TrimEnd().TrimStart([char]0xFEFF)
$smNow = Summarize-Numstat $nsNow
Say ("  состояние фазы merge: +{0}/-{1}, записей {2}; сейчас: +{3}/-{4}, записей {5}" -f
    $sn.add, $sn.del, $sn.rows, $smNow.Add, $smNow.Del, $smNow.Rows)
if ($smNow.Rows -ne $sn.rows -or $smNow.Add -ne $sn.add -or $smNow.Del -ne $sn.del) {
    Say '  индекс разошёлся с замером - тело писалось бы по чужим цифрам, коммита нет'; exit 2
}
if ($nsNow -ne $nsWas) { Say '  сводка совпала, а пофайловая дельта - нет (перестановка/правка между замерами)'; exit 2 }
Say ("  staged-дельта == замер фазы merge посимвольно; файл цифр: {0}" -f $Numstat)
Say ''
Say '=== 3. тело: скан утечек, затем коммит ==='
    if (-not (Test-Path -LiteralPath $MsgFile)) {
        Say "  файла тела нет: $MsgFile - коммита нет (мерж оставлен в индексе)"
        exit 3
    }
    $bodyBytes = @(Get-Content -LiteralPath $MsgFile -Encoding UTF8)
    Say ("  тело: строк {0}; байт {1}" -f @($bodyBytes).Count, (Get-Item -LiteralPath $MsgFile).Length)
    $sc = Scan-Prose $MsgFile
    $rcScan = $sc.Rc
    $scan = $sc.Lines
    Say ("  leakcheck по телу: rc={0} (0 = чисто, 2 = проверка не состоялась); строк вывода {1}" -f $rcScan, @($scan).Count)
    foreach ($l in ($scan | Select-Object -First 8)) { Say "    $l" }
    if ($rcScan -ne 0) { Say '  находки в теле - коммита нет'; exit 1 }
    $cm = G @('-c', 'user.name=BaHooo', '-c', 'user.email=160755864+bahooo22@users.noreply.github.com',
              'commit', '-F', $MsgFile)
    Say ("  git commit -F: rc={0}" -f $cm.Rc)
    foreach ($l in $cm.Lines) { if ($l) { Say "    $l" } }
    if ($cm.Rc -ne 0) { Say '  коммит не состоялся'; exit 3 }
    $newHead = Short 'HEAD'
    $treeNew = (G @('rev-parse', ('HEAD^{tree}'))).Text
    $par = (G @('rev-list', '--parents', '-n', '1', 'HEAD')).Text
    Say ("  новый HEAD = $newHead; цепочка родителей = $par")
    $fail = 0
    if ($treeNew -eq $sn.mtTree) { Say '  дерево == предсказание merge-tree - побайтово то, что мерили' }
    else { Say "  РАСХОЖДЕНИЕ: merge-tree сулил $($sn.mtTree), получили $treeNew"; $fail = 1 }
    # Скан тела ИЗ ИСТОРИИ, а не только входного файла: файл я удаляю, а в историю уезжает ровно то,
    # что разобрал git (могли съесть комментарии '# ...'). Мерка принимает ФАЙЛ, поэтому сначала
    # выгрузка, иначе leakcheck вернёт rc=2 «вход не читается», и я прочту это как «чисто».
    $bodyDump = 'E:/tmp/sync3_body_after.txt'
    Set-Content -LiteralPath $bodyDump -Value (G @('log', '-1', '--format=%B')).Text -Encoding UTF8
    $sc2 = Scan-Prose $bodyDump
    $rcBody = $sc2.Rc
    $scan2 = $sc2.Lines
    Say ("  скан ТЕЛА ИЗ ИСТОРИИ ({0} байт): rc={1}; строк вывода {2}" -f
        (Get-Item -LiteralPath $bodyDump).Length, $rcBody, @($scan2).Count)
    foreach ($l in ($scan2 | Select-Object -First 6)) { Say "    $l" }
    if ($rcBody -ne 0) { $fail = 1 }
    if (-not (Test-Path -LiteralPath $Store)) { New-Item -ItemType Directory -Path $Store | Out-Null }
    $art = "$Store/msg-$newHead.txt"
    Copy-Item -LiteralPath $MsgFile -Destination $art -Force
    Say ("  артефакт RU+EN: $art ({0} байт)" -f (Get-Item -LiteralPath $art).Length)
    Remove-Item -LiteralPath $MsgFile -Force
    # Считать нужно свои файлы: в worktree-слове .git этого куста лежат чужие MSG_* (замер 05.11 -
    # MSG_graph_nodes), их удаление было бы чужой работой, а «ждём 0» по всем MSG_* - ложным падением.
    $mine = @(Get-ChildItem -LiteralPath $GitDir -Filter 'MSG_*' -ErrorAction SilentlyContinue | Where-Object { $_.Name -eq $MsgSlug })
    $foreign = @(Get-ChildItem -LiteralPath $GitDir -Filter 'MSG_*' -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne $MsgSlug })
    Say ("  моих MSG_* осталось: {0} (ждём 0); чужих в слое: {1} - не трогать" -f @($mine).Count, @($foreign).Count)
    foreach ($x in (@($foreign) | Select-Object -First 5)) { Say ("    чужой: {0}" -f $x.Name) }
    Say ''
    if (@($mine).Count -gt 0) { Say '  своё тело не удалено - уборку проверить вручную'; exit 1 }
    if ($fail -ne 0) { Say 'ИТОГ: коммит есть, но приёмка с расхождением - ПУШ не объявлять готовым'; exit 1 }
    Say 'ИТОГ: мерж закоммичен, дерево совпало с merge-tree, тело просканировано из истории; далее -Phase push'
    exit 0
}

Say ''
if ($Phase -eq 'push') {
Say '=== 4. доказательство, что пушим именно мерж, затем пуш и побайтовая приёмка ==='
$g = Gate-Stand 'пуш'
if ($g -ne 0) { exit $g }
if (-not (Test-Path -LiteralPath $State)) { Say "  состояния нет: $State - нечем доказать апстримного родителя"; exit 3 }
$sn = Get-Content -LiteralPath $State -Raw -Encoding UTF8 | ConvertFrom-Json
$par = @((G @('rev-list', '--parents', '-n', '1', 'HEAD')).Text -split '\s+' | Where-Object { $_ })
if (@($par).Count -lt 3) { Say ("  HEAD не мерж-коммит (разобрано хешей: {0}) - пуш останавливаю" -f @($par).Count); exit 1 }
$matchUp = @()
foreach ($p in $par[1..(@($par).Count - 1)]) {
    $ps = (G @('rev-parse', '--short', $p)).Text
    Say ("    родитель {0}{1}" -f $ps, $(if ($ps -eq $sn.upTip) { ' == верхушка апстрима из замера' } else { '' }))
    if ($ps -eq $sn.upTip) { $matchUp += $p }
}
if (@($matchUp).Count -eq 0) {
    Say ("  ни один родитель не равен записанной верхушке апстрима {0} - пуш останавливаю" -f $sn.upTip); exit 1
}
$localFull = (G @('rev-parse', 'HEAD')).Text
$ps = G @('push', 'fork', 'master:master')
Say ("  git push fork master:master rc={0}" -f $ps.Rc)
foreach ($l in $ps.Lines) { if ($l) { Say "    $l" } }
if ($ps.Rc -ne 0) { Say '  пуш не состоялся'; exit 3 }
$remote = G @('ls-remote', 'fork', 'refs/heads/master')
if ($remote.Rc -ne 0) { Say '  ls-remote не состоялся - состояние форка неизвестно'; exit 3 }
$srvFull = (($remote.Text) -split "`t")[0]
$fail = 0
Say ("  локальная master = {0}" -f $localFull)
Say ("  форк/master      = {0}" -f $srvFull)
if ($srvFull -eq $localFull) { Say '  полное значение совпало - побайтовая приёмка пройдена' }
else { Say '  РАСХОЖДЕНИЕ по полному хешу'; $fail = 1 }
$rlf2 = (G @('rev-list', '--left-right', '--count', ('refs/heads/master...' + $FORK))).Text
Say ("  после пуша master vs fork/master: $rlf2 (ждём '0 0'; локальные refs/remotes устарели - сверяю по ls-remote)")
# Мерка «страховки не уехали» обязана различать НАШИ refs и чужие. Локально refs/tags/backup/* = 30,
# из них 23 - чужие, приехавшие из апстрима (backup/20260930-*, backup/allozaur-*): они есть и на
# форке, поэтому любое сравнение «все локальные backup/* против всех удалённых» обречено на ложное
# падение здорового пуша. Семья этого носителя - страховки вида *pre-sync*; запрещён только её отъезд.
$bkLocal = @((G @('for-each-ref', '--format=%(refname)', 'refs/tags/backup/')).Lines | Where-Object { $_ })
$bkMine = @($bkLocal | Where-Object { $_ -match 'pre-sync' })
$bkSrv = @(G @('ls-remote', '--tags', 'fork')).Lines | Where-Object { $_ -match 'refs/tags/backup/' }
$bkSrvNames = @($bkSrv | ForEach-Object { (($_ -split "`t")[1]).Trim() })
$bkBoth = @($bkMine | Where-Object { $bkSrvNames -contains $_ })
Say ("  страховок нашей семьи (*pre-sync*) локально {0}, чужих backup/* на форке {1}, уехало {2} (ждём 0)" -f
    @($bkMine).Count, @($bkSrv).Count, @($bkBoth).Count)
foreach ($x in ($bkBoth | Select-Object -First 10)) { Say "    уехал: $x" }
if (@($bkBoth).Count -gt 0) { $fail = 1 }
Say ("  апстрим после мержа: master vs origin/master = {0}" -f (G @('rev-list', '--left-right', '--count', ('refs/heads/master...' + $UP))).Text)
Say ''
if ($fail -ne 0) { Say 'ИТОГ: пуш выполнен, но приёмка с расхождением - разбираться сейчас'; exit 1 }
Say 'ИТОГ: витрина обновлена на форке, компиляции не было (master не вход сборки); стадии 2 и 10 ещё не подняты'
exit 0
}
