# sync11: ветка kit-all-sync как цель сборки - отличие от master, наличие моих патчей,
# маркеры кода и штатные носители сборки в обоих деревьях.
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Llama  = 'C:\Projects\Strata-3060Ti\llama-master'
)

function RunGit([string]$Repo, [string[]]$A) {
    $o = & git -C $Repo @A 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}
function Sec([string]$T) { Write-Output ""; Write-Output "###### $T ######" }
function Lines([string]$S) { @($S -split "`n" | Where-Object { $_.Trim() -ne '' }) }

Sec '1. kit-all-sync против master'
foreach ($x in @('master','kit-all-sync')) {
    $r = RunGit $Llama @('log','-1','--format=%h | %an | %ad | %s','--date=format:%d.%m %H:%M',$x)
    Write-Output "  голова $x : $($r[1])"
}
$r = RunGit $Llama @('rev-list','--left-right','--count','master...kit-all-sync')
Write-Output "  rc=$($r[0]) master<>kit-all-sync (только master / только ветка): $($r[1])"
$r = RunGit $Llama @('merge-base','master','kit-all-sync')
$mb = $r[1]; $r = RunGit $Llama @('log','-1','--format=%h | %ad | %s','--date=format:%d.%m',$mb)
Write-Output "  merge-base: $($r[1])"

Sec '2. мои коммиты вне kit-all-sync (patch-id)'
$all = RunGit $Llama @('log','--all','--no-merges','-i','--author=bahoo','--format=%H%x09%ad%x09%s','--date=format:%d.%m')
$missCnt = 0; $pidCnt = 0; $ancCnt = 0
foreach ($ln in (Lines $all[1])) {
    $p = $ln.Split("`t")
    $sha = $p[0]; $short = $sha.Substring(0,9)
    $a = RunGit $Llama @('merge-base','--is-ancestor',$sha,'kit-all-sync')
    if ($a[0] -eq 0) { $ancCnt++; continue }
    $c = RunGit $Llama @('cherry','kit-all-sync',$sha,($sha + '^'))
    if ($c[0] -eq 0 -and (Lines $c[1]).Count -eq 0) { $pidCnt++; Write-Output "  patch-id $short | $($p[1]) | $($p[2])"; continue }
    $missCnt++
    $num = RunGit $Llama @('show','--numstat','--format=',$sha)
    $codeHits = @(Lines $num[1] | Where-Object { $_ -match '\.(cu|cuh|cpp|cc|c|h|hpp|py|cmake|mjs|js|ts)\t' })
    $kind = if ($codeHits.Count -gt 0) { 'КОД' } else { 'docs' }
    $refs = RunGit $Llama @('branch','--all','--contains',$sha)
    $rl = Lines $refs[1] | ForEach-Object { $_.Trim().TrimStart('*',' ') }
    Write-Output "  НЕТ($kind) $short | $($p[1]) | $($p[2]) | ref: $(($rl | Select-Object -First 3) -join ', ')"
}
Write-Output "  итого против kit-all-sync: ancestor $ancCnt, patch-id $pidCnt, НЕТ $missCnt"

Sec '3. маркеры кода в kit-all-sync'
foreach ($pat in @('GGML_CUDA_GRAPH_NODES','GGML_CUDA_UPLOAD_STREAM','ggml_cuda_upload_stream_enabled','cudaStreamWaitEvent','trace_bytes','device_room')) {
    $r = RunGit $Llama @('grep','-I','-n',$pat,'kit-all-sync','--','src','ggml','scripts','docs')
    $l = Lines $r[1]
    Write-Output "  rc=$($r[0]) '$pat' -> $($l.Count) ; $(($l | Select-Object -First 1) -replace '^.{0,0}','')"
    if ($l.Count -gt 1) { Write-Output "        + $($l[1].Substring(0, [Math]::Min(140, $l[1].Length)))" }
}

Sec '4. штатные носители сборки'
$r = RunGit $Llama @('ls-tree','-r','--name-only','kit-all-sync')
$buildL = Lines $r[1] | Where-Object { $_ -match '(^|/)(build|cmake|configure)' -and $_ -match '\.(bat|ps1|sh|yml|json)$' }
Write-Output "  llama kit-all-sync, файлов всего $((Lines $r[1]).Count); кандидатов на сборку $($buildL.Count):"
$buildL | Select-Object -First 18 | ForEach-Object { "      $_" }
$r = RunGit $Engine @('ls-tree','-r','--name-only','main')
$buildE = Lines $r[1] | Where-Object { $_ -match '\.bat$' -or $_ -match 'packaging/kit/ci/' -or $_ -match '^\.github/workflows/kit' }
Write-Output "  engine main: .bat и kit-носители ($($buildE.Count)):"
$buildE | Select-Object -First 22 | ForEach-Object { "      $_" }

Sec '5. что говорит kit-build.yml о ноге llama'
$r = RunGit $Engine @('show','main:.github/workflows/kit-build.yml')
$l = Lines $r[1]
Write-Output "  rc=$($r[0]) строк: $($l.Count)"
$l | Where-Object { $_ -match 'llama|LLAMA|cmake|--build|git clone|repository|ref' } | Select-Object -First 30 | ForEach-Object { "      $($_.Trim())" }
