# sync10: все мои патчи (автор BaHooo) против HEAD main (engine) и HEAD master (llama).
# Признак присутствия: 1) ancestor, 2) patch-id через git cherry HEAD C C^ ('-' = есть).
# Для отсутствующих: какие ref содержат + затронут ли код (не docs).
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Llama  = 'C:\Projects\Strata-3060Ti\llama-master',
    [string] $Out    = 'E:\tmp\sync10.out'
)

$Code = @('\.cu$','\.cuh$','\.cpp$','\.cc$','\.c$','\.h$','\.hpp$','\.py$','\.cmake$','\.mjs$','\.js$','\.ts$')

function G([string]$Repo, [string[]]$A) {
    $o = & git -C $Repo @A 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}

function Sweep([string]$Name, [string]$Repo, [string]$Head) {
    Write-Output ""
    Write-Output "=== $Name : HEAD $Head ==="
    $shallow = (G $Repo @('rev-parse','--is-shallow-repository'))[1].Trim()
    $rcH, $headSha = G $Repo @('rev-parse',$Head)
    if ($rcH -ne 0) { Write-Output "  HEAD '$Head' не разрешён: $headSha"; return }
    Write-Output "  HEAD = $($headSha.Substring(0,9))  shallow = $shallow"

    $rcL, $raw = G $Repo @('log','--all','--no-merges','-i','--author=bahoo',
        '--format=%H%x09%ad%x09%s','--date=format:%d.%m %H:%M')
    if ($rcL -ne 0) { Write-Output "  список коммитов не снят: $raw"; return }
    $lines = @($raw -split "`n" | Where-Object { $_.Trim() -ne '' })
    Write-Output "  моих коммитов во всех ref: $($lines.Count)"

    $inAnc = New-Object System.Collections.Generic.List[string]
    $inPid = New-Object System.Collections.Generic.List[string]
    $miss  = New-Object System.Collections.Generic.List[string]
    foreach ($ln in $lines) {
        $p = $ln.Split("`t")
        $sha = $p[0]; $short = $sha.Substring(0,9); $when = $p[1]; $subj = $p[2]
        $rcA, $nullA = G $Repo @('merge-base','--is-ancestor',$sha,$Head)
        if ($rcA -eq 0) { $inAnc.Add("  ANCESTOR $short | $when | $subj"); continue }
        $rcC, $c = G $Repo @('cherry',$Head,$sha,(($sha) + '^'))
        $t = ($c -split "`n" | Where-Object { $_.Trim() -ne '' })
        if ($rcC -eq 0 -and $t.Count -eq 0) { $inPid.Add("  patch-id $short | $when | $subj"); continue }
        $code = ''
        $rcN, $num = G $Repo @('show','--numstat','--format=',$sha)
        if ($rcN -eq 0) {
            $hits = @($num -split "`n" | Where-Object { $x = $_; ($Code | Where-Object { $x -match $_ }).Count -gt 0 })
            $code = if ($hits.Count -gt 0) { 'КОД' } else { 'docs' }
        } else { $code = '?' }
        $rcR, $refs = G $Repo @('branch','--all','--contains',$sha)
        $rl = @($refs -split "`n" | Where-Object { $_.Trim() -ne '' } | ForEach-Object { $_.Trim().TrimStart('*',' ') })
        $rls = if ($rl.Count -gt 3) { ($rl[0..2] -join ', ') + " +$($rl.Count - 3)" } else { $rl -join ', ' }
        $miss.Add("  НЕТ($code) $short | $when | $subj | ref: $rls")
    }
    Write-Output "  --- итого: ancestor $($inAnc.Count), patch-id $($inPid.Count), НЕТ $($miss.Count)"
    if ($inPid.Count -gt 0) { $inPid | ForEach-Object { Write-Output "$_" } }
    if ($miss.Count  -gt 0) { Write-Output "  --- отсутствующие в HEAD ---"; $miss | ForEach-Object { Write-Output "$_" } }
}

$log = New-Object System.Collections.Generic.List[string]
$log.Add("sync10: мои патчи против HEAD main/master (17.11.2026)")
$log.Add("engine = $Engine"); $log.Add("llama  = $Llama")
$src = { Sweep 'engine' $Engine 'main'; Sweep 'llama' $Llama 'master' }
& $src *>&1 | Tee-Object -Variable body | Out-Null
$body | ForEach-Object { $log.Add([string]$_) }
New-Item -ItemType Directory -Force -Path (Split-Path $Out) | Out-Null
$log -join "`r`n" | Set-Content -Path $Out -Encoding UTF8
Write-Output "записано: $Out ($((Get-Item $Out).Length) Б)"
