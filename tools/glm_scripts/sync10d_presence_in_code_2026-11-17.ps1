# sync10d: присутствие super-chunk (и двух спорных правок) в КОДЕ main / master.
# Хелперы нарочно с длинными именами: H, C, D - алиасы PowerShell, они перекрывают функции.
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Llama  = 'C:\Projects\Strata-3060Ti\llama-master'
)

function RunGit([string]$Repo, [string[]]$A) {
    $o = & git -C $Repo @A 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}
function Sec([string]$T) { Write-Output ""; Write-Output "###### $T ######" }
function Code($lines, [int]$n) {
    $arr = @($lines -split "`n" | Where-Object { $_.Trim() -ne '' })
    return , @($arr.Count, ($arr | Select-Object -First $n))
}

Sec '1. super-chunk в коде main (src/include/cmake/apps/serve)'
foreach ($pat in @('SUPER_CHUNK','super_chunk','superChunk','layer_major','layerMajor','xsuper')) {
    $r = RunGit $Engine @('grep','-I','-n','-E',$pat,'main','--','src','include','cmake','apps','serve','tools')
    $c = Code $r[1] 4
    Write-Output "  rc=$($r[0]) '$pat' -> $($c[0]) совпадений"
    $c[1] | ForEach-Object { "      $_".Substring(0, [Math]::Min(165, ("      $_").Length)) }
}

Sec '2. для сравнения: тот же поиск в pr-super-chunk'
foreach ($pat in @('SUPER_CHUNK','super_chunk','layer_major')) {
    $r = RunGit $Engine @('grep','-I','-n','-E',$pat,'pr-super-chunk','--','src','include')
    $c = Code $r[1] 4
    Write-Output "  rc=$($r[0]) '$pat' -> $($c[0]) совпадений"
    $c[1] | ForEach-Object { "      $_".Substring(0, [Math]::Min(165, ("      $_").Length)) }
}

Sec '3. символы, которые добавляет 652e4dff1, и их наличие в main'
$r = RunGit $Engine @('show','652e4dff1','--format=','--','src/qwen35/q36_engine.cu')
$plus = @(($r[1] -split "`n") | Where-Object { $_ -match '^\+' -and $_ -notmatch '^\+\+\+' })
Write-Output "  rc=$($r[0]) добавленных строк в коммите: $($plus.Count)"
$names = @($plus | ForEach-Object {
    if ($_ -match '\b(STRATA_[A-Z0-9_]+)\b') { $matches[1] }
    if ($_ -match '\b(super[A-Za-z_]*|[a-z_]*super_chunk[a-z_]*)\b') { $matches[1] }
} | Sort-Object -Unique)
Write-Output "  имена из диффа: $($names -join ', ')"
foreach ($nm in $names) {
    $r2 = RunGit $Engine @('grep','-I','-c',$nm,'main','--','src')
    Write-Output "  в main src '$nm' -> rc=$($r2[0]) $($r2[1])"
}

Sec '4. q4k-down-experts: как правка выглядит в своей ветке'
$r = RunGit $Engine @('log','--format=%h | %ad | %s','--date=format:%d.%m','main..origin/q4k-down-experts-upstream')
$c = Code $r[1] 5
Write-Output "  rc=$($r[0]) коммитов вне main: $($c[0])"; $c[1] | ForEach-Object { "      $_" }
$r = RunGit $Engine @('diff','--numstat','main','origin/q4k-down-experts-upstream')
$c = Code $r[1] 8
Write-Output "  rc=$($r[0]) numstat main <-> ветка: $($c[0]) файлов, первые:"
$c[1] | ForEach-Object { "      $_" }
foreach ($pat in @('q4k_down','down_experts','DOWN_Q4','q4_k_down','down_q4')) {
    $r = RunGit $Engine @('grep','-I','-n','-E',$pat,'main','--','src','include')
    $c = Code $r[1] 3
    Write-Output "  rc=$($r[0]) в main '$pat' -> $($c[0])"; $c[1] | ForEach-Object { "      $_".Substring(0, [Math]::Min(150, ("      $_").Length)) }
}

Sec '5. llama master: h2d/граф/room по коду'
foreach ($pat in @('cudaStreamWaitEvent','upload_stream','GRAPH_NODES','device_room','trace_bytes')) {
    $r = RunGit $Llama @('grep','-I','-n',$pat,'master','--','src','ggml','docs','scripts')
    $c = Code $r[1] 2
    Write-Output "  rc=$($r[0]) '$pat' -> $($c[0])"; $c[1] | ForEach-Object { "      $_".Substring(0, [Math]::Min(150, ("      $_").Length)) }
}
