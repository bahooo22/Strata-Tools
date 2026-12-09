$ErrorActionPreference='Continue'; $STAND='C:\Projects\Strata-3060Ti'
$LIST=@(
 @{r="$STAND\engine"; h='refs/heads/main'; c='d60a28359'; t='FA live anchors + FA_LOG'},
 @{r="$STAND\engine"; h='refs/heads/main'; c='6fcf8806c'; t='serve refused batch admissions'},
 @{r="$STAND\engine"; h='refs/heads/main'; c='973f4d5ad'; t='need/free MiB'},
 @{r="$STAND\engine"; h='refs/heads/main'; c='ee5431497'; t='WIP decode-optim'},
 @{r="$STAND\engine"; h='refs/heads/main'; c='6d0fdec13'; t='merge super-chunk docs'},
 @{r="$STAND\engine"; h='refs/heads/main'; c='0a0bbf674'; t='GDN вернуть RG=16'},
 @{r="$STAND\llama.cpp"; h='refs/heads/master'; c='e47ce32cb'; t='синк kit-all'},
 @{r="$STAND\llama.cpp"; h='refs/heads/master'; c='a19b86f65'; t='MoE H2D trace + histogram'})
foreach($x in $LIST){
  $raw=@(& git -C $x.r show -U0 --format= $x.c 2>&1)
  $add=@($raw | Where-Object { $_ -like '+*' -and $_ -notmatch '^\+\+\+' -and $_ -notmatch '^\+\+\s' } | ForEach-Object { $_.Substring(1).Trim() } | Where-Object { $_.Length -gt 25 })
  $miss=@()
  foreach($ln in $add){ if(-not @(& git -C $x.r grep -c -F -e $ln $x.h 2>&1 | Where-Object { $_ -match ':\d+$' }).Count){ $miss+=$ln } }
  $pct = if($add.Count){ [math]::Round(100.0*($add.Count-$miss.Count)/$add.Count,1) } else { 100.0 }
  Write-Output ("{0,-28} строк={1,3} нет в голове={2,3} покрытие={4}%" -f $x.t,$add.Count,$miss.Count,'',$pct)
  foreach($m in ($miss | Select-Object -First 4)){ Write-Output ("      нет: " + $m.Substring(0,[Math]::Min(110,$m.Length))) }
}
