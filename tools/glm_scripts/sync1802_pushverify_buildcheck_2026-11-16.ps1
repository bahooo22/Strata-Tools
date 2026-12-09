#Requires -Version 7.0
<#
.SYNOPSIS
    Приёмка пуша правки гейта (83ab1c4a3) + контроль живости сборки kit502 вторым циклом.

.DESCRIPTION
    Два независимых блока: (1) голова origin/main сверяется с локальной через ls-remote, без доверия
    тексту выталкивания; (2) считаются компиляторы в системе и наличие семи обязательных бинарников
    в каталогах sync1636-*. Ничего не собирает, не удаляет, железо не трогает.
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

Write-Host '=== 1. приёмка пуша engine main -> origin (fork) ==='
$local = (git -C 'C:\Projects\Strata-3060Ti\engine' rev-parse HEAD).Trim()
$remote = (git -C 'C:\Projects\Strata-3060Ti\engine' ls-remote origin refs/heads/main) -split "`t" | Select-Object -First 1
$remote = ($remote -join '').Trim()
Write-Host "  локальная HEAD : $local"
Write-Host "  origin/main    : $remote"
if ($local -eq $remote) { Write-Host '  СОВПАДАЮТ (полный хеш)' } else { Write-Host '  РАСХОЖДЕНИЕ' }

Write-Host ''
Write-Host '=== 2. живость сборки kit502 (второй цикл, каталоги sync1636) ==='
$procs = @(Get-Process -Name 'nvcc','cicc','cl','link','ninja','cmake','ptxas','cudafe_both','gcc' -ErrorAction SilentlyContinue)
$byName = $procs | Group-Object -Property ProcessName | Sort-Object -Property Name | ForEach-Object { "$($_.Name)=$($_.Count)" }
Write-Host ("  компиляторы/сборщики: {0}" -f $(if ($byName) { $byName -join ' ' } else { 'нет ни одного' }))
$pwsh = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe'" | Where-Object { $_.CommandLine -match 'kit502_local_full_build' })
Write-Host ("  процессов kit502: {0}" -f $pwsh.Count)
foreach ($p in $pwsh) { Write-Host ("    pid {0}, старт {1}" -f $p.ProcessId, $p.CreationDate) }

$files = @(
    'F:\tmp\sync1636-build-strata\strata-q36.exe',
    'F:\tmp\sync1636-build-strata\strata.exe',
    'F:\tmp\sync1636-build-strata\strata_kq.dll',
    'F:\tmp\sync1636-build-llama\tools\server\llama-server.exe',
    'F:\tmp\sync1636-build-llama\bin\llama-server.exe',
    'F:\tmp\sync1636-build-llama\ggml\src\llama-server-impl.dll',
    'F:\tmp\sync1636-build-llama\ggml\cuda\ggml-cuda.dll',
    'F:\tmp\sync1636-build-llama\ggml\base\ggml-base.dll',
    'F:\tmp\sync1636-build-llama\src\llama.dll',
    'F:\tmp\sync1636-dist\gpu-infer-kit\strata-q36.exe',
    'F:\tmp\sync1636-dist\gpu-infer-kit\llama-server.exe'
)
foreach ($f in $files) {
    if (Test-Path -LiteralPath $f) {
        $i = Get-Item -LiteralPath $f
        Write-Host ("  есть   {0,12:N0} Б  {1:HH:mm:ss}  {2}" -f $i.Length, $i.LastWriteTime, $f)
    } else {
        Write-Host ("  ещё нет                  {0}" -f $f)
    }
}

Write-Host ''
Write-Host '=== 3. журнал kit502 (хвост) ==='
$log = Get-ChildItem -LiteralPath 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session' -Filter 'kit502-local-build.log' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -eq $log) { Write-Host '  журнала в Store нет' }
else {
    Write-Host ("  {0}  {1:N0} Б  изменён {2:HH:mm:ss}" -f $log.Name, $log.Length, $log.LastWriteTime)
    Get-Content -LiteralPath $log.FullName -Tail 12 | ForEach-Object { Write-Host "    | $_" }
}
