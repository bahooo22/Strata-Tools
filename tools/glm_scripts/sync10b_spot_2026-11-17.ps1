# sync10b: разбор четырёх спорных пунктов по фактическому коду HEAD.
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Llama  = 'C:\Projects\Strata-3060Ti\llama-master'
)

function G([string]$Repo, [string[]]$A) {
    $o = & git -C $Repo @A 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}
function H([string]$T) { Write-Output ""; Write-Output "--- $T ---" }

H '1. q4k-down-experts: что реально меняет ветка'
$rc, $s = G $Engine @('log','--format=%h | %ad | %s','--date=format:%d.%m %H:%M','main..origin/q4k-down-experts-upstream')
Write-Output "  rc=$rc коммиты вне main: $s"
$rc, $n = G $Engine @('diff','--numstat','main...origin/q4k-down-experts-upstream')
Write-Output "  rc=$rc numstat базы: " + ($n -split "`n" | Select-Object -First 12 | ForEach-Object { "    $_" })
$rc, $d = G $Engine @('diff','main...origin/q4k-down-experts-upstream','--','*.cu','*.cuh','*.cpp','*.h')
$added = @($d -split "`n" | Where-Object { $_ -match '^\+[^+]' } | Select-Object -First 25)
Write-Output "  добавленные строки кода (первые 25):"; $added | ForEach-Object { "    $_" }

H '2. h2d hooks в llama master: механизм по факту'
foreach ($pat in @('cudaStreamWaitEvent','upload_stream','GGML_CUDA_UPLOAD_STREAM','cudaEventQuery')) {
    $rc, $r = G $Llama @('grep','-I','-n',$pat,'master','--','*.cu','*.cuh','*.cpp','*.h','*.hpp')
    $cnt = @($r -split "`n" | Where-Object { $_.Trim() -ne '' -and $_ -notmatch 'fatal' }).Count
    Write-Output "  rc=$rc '$pat' -> $cnt ; первое: $(($r -split "`n" | Where-Object { $_ -match 'master:' } | Select-Object -First 1))"
}
$rc, $m = G $Llama @('log','--format=%h | %ad | %s','--date=format:%d.%m %H:%M','master','--grep=h2d','-i','--all-match')
Write-Output "  rc=$rc коммиты master с 'h2d': $m"
$rc, $f = G $Llama @('log','--format=%h | %ad | %s','--date=format:%d.%m %H:%M','pr-h2d-event-lifetime','-3')
Write-Output "  rc=$rc вершина pr-h2d-event-lifetime: $f"

H '3. FA: есть ли q36_fa.cuh в main и чем отличается от pr-fa-mma'
$rc, $b = G $Engine @('ls-tree','-l','main','--','src/qwen35')
Write-Output "  rc=$rc src/qwen35 в main:"; ($b -split "`n") | ForEach-Object { "    $_" }
$rc, $n2 = G $Engine @('diff','--numstat','main','pr-fa-mma','--','src/qwen35')
Write-Output "  rc=$rc numstat main..pr-fa-mma по src/qwen35: $n2"

H '4. super-chunk: чем отличается q36_engine.cu main от pr-super-chunk'
$rc, $n3 = G $Engine @('diff','--numstat','main','pr-super-chunk','--','src/qwen35')
Write-Output "  rc=$rc numstat main..pr-super-chunk по src/qwen35: $n3"
$rc, $n4 = G $Engine @('diff','--numstat','main','pr-super-chunk')
Write-Output "  rc=$rc numstat main..pr-super-chunk всё: " + (($n4 -split "`n" | Select-Object -First 15) -join ' ;; ')

H '5. super-chunk в КОДЕ main (только src/)'
foreach ($pat in @('SUPER_CHUNK','super_chunk','superChunk','super-chunk','xsuper')) {
    $r = G $Engine @('grep','-I','-n',$pat,'main','--','src')
    $hits = @($r[1] -split "`n" | Where-Object { $_ -match '^main:' })
    Write-Output "  rc=$($r[0]) '$pat' -> $($hits.Count) ; первые: $(($hits | Select-Object -First 2 | ForEach-Object { $_.Substring(0, [Math]::Min(150, $_.Length)) }) -join ' ;; ')"
}
$rc, $lay = G $Engine @('ls-tree','-r','--name-only','main','--','src/qwen35')
Write-Output "  rc=$rc src/qwen35 в main:"; ($lay -split "`n" | Where-Object { $_.Trim() -ne '' }) | ForEach-Object { "    $_" }
$rc, $cb = G $Engine @('log','--format=%h | %ad | %s','--date=format:%d.%m %H:%M','main','--grep=super','-i','-6')
Write-Output "  rc=$rc коммиты main с 'super': $cb"

