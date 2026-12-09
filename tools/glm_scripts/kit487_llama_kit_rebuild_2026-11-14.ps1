#Requires -Version 7.0
<#
.SYNOPSIS
    Пересборка llama из llama-kit (kit-all-sync) с патчами форка для portable-комплекта (#361).

.DESCRIPTION
    Просьба пользователя: собрать llama в portable с его патчем. kit483/486 доказали, что патчи
    (GGML_CUDA_GRAPH_NODES, GGML_CUDA_UPLOAD_STREAM, moe-cache) лежат в llama-kit HEAD 493b7973f,
    мерж чистый, а локальный exe комплекта собран с 9eea01094 и датирован 12.11 - то есть устарел.
    Вход сборки build_kit.ps1 прошёл -SelfTest 117/117. Скрипт в два режима:
      без -Run : ищет cmake/ninja (в PATH, venv проекта, VS, F:\CUDA), проверяет nvcc/cuobjdump,
                 печатает строки входа про venvBin и готовую команду сборки - ничего не собирает;
      с -Run   : запускает build_kit.ps1 -Engines llama тем же входом, что CI kit-release.yml
                 (Arch 86;89;120, PORTABLE по умолчанию), пишет лог и меряет время.
    Каталог сборки и вывода - на F: (73 ГБ свободно), потому что на C: осталось 13 ГБ, а CUDA
    multi-arch сборка объёмная. Пуша НЕТ, рабочее дерево не меняется.

    Коды возврата: 0 - режим снят/сборка прошла; 1 - сборка провалилась; 2 - вход не найден.
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$Cuda = 'F:\CUDA\cuda-13.3',
    [string]$Vs = 'f:\Program Files\Microsoft Visual Studio\18\Professional',
    [string]$Out = 'F:\tmp\kit487-dist',
    [string]$BuildDir = 'F:\tmp\kit487-build-llama',
    [string]$Arch = '86;89;120',
    [string]$WorkDir = 'E:\tmp\kit487',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session',
    [switch]$Run
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit487-build.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit487-build.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit487-build.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$bk = Join-Path $Stand 'engine\packaging\kit\ci\build_kit.ps1'
if (-not (Test-Path -LiteralPath $bk -PathType Leaf)) { Say "ОТКАЗ: нет $bk"; Save-Log; exit 2 }

Say '=== шаг 1: поиск cmake и ninja ==='
$cands = @()
foreach ($p in @('cmake', 'ninja')) {
    $g = Get-Command $p -ErrorAction SilentlyContinue
    if ($g) { $cands += @{ Tool = $p; Path = $g.Source; From = 'PATH' } }
}
$venvRoots = @((Join-Path $Stand 'engine\.venv\Scripts'), (Join-Path $Stand '.venv\Scripts'),
               'C:\Projects\Strata-3060Ti\engine\.venv\Scripts')
foreach ($v in $venvRoots) {
    foreach ($p in @('cmake.exe', 'ninja.exe')) {
        $f = Join-Path $v $p
        if (Test-Path -LiteralPath $f -PathType Leaf) { $cands += @{ Tool = $p; Path = $f; From = 'venv' } }
    }
}
foreach ($root in @('F:\CUDA', 'F:\tools', 'F:\cmake', 'F:\Program Files', 'C:\Program Files\CMake',
                    (Join-Path $Vs 'Common7\IDE\CommonExtensions\Microsoft\CMake'))) {
    if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
    foreach ($p in @('cmake.exe', 'ninja.exe')) {
        $found = @(Get-ChildItem -LiteralPath $root -Recurse -File -Filter $p -ErrorAction SilentlyContinue | Select-Object -First 2)
        foreach ($f in $found) { $cands += @{ Tool = $p; Path = $f.FullName; From = $root } }
    }
}
if ($cands.Count -eq 0) { Say '  cmake/ninja НЕ найдены ни в PATH, ни в venv, ни на F:' }
foreach ($c in $cands) { Say ("  {0,-10} {1}  ({2})" -f $c.Tool, $c.Path, $c.From) }
$cmake = @($cands | Where-Object { $_.Tool -like 'cmake*' } | Select-Object -First 1)
$ninja = @($cands | Where-Object { $_.Tool -like 'ninja*' } | Select-Object -First 1)

Say ''
Say '=== шаг 2: CUDA-тулчейн (полнота каждого кандидата) ==='
# cuobjdump нужен входу сборки для доказательства архитектур (cuobjdump --list-elf). Каталог
# называется cuda-13.3, но cublas внутри версии 13.5.1 - это замер, а не догадка: dll в комплекте
# и в тулчейне совпадают по размеру и версии, поэтому рассогласования cublas нет.
$cudaCands = @($Cuda, $env:CUDA_PATH, 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3') |
             Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique
$full = $null
$cuobjDir = $null
foreach ($c in $cudaCands) {
    Say ("  кандидат: {0}" -f $c)
    $have = @{}
    foreach ($rel in @('bin\nvcc.exe', 'bin\cuobjdump.exe', 'bin\cublas64_13.dll', 'bin\cublasLt64_13.dll')) {
        $p = Join-Path $c $rel
        $ok = Test-Path -LiteralPath $p -PathType Leaf
        $have[$rel] = $ok
        if ($ok) {
            $vi = (Get-Item -LiteralPath $p).VersionInfo
            Say ("      {0,-26} есть, {1} Б, версия={2}" -f $rel, (Get-Item -LiteralPath $p).Length, $vi.FileVersion)
        } else { Say ("      {0,-26} НЕТ" -f $rel) }
    }
    # -Cuda обязан нести nvcc и cublas (их кладут в комплект), а cuobjdump вход сборки ищет ещё и
    # в PATH (build_kit.ps1:868-870), поэтому его каталог достаточно добавить в PATH, не меняя тулчейн.
    if ($have['bin\nvcc.exe'] -and $have['bin\cublas64_13.dll'] -and -not $full) { $full = $c }
    if ($have['bin\cuobjdump.exe'] -and -not $cuobjDir) { $cuobjDir = $c }
}
if (-not $full) { Say 'ОТКАЗ: нет CUDA-каталога с nvcc и cublas - собирать нечем'; Save-Log; exit 2 }
$Cuda = $full
Say ("  -Cuda = {0} (nvcc + cublas)" -f $Cuda)
if ($cuobjDir) { Say ("  cuobjdump из {0} - будет добавлен в PATH" -f $cuobjDir) }
else { Say '  ВНИМАНИЕ: cuobjdump не найден ни в одном кандидате - доказательство архитектур упадёт (rc=2).' }
Say ("  CUDA_PATH={0}" -f $env:CUDA_PATH)

Say ''
Say '=== шаг 3: как вход сборки берёт cmake (venvBin) ==='
$hits = @(Select-String -LiteralPath $bk -Pattern 'venvBin|venv|cmake|ninja' -ErrorAction SilentlyContinue)
foreach ($h in @($hits | Where-Object { $_.LineNumber -gt 880 -and $_.LineNumber -lt 960 } | Select-Object -First 18)) {
    Say ("  :{0} {1}" -f $h.LineNumber, $h.Line.Trim())
}

Say ''
Say '=== шаг 4: место и каталоги ==='
foreach ($d in @(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Name -in 'C', 'F', 'G' })) {
    Say ("  {0}: свободно {1} ГБ" -f $d.Name, [math]::Round($d.Free / 1GB, 1))
}
Say ("  Out={0}" -f $Out)
Say ("  LlamaBuildDir={0}" -f $BuildDir)
$llamaSrc = Join-Path $Stand 'llama-kit'
$ggml = Join-Path $Stand 'llama-3cf'
Say ("  LlamaSrc={0} (HEAD должен быть 493b7973f)" -f $llamaSrc)
Say ("  GgmlDir={0} (пин CI 3cf03257f)" -f $ggml)
foreach ($p in @($llamaSrc, $ggml, $Cuda, $Vs)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "  ОТКАЗ: нет входа $p"; Save-Log; exit 2 }
}

$argv = @('-NoProfile', '-NonInteractive', '-File', $bk,
          '-StrataSrc', (Join-Path $Stand 'engine-kit-kitall'),
          '-LlamaSrc', $llamaSrc, '-GgmlDir', $ggml,
          '-Cuda', $Cuda, '-Vs', $Vs, '-Out', $Out, '-LlamaBuildDir', $BuildDir,
          '-Engines', 'llama', '-Arch', $Arch, '-SkipProbe')
Say ''
Say '=== команда сборки ==='
$pwshExe = (Get-Process -Id $PID).Path
Say ("  {0} {1}" -f $pwshExe, ($argv -join ' '))

if (-not $Run) {
    Say ''
    Say 'РЕЖИМ РАЗВЕДКИ: сборка НЕ запущена. Повтори с -Run, когда вход подтверждён.'
    if (-not $cmake) { Say 'ОТКАЗ: cmake не найден - сборка упала бы на configure'; Save-Log; exit 2 }
    Save-Log
    exit 0
}

if (-not $cmake) { Say 'ОТКАЗ: cmake не найден - собирать нечем'; Save-Log; exit 2 }
Say ''
Say '=== шаг 5: сборка llama (лог в файл, время меряется) ==='
$env:PATH = (Split-Path -Parent $cmake[0].Path) + ';' + (Join-Path $Cuda 'bin') + ';' + $env:PATH
if ($cuobjDir) { $env:PATH = (Join-Path $cuobjDir 'bin') + ';' + $env:PATH }
if ($ninja) { $env:PATH = (Split-Path -Parent $ninja[0].Path) + ';' + $env:PATH }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $pwshExe
foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
$psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
$psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
$p = [System.Diagnostics.Process]::Start($psi)
$oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
$buildLog = Join-Path $WorkDir 'build-kit-llama.out'
while (-not $p.HasExited) {
    Start-Sleep -Seconds 20
    Say ("  ... {0} с, сборка идёт" -f [int]$sw.Elapsed.TotalSeconds)
    if ($sw.Elapsed.TotalMinutes -gt 180) { try { $p.Kill() } catch { }; Say 'ОТКАЗ: сборка не завершилась за 180 мин'; break }
}
$p.WaitForExit()
$out = $oT.Result; $err = $eT.Result
Set-Content -LiteralPath $buildLog -Value ($out + "`r`n--- stderr ---`r`n" + $err) -Encoding UTF8
Say ("  rc={0}, время={1} мин, лог={2} ({3} Б)" -f $p.ExitCode, [math]::Round($sw.Elapsed.TotalMinutes, 1), $buildLog, (Get-Item -LiteralPath $buildLog).Length)
$lines = @($out -split "`r?`n" | Where-Object { $_ -ne '' })
Say ("  строк вывода: {0}" -f $lines.Count)
foreach ($l in @($lines | Select-Object -Last 30)) { Say ("    | {0}" -f $l.Trim()) }
$exe = Join-Path $BuildDir 'bin\llama-server.exe'
if (Test-Path -LiteralPath $exe -PathType Leaf) {
    Say ("  НОСИТЕЛЬ: {0} ({1} Б, {2})" -f $exe, (Get-Item -LiteralPath $exe).Length, (Get-Item -LiteralPath $exe).LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
    $vi = & (Join-Path $BuildDir 'bin\llama-server.exe') '--version' 2>&1
    foreach ($l in @($vi)) { Say ("    version| {0}" -f $l) }
} else { Say "  НОСИТЕЛЯ НЕТ: $exe" }
Save-Log
exit $(if ($p.ExitCode -eq 0) { 0 } else { 1 })
