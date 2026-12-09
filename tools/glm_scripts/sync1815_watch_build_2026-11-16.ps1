#requires -Version 7
# Фоновый монитор сборки шага 2: печатает события в stdout (каждая строка - уведомление).
# События: STRATA_Q36 (exe свежий и ninja в дереве Страты умол), LLAMA_SERVER (bin появился),
# BUILD_GONE (pid носителя исчез без готовых бинарников) - с хвостом stderr, FATAL_TIMEOUT.
param([int]$BuildPid = 4552, [int]$MaxMinutes = 180, [int]$PollSec = 60)
$StrataExe = 'F:\tmp\sync1636-build-strata\bin\strata-q36.exe'
$StrataExe2 = 'F:\tmp\sync1636-build-strata\strata-q36.exe'
$LlamaExe = 'F:\tmp\sync1636-build-llama\bin\llama-server.exe'
$err = 'E:\tmp\sync1636\relaunch-build.err'
$end = (Get-Date).AddMinutes($MaxMinutes)
$strataDone = $false; $llamaDone = $false
while ((Get-Date) -lt $end) {
    Start-Sleep -Seconds $PollSec
    if (-not $strataDone) {
        $exe = @($StrataExe, $StrataExe2 | Where-Object { Test-Path -LiteralPath $_ }) | Select-Object -First 1
        $ninja = @(Get-CimInstance Win32_Process -Filter "Name='ninja.exe'" | Where-Object { $_.CommandLine -match 'sync1636-build-strata' }).Count
        if ($exe -and $ninja -eq 0) {
            $fi = Get-Item -LiteralPath $exe
            "STRATA_Q36: $exe $($fi.Length) Б, mtime $($fi.LastWriteTime)"; $strataDone = $true
        }
    }
    if (-not $llamaDone -and (Test-Path -LiteralPath $LlamaExe)) {
        $ninja2 = @(Get-CimInstance Win32_Process -Filter "Name='ninja.exe'" | Where-Object { $_.CommandLine -match 'sync1636-build-llama' }).Count
        if ($ninja2 -eq 0) { $fi = Get-Item -LiteralPath $LlamaExe; "LLAMA_SERVER: $($fi.Length) Б, mtime $($fi.LastWriteTime)"; $llamaDone = $true }
    }
    if ($strataDone -and $llamaDone) { "BUILD_READY: обе ноги"; exit 0 }
    $alive = Get-Process -Id $BuildPid -ErrorAction SilentlyContinue
    if (-not $alive) {
        if (-not $strataDone -and -not $llamaDone) {
            "BUILD_GONE: pid $BuildPid мёртв, бинарников нет"
            if (Test-Path -LiteralPath $err) { Get-Content -LiteralPath $err -Tail 12 | ForEach-Object { "  err| $_" } }
            exit 1
        }
        if ($strataDone -and -not $llamaDone) { "BUILD_GONE_PART: Страта есть, llama не достроена, pid мёртв"; exit 2 }
    }
}
"FATAL_TIMEOUT: сборка не завершилась за $MaxMinutes мин (strata=$strataDone, llama=$llamaDone)"
exit 3
