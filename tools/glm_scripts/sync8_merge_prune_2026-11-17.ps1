#requires -Version 7
# Сведение рабочих патчей в main (engine) и master (llama.cpp) + удаление лишних локальных веток.
#
#   сухой прогон:  pwsh -NoProfile -ExecutionPolicy Bypass -File sync8_merge_prune_2026-11-17.ps1
#   применение:    ... -File sync8_merge_prune_2026-11-17.ps1 -Apply
#
# Состав взят из инвентаря sync7 (patch-id + дельта дерева + субъекты), а не из памяти:
#   engine main = 9c2761a8d, HEAD=main, дерево чистое, история полная;
#   llama master = 032cfaa97, checked out в worktree llama-master, история ОБРЕЗАНА (shallow).
# Сухой прогон ничего не меняет: конфликты считаются git merge-tree во временном индексе.
# Применение: сначала backup-тег на основную ветку, затем merge --no-ff по списку; конфликтная
# ветка откатывается merge --abort и остаётся живой. Удаление веток: только если не удерживается
# worktree; занятые печатаются с путём и размером - их каталоги удаляются отдельным подтверждением.
# Push не делается ни в каком режиме.

param([switch]$Apply)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$EngineRepo  = 'C:\Projects\Strata-3060Ti\engine'
$LlamaRepo   = 'C:\Projects\Strata-3060Ti\llama.cpp'
$LlamaMaster = 'E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-master'
$TagStamp    = '2026-11-17'

# engine: рабочие патчи. kit-all идёт первым: в него уже влиты fa-mma, q4k-down-experts и
# pr-serve-oom-mib, после него остальные ветки перепроверяются по новому кончику и чистые сольются,
# а конфликтные останутся живыми.
$EngineMerge = @('pr-serve-oom-mib', 'kit-all', 'upstream-patches', 'q4k-down-experts', 'pr-super-chunk', 'pr-fa-mma')
# engine: 0 невлитых по patch-id, но дерево расходится - только разбор диффа, без слияния
$EngineReview = @('fa-mma', 'super-chunk-a', 'gdn-step0')
# engine: отклонённое/слитое/устаревшее/заметки - к удалению
$EngineDrop = @('a-only', 'b2-a', 'b2-only', 'c-only', 'decode-optim', 'engine-on-master', 'q8-kv',
                'api-model-caps', 'q36-oom-diagnostics', 'route-prior-log', 'start-failure-hints',
                'super-chunk', 'sync-upstream')

# llama: рабочие (диагностика графа, тест аллокации, подбор кэша)
$LlamaMerge = @('fix-moe-cache-tune-room', 'h2d-hooks-head', 'pr-h2d-event-lifetime')
# llama: устаревшая база (1240 дельта), старый реплей, дубли backup-веток
$LlamaDrop = @('h2d-hooks', 'sync1617-replay', 'backup/kit-all-sync-2026-11-12',
               'backup/llama-master-pre-sync-2026-11-16', 'backup/h2d-hooks-head-2026-11-07',
               'backup/h2d-hooks-head-2026-11-07-2')

function G([string]$Repo, [string[]]$a) {
    $out = & git -C $Repo @a 2>&1
    $rc = $LASTEXITCODE
    return , @($rc, ($out -join "`n"))
}
function Sec([string]$s) { Write-Output ''; Write-Output "### $s" }

# ветки, удерживаемые worktree: по ним merge делать нельзя без чужого согласия, а branch -D невозможен
function HeldByWorktree([string]$Repo) {
    $h = @{}
    $r = G $Repo @('worktree', 'list', '--porcelain')
    $wt = ''
    foreach ($ln in ($r[1] -split "`n")) {
        if ($ln -match '^worktree (.+)$') { $wt = $Matches[1] }
        elseif ($ln -match '^branch refs/heads/(.+)$') { $h[$Matches[1]] = $wt }
    }
    return $h
}

function SweepTree([string]$Label, [string]$Repo, [string]$Main, [string[]]$MergeList,
                   [string[]]$ReviewList, [string[]]$DropList) {
    Sec "$Label : $Repo (основная ветка $Main)"
    if (-not (Test-Path (Join-Path $Repo '.git'))) { Write-Output '    !! нет .git - нога пропущена'; return }
    $held = HeldByWorktree $Repo
    $mainTip = (G $Repo @('rev-parse', '--short', "refs/heads/$Main"))[1]
    $dirty = @(($(G $Repo @('status', '--porcelain'))[1] -split "`n") | Where-Object { $_.Trim() })
    Write-Output "    $Main = $mainTip | грязных записей в этом дереве: $($dirty.Count)"
    if ($dirty.Count) { Write-Output '    !! рабочее дерево не чисто - merge в Apply будет остановлен'; return }

    # 0) разбор веток, где patch-id говорит «влито», а дерево расходится - не потерян ли наш фикс
    foreach ($b in $ReviewList) {
        $exists = (G $Repo @('rev-parse', '--verify', '-q', "refs/heads/$b"))[0] -eq 0
        if (-not $exists) { Write-Output "    ветка $b : нет локально"; continue }
        Write-Output ''
        Write-Output "    РАЗБОР $b (0 невлитых по patch-id, но дерево расходится):"
        $r = G $Repo @('diff', "$Main...$b")
        $lines = @(($r[1] -split "`n") | Where-Object { $_.Trim() })
        Write-Output ("      строк диффа: " + $lines.Count + " (печатаются первые 60)")
        foreach ($ln in ($lines | Select-Object -First 60)) { Write-Output ('      ' + $ln) }
    }

    # 1) сухой прогон/слияние по списку
    foreach ($b in $MergeList) {
        $exists = (G $Repo @('rev-parse', '--verify', '-q', "refs/heads/$b"))[0] -eq 0
        Write-Output ''
        if (-not $exists) { Write-Output "    ветка $b : нет локально - пропуск"; continue }
        $r = G $Repo @('cherry', '-v', $Main, "refs/heads/$b")
        $plus = @(($r[1] -split "`n") | Where-Object { $_ -match '^\+ ' })
        if (-not $plus.Count) { Write-Output "    ветка $b : по patch-id влита целиком - слияние не нужно"; continue }

        $mt = G $Repo @('merge-tree', '--write-tree', "refs/heads/$Main", "refs/heads/$b")
        if ($mt[0] -eq 129 -or $mt[1] -match 'unknown option|usage:') {
            $base = (G $Repo @('merge-base', "refs/heads/$Main", "refs/heads/$b"))[1]
            $mt = G $Repo @('merge-tree', $base, "refs/heads/$Main", "refs/heads/$b")
            $conflict = ($mt[1] -match [regex]::Escape('<<<<<<<'))
        } else {
            $conflict = $mt[0] -ne 0
        }
        if ($conflict) {
            Write-Output "    ветка $b : КОНФЛИКТ - не сливаем"
            foreach ($ln in (($mt[1] -split "`n") | Select-Object -First 12)) { Write-Output ('      ' + $ln) }
            continue
        }
        if (-not $Apply) { Write-Output "    ветка $b : чисто, к слиянию готово (не влитых коммитов: $($plus.Count))"; continue }

        # страховка: тег на кончик основной ветки перед первым слиянием
        $tag = "backup-$Main-pre-sync8-$TagStamp"
        if ((G $Repo @('rev-parse', '--verify', '-q', "refs/tags/$tag"))[0] -ne 0) {
            $null = G $Repo @('tag', $tag, "refs/heads/$Main")
        }
        $m = "RU: сведена ветка $b - рабочие патчи в $Main (sync8 $TagStamp)"
        $r = G $Repo @('merge', '--no-ff', '-m', $m, "refs/heads/$b")
        if ($r[0] -ne 0) {
            Write-Output "    ветка $b : СЛИЯНИЕ УПАЛО - откат"
            foreach ($ln in (($r[1] -split "`n") | Select-Object -First 15)) { Write-Output ('      ' + $ln) }
            $null = G $Repo @('merge', '--abort')
            continue
        }
        $newTip = (G $Repo @('rev-parse', '--short', "refs/heads/$Main"))[1]
        $r = G $Repo @('diff', '--numstat', 'HEAD^1', 'HEAD')
        $add = 0; $del = 0
        foreach ($ln in ($r[1] -split "`n")) {
            if ($ln -notmatch "`t") { continue }
            $c = $ln -split "`t"
            if ($c[0] -match '^\d+$') { $add += [int]$c[0] }
            if ($c[1] -match '^\d+$') { $del += [int]$c[1] }
        }
        Write-Output "    ветка $b : СЛИТА -> $Main = $newTip (+$add/-$del)"
    }

    # 2) после слияний повторно проверить patch-id (в Apply) и напечатать остаток; ветку, у которой
    # остаток 0 и нет worktree, убираем - её содержимое уже в основной
    if ($Apply) {
        foreach ($b in $MergeList) {
            $exists = (G $Repo @('rev-parse', '--verify', '-q', "refs/heads/$b"))[0] -eq 0
            if (-not $exists) { continue }
            $r = G $Repo @('cherry', '-v', $Main, "refs/heads/$b")
            $plus = @(($r[1] -split "`n") | Where-Object { $_ -match '^\+ ' })
            Write-Output "    остаток $b : невлитых по patch-id $($plus.Count)"
            if (-not $plus.Count -and -not $held.ContainsKey($b)) {
                $tip = (G $Repo @('rev-parse', '--short', "refs/heads/$b"))[1]
                $r = G $Repo @('branch', '-D', $b)
                if ($r[0] -eq 0) { Write-Output "    ветка $b : влита и УДАЛЕНА ($tip)" }
            }
        }
    }

    # 3) удаление лишних веток
    foreach ($b in $DropList) {
        $exists = ((G $Repo @('branch', '--list', $b))[1]).Trim() -ne ''
        if (-not $exists) { Write-Output "    удаление $b : ветки нет"; continue }
        if ($held.ContainsKey($b)) {
            $p = $held[$b]
            $sz = if (Test-Path $p) { [math]::Round(((Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) / 1MB, 1) } else { 0 }
            Write-Output "    удаление $b : ДЕРЖИТ WORKTREE $p ($sz МиБ) - оставлено, каталог сносится отдельным подтверждением"
            continue
        }
        $tip = (G $Repo @('rev-parse', '--short', "refs/heads/$b"))[1]
        if (-not $Apply) { Write-Output "    удаление $b : к удалению ($tip), сухой прогон"; continue }
        $r = G $Repo @('branch', '-D', $b)
        if ($r[0] -eq 0) { Write-Output "    удаление $b : УДАЛЕНА ($tip)" }
        else { Write-Output "    удаление $b : ОТКАЗ - $($r[1])" }
    }
}

Write-Output ("=== sync8  режим: " + $(if ($Apply) { 'ПРИМЕНЕНИЕ (локальные коммиты, push нет)' } else { 'СУХОЙ ПРОГОН' }))
SweepTree 'engine' $EngineRepo 'main' $EngineMerge $EngineReview $EngineDrop
# master в llama.cpp checked out в linked worktree llama-master: merge в основном дереве ушёл бы
# в bench-3060ti, поэтому работаем из того worktree, где HEAD и есть master.
SweepTree 'llama'  $LlamaMaster 'master' $LlamaMerge @() $LlamaDrop

Sec 'Итог по деревьям'
foreach ($pair in @(@('engine', $EngineRepo, 'main'), @('llama', $LlamaRepo, 'master'), @('llama-master worktree', $LlamaMaster, 'master'))) {
    $lbl = $pair[0]; $rp = $pair[1]; $mb = $pair[2]
    if (-not (Test-Path (Join-Path $rp '.git'))) { continue }
    $r = G $rp @('log', '-1', '--format=%h %ci %s', "refs/heads/$mb")
    Write-Output ("    $lbl $mb = " + $r[1])
    $r = G $rp @('status', '--porcelain')
    $d = @(($r[1] -split "`n") | Where-Object { $_.Trim() })
    Write-Output ("      грязных записей: " + $d.Count)
}
Write-Output ''
Write-Output '=== КОНЕЦ sync8 ==='
