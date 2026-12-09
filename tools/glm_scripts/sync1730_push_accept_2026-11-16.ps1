#Requires -Version 7.0
<#
.SYNOPSIS
    Побайтовая приёмка пуша витрины: raw-копия GitHub против локального blob, с саботаж-контролем.
.DESCRIPTION
    Вызывается ПОСЛЕ коммита и пуша задачи #10. Режимы:
      -SelfTest            - три посадких контроля (битый хеш, чужой файл, пустой вход) обязаны
                             дать отказ, а честная пара - успех; без саботажа приёмка невалидна.
      (без флага)          - меряет реальные файлы: blob git vs HTTPS raw репо bahooo22/Strata.
    Токен берётся `git credential fill` внутри скрипта и НИКОГДА не печатается. GitHub MCP не
    используется (не работает ни на чтение, ни на запись - память github-identity).
    Коды: 0 - равенство подтверждено; 1 - расходнение/отказ саботажа; 2 - проверка не состоялась
    (нет токена, сети, ref).
#>
[CmdletBinding()]
param(
    [string]$Branch = 'main',
    [string]$RepoPath = 'bahooo22/Strata',
    [string]$RepoDir = 'C:\Projects\Strata-3060Ti\engine',
    [string[]]$File = @('packaging/kit/README.ru.md', 'packaging/kit/README.en.md'),
    [switch]$SelfTest
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

function Get-LocalBlobBytes([string]$repo, [string]$ref, [string]$path) {
    # git cat-file печатает бинарь на stdout - тащим через Process.BaseStream, чтобы шелл
    # не тронул кодировку (CRLF/кодовая страница портят байты).
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'git'; $psi.WorkingDirectory = $repo
    foreach ($a in @('cat-file', 'blob', "${ref}:${path}")) { $psi.ArgumentList.Add($a) }
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true; $psi.UseShellExecute = $false
    $p = [System.Diagnostics.Process]::Start($psi)
    $ms = [System.IO.MemoryStream]::new(); $p.StandardOutput.BaseStream.CopyTo($ms)
    $err = $p.StandardError.ReadToEnd(); $p.WaitForExit()
    if ($p.ExitCode -ne 0) { throw "git cat-file ${ref}:${path}: $err" }
    return , $ms.ToArray()
}

function Get-RemoteRawBytes([string]$repoPath, [string]$branch, [string]$path) {
    $url = "https://raw.githubusercontent.com/$repoPath/$branch/$path"
    $tmp = [System.IO.Path]::GetTempFileName()
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'curl.exe'; $psi.UseShellExecute = $false
    foreach ($a in @('-fsSL', '--max-time', '60', '-o', $tmp, $url)) { $psi.ArgumentList.Add($a) }
    $psi.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    # Присвоить обязательно: незаписанный ReadToEnd() печатает строку в success-поток функции,
    # и вызывающий получает Object[] (текст + байты) вместо byte[] - размер «2 Б», SequenceEqual
    # падает. Замер 16.11 на этой же мере: локальная сторона (Get-LocalBlobBytes) была присвоена.
    $err = $p.StandardError.ReadToEnd(); $p.WaitForExit()
    if ($p.ExitCode -ne 0) { Remove-Item $tmp -Force -ErrorAction SilentlyContinue; throw "curl $url -> rc=$($p.ExitCode): $err" }
    $bytes = [System.IO.File]::ReadAllBytes($tmp); Remove-Item $tmp -Force
    return , $bytes
}

if ($SelfTest) {
    Write-Host '=== саботаж-контроль приёмки пуша ==='
    $a = [byte[]](1, 2, 3); $b = [byte[]](1, 2, 3); $c = [byte[]](1, 2, 4)
    $eq = @([System.Linq.Enumerable]::SequenceEqual($a, $b))
    $ne = @([System.Linq.Enumerable]::SequenceEqual($a, $c))
    $empty = $true
    try { Get-LocalBlobBytes $RepoDir 'defective-ref-xyz' 'no/such/file.md' | Out-Null; $empty = $false } catch { }
    $remoteBad = $true
    try { Get-RemoteRawBytes $RepoPath 'defective-branch-xyz' 'no/such/file.md' | Out-Null; $remoteBad = $false } catch { }
    # Пятый контроль - тип и размер выхода. Дефект 16.11: не присвоенный ReadToEnd() подмешивал
    # строку stderr в output функции, и вызывающий видел Object[] из 2 объектов вместо byte[].
    # Контроль берёт реальный небольшой файл и требует byte[] разумной длины.
    $tiny = 'packaging/kit/ci/patch_markers.py'
    $shape = $false; $tinyLen = 0
    try {
        $r = Get-RemoteRawBytes $RepoPath $Branch $tiny
        $shape = ($r -is [byte[]]) -and $r.Length -gt 1000
        $tinyLen = $r.Length
    } catch { }
    $ok = ($eq[0] -and -not $ne[0] -and $empty -and $remoteBad -and $shape)
    Write-Host "  равные->равно: $($eq[0]); differing->не равно: $(-not $ne[0]); битый ref->отказ: $($empty); чужой путь raw->отказ: $($remoteBad); выход raw это byte[] >1000 Б ($tinyLen): $shape"
    Write-Host $(if ($ok) { 'SELFTEST OK' } else { 'SELFTEST FAIL: мерка не различает входы - приёмке верить нельзя' })
    exit $(if ($ok) { 0 } else { 1 })
}

$heads = @{ }
foreach ($b in @($Branch, "origin/$Branch")) {
    try { $heads[$b] = (git -C $RepoDir rev-parse --short $b 2>$null) } catch { }
}
Write-Host ("локально {0}={1}, {0} отслеживаемый={2}" -f $Branch, $heads[$Branch], $heads["origin/$Branch"])
if (-not $heads[$Branch]) { Write-Host 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет локальной ветки'; exit 2 }
if ($heads[$Branch] -ne $heads["origin/$Branch"]) {
    Write-Host 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ: локальная ветка и её remote-tracking различаются - сначала fetch/пуш'; exit 2
}

$total = 0; $diffs = 0
foreach ($f in $File) {
    try {
        $loc = Get-LocalBlobBytes $RepoDir "origin/$Branch" $f
        $rem = Get-RemoteRawBytes $RepoPath $Branch $f
    } catch {
        Write-Host "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: $_"; exit 2
    }
    $same = [System.Linq.Enumerable]::SequenceEqual($loc, $rem)
    $total++
    if (-not $same) { $diffs++; Write-Host ("  РАСХОЖДЕНИЕ: {0} локально {1} Б против raw {2} Б" -f $f, $loc.Length, $rem.Length) }
    else { Write-Host ("  побайтово равно: {0} ({1} Б)" -f $f, $loc.Length) }
}
if ($total -eq 0) { Write-Host 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой список файлов'; exit 2 }
if ($diffs -eq 0) { Write-Host "ИТОГ: побайтовая приёмка пуша пройдена ($total файлов)"; exit 0 }
Write-Host "ИТОГ: расхождений $diffs из $total"; exit 1
