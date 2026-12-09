# sync10e: добить два вопроса - (1) h2d-хук b31620e42 в master, (2) что уже собрано и свежо ли,
# и (3) свободен ли стенд под компиляцию.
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

Sec '1. коммит h2d: что трогал и по каким env'
foreach ($sha in @('b31620e42','f68a2d337')) {
    $r = RunGit $Llama @('show','--numstat','--format=%h | %ad | %s','--date=format:%d.%m %H:%M',$sha)
    Write-Output "  [$sha]"
    (Lines $r[1]) | Select-Object -First 12 | ForEach-Object { "      $_" }
}
$r = RunGit $Llama @('show','b31620e42','--format=')
$envs = @((Lines $r[1]) | Where-Object { $_ -match '^\+.*getenv' } | ForEach-Object { $_.Trim() } | Select-Object -Unique)
Write-Output "  rc=$($r[0]) env-строки, добавленные коммитом: $($envs.Count)"
$envs | ForEach-Object { "      $_".Substring(0, [Math]::Min(150, ("      $_").Length)) }
foreach ($nm in @($envs | ForEach-Object { if ($_ -match '"([A-Z0-9_]{4,})"') { $matches[1] } } | Sort-Object -Unique)) {
    $r2 = RunGit $Llama @('grep','-I','-n',$nm,'master','--','src','ggml')
    Write-Output "  в master '$nm' -> rc=$($r2[0]) : $((Lines $r2[1]).Count) совпадений; $(Lines $r2[1] | Select-Object -First 1)"
}

Sec '2. собранные артефакты: exe и dll против времени HEAD-коммита'
foreach ($p in @(@('engine',$Engine), @('llama',$Llama))) {
    $name = $p[0]; $repo = $p[1]
    $r = RunGit $repo @('log','-1','--format=%H | %ad | %s','--date=iso-strict',$('main','master')[[int]($name -eq 'llama')])
    Write-Output "  [$name] HEAD-коммит: $($r[1])"
    $r2 = RunGit $repo @('rev-parse','--git-common-dir')
    $wt = (Get-Item $repo).FullName
    $exe = @(Get-ChildItem -Path $wt -Recurse -Include 'strata-q36.exe','llama-cli.exe','llama-bench.exe','llama-server.exe','libggml-cuda.so','ggml-cuda.dll' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 6)
    foreach ($e in $exe) { Write-Output ("      {0,12} Б  {1}  {2}" -f $e.Length, $e.LastWriteTime.ToString('dd.MM HH:mm'), $e.FullName.Substring([Math]::Max(0, $e.FullName.Length - 70))) }
    if ($exe.Count -eq 0) { Write-Output "      ни одного exe/dll не найдено в дереве" }
}

Sec '3. занятость стенда перед компиляцией'
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessName -match 'strata|llama|nvidia|python|cmake|ninja|cl\.exe|MSBuild|link' })
foreach ($g in ($procs | Group-Object ProcessName | Sort-Object Name)) {
    Write-Output ("      {0,-18} x{1,-3} RAM {2,7:N0} МБ" -f $g.Name, $g.Count, (($g.Group | Measure-Object WorkingSet64 -Sum).Sum / 1MB))
}
if ($procs.Count -eq 0) { Write-Output "      подходящих процессов нет" }
$r = RunGit $Engine @('status','--porcelain')
Write-Output "  engine грязных записей: $((Lines $r[1]).Count)"
$r = RunGit $Llama @('status','--porcelain')
Write-Output "  llama грязных записей: $((Lines $r[1]).Count)"
$r = RunGit $Llama @('symbolic-ref','--short','HEAD')
Write-Output "  llama HEAD = $($r[1])"
$free = @(Get-PSDrive -Name C,D,F -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name): free $([math]::Round($_.Free/1GB,1)) ГиБ" })
Write-Output "  диски: $($free -join ' | ')"
