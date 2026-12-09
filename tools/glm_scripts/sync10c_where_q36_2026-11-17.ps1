# sync10c: где в main живёт q36-ядро, был ли в его истории super-chunk, и что именно
# отсутствует относительно pr-super-chunk. Только чтение.
param([string] $Engine = 'C:\Projects\Strata-3060Ti\engine')

function G([string[]]$A) {
    $o = & git -C $Engine @A 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}
function H([string]$T) { Write-Output ""; Write-Output "=== $T ===" }

H '0. состояние рабочего дерева'
$r = G @('symbolic-ref','--short','HEAD'); Write-Output "  HEAD = $($r[1]) (rc=$($r[0]))"
$r = G @('status','--porcelain'); $dirty = @($r[1] -split "`n" | Where-Object { $_.Trim() -ne '' })
Write-Output "  rc=$($r[0]) грязных записей: $($dirty.Count)"
$dirty | Select-Object -First 10 | ForEach-Object { "    $_" }

H '1. где в main лежит q36/CUDA-ядро'
$r = G @('ls-tree','-r','--name-only','main')
$files = @($r[1] -split "`n" | Where-Object { $_.Trim() -ne '' })
Write-Output "  rc=$($r[0]) файлов в main: $($files.Count)"
Write-Output "  топ-уровень: $((@($files | ForEach-Object { ($_ -split '/')[0] } | Sort-Object -Unique)) -join ', ')"
$q = @($files | Where-Object { $_ -match 'q36|qwen35|\.cu$|\.cuh$' })
Write-Output "  файлы q36/cu в main: $($q.Count)"; $q | Select-Object -First 25 | ForEach-Object { "    $_" }

H '2. q36_engine.cu: в каких ref существует'
foreach ($ref in @('main','pr-super-chunk','pr-fa-mma','origin/main')) {
    $r = G @('ls-tree','-r','--name-only',$ref)
    $has = @(($r[1] -split "`n") | Where-Object { $_ -match 'q36_engine|q36_fa' })
    Write-Output "  rc=$($r[0]) $ref -> $($has -join ' , ')"
}

H '3. super-chunk в ИСТОРИИ main (по содержимому)'
foreach ($pat in @('SUPER_CHUNK','super_chunk','superchunk')) {
    $r = G @('log','--format=%h | %ad | %s','--date=format:%d.%m','-S',$pat,'main')
    $n = @($r[1] -split "`n" | Where-Object { $_.Trim() -ne '' })
    Write-Output "  rc=$($r[0]) -S'$pat' в main -> $($n.Count): $(($n | Select-Object -First 3) -join ' ;; ')"
}
$r = G @('log','--format=%h | %ad | %s','--date=format:%d.%m','--all','-S','SUPER_CHUNK')
$n = @($r[1] -split "`n" | Where-Object { $_.Trim() -ne '' })
Write-Output "  rc=$($r[0]) -S'SUPER_CHUNK' по всем ref -> $($n.Count):"
$n | Select-Object -First 8 | ForEach-Object { "    $_" }

H '4. что именно отсутствует: diff main -> pr-super-chunk (код)'
$r = G @('diff','main','pr-super-chunk','--','src')
$dl = @($r[1] -split "`n" | Where-Object { $_.Trim() -ne '' })
Write-Output "  rc=$($r[0]) строк диффа по src: $($dl.Count)"
$dl | Select-Object -First 45 | ForEach-Object { "    " + $_.Substring(0, [Math]::Min(140, $_.Length)) }

H '5. где вершины веток относительно main'
foreach ($b in @('pr-super-chunk','pr-fa-mma')) {
    $r = G @('merge-base','main',$b); $mb = $r[1]
    $c = G @('rev-list','--count',"${mb}..$b"); $a = G @('rev-list','--count',"$mb..main")
    $t = G @('log','-1','--format=%ad','--date=format:%d.%m %H:%M',$b)
    Write-Output "  $b : merge-base $($mb.Substring(0,[Math]::Min(9,$mb.Length))) | в ветке с базы: $($c[1]) | в main с базы: $($a[1]) | голова ветки $($t[1])"
}
