# Инкрементная досборка strata-ноги ВНУТРИ среды MSVC (голый cmake --build падает: nvcc не видит cl.exe).
param([switch]$Plain)
$ErrorActionPreference = 'Continue'
$build = 'C:\Projects\Strata-3060Ti\engine\build-kit-portable'
$cmake = 'C:\Projects\Strata-3060Ti\engine\.venv\Scripts\cmake.exe'
$vs = 'F:\Program Files\Microsoft Visual Studio\18\Professional'
$log = 'E:\tmp\knob5-build2.log'

if (-not $Plain) {
    $shell = Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll'
    Write-Output ("DevShell dll: {0} (существует: {1})" -f $shell, (Test-Path $shell))
    Import-Module $shell
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
}
$cl = (Get-Command cl.exe -ErrorAction SilentlyContinue)
Write-Output ("cl.exe: " + $(if ($cl) { $cl.Source } else { 'НЕ НАЙДЕН' }))

$t0 = Get-Date
& $cmake --build $build 2>&1 | Tee-Object -FilePath $log | Out-Null
$rc = $LASTEXITCODE
$dt = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
Write-Output "rc=$rc время_сборки_с=$dt"

Write-Output '== выходы =='
foreach ($f in 'strata-q36.exe', 'strata.exe', 'strata_kq.dll') {
    $hit = @(Get-ChildItem $build -Recurse -Filter $f -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1)
    if ($hit) { Write-Output ("  {0,-16} {1,12:N0} Б  {2}  {3}" -f $f, $hit.Length, $hit.LastWriteTime.ToString('HH:mm:ss'), $hit.FullName) }
    else { Write-Output "  $f — НЕ НАЙДЕН" }
}
if ($rc -ne 0) {
    $lines = @(Get-Content $log)
    Write-Output '== строки ошибок =='
    foreach ($b in @($lines | Select-String -Pattern 'error|fatal|LNK[0-9]' | Select-Object -First 30)) { Write-Output ("  " + $b.Line) }
    Write-Output ("  всего строк в логе: {0}" -f $lines.Count)
} else {
    Write-Output ("  строк в логе сборки: {0}" -f @(Get-Content $log).Count)
}
