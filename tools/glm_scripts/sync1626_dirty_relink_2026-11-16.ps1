#Requires -Version 7.0
<#
.SYNOPSIS
    Принудительная перелинковка меряных бинарников и чистый прогон носителя kit502.

.DESCRIPTION
    Гейт свежести build_kit.ps1 требует, чтобы меряющий прогон сам записал каждый бинарник
    группы elf-proof (strata-q36, strata, llama-server, ggml-cuda). При no-op-сборке ребро
    «Provisioning UI assets» с restat=1 обрывает распространение, перелиновок нет, mtime
    остаётся от прежнего прогона - rc=1 повторялся бы бесконечно. Лечение: удалить четыре
    меряемых выхода (инструмента dirty в этой версии ninja нет; объекты остаются, прогон
    перелинкует их сам), затем полный прогон носителя: шаги 1 -> 1b -> 2 -> 3.

    Коды возврата: как у носителя kit502 (0 - собрано и принято, 1 - шаг упал, 2 - нет входа).
#>
[CmdletBinding()]
param(
    [string]$StrataBuild = 'F:\tmp\sync1622-build-strata',
    [string]$LlamaBuild  = 'F:\tmp\sync1622-build-llama',
    [string]$Ninja       = 'C:\Projects\Strata-3060Ti\engine\.venv\Scripts\ninja.exe',
    [string]$WorkDir     = 'E:\tmp\sync1626',
    [string]$Store       = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session',
    [string]$Carrier     = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit502_local_full_build_2026-11-14.ps1'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$log = Join-Path $WorkDir 'sync1626-dirty-relink.log'
Start-Transcript -Path $log | Out-Null

foreach ($p in @($StrataBuild, $LlamaBuild, $Ninja, $Carrier)) {
    if (-not (Test-Path -LiteralPath $p)) { Write-Host "ОТКАЗ: нет входа $p"; Stop-Transcript | Out-Null; exit 2 }
}

Write-Host '=== префлайт: неизменность исходников (dirty != recompile) ==='
foreach ($r in @('C:\Projects\Strata-3060Ti\engine', 'C:\Projects\Strata-3060Ti\llama-kit')) {
    $st = @(git -C $r status --porcelain 2>&1)
    Write-Host ("  {0}: {1} записей в status" -f $r, $st.Count)
    foreach ($l in ($st | Select-Object -First 10)) { Write-Host ("    {0}" -f $l) }
}

Write-Host '=== форс перелинковки: удаление четырёх меряемых выходов (инструмента dirty в ninja нет) ==='
$targets = @(
    @{ dir = $StrataBuild; list = @('strata-q36.exe', 'strata.exe') },
    @{ dir = $LlamaBuild;  list = @('bin\ggml-cuda.dll', 'bin\llama-server.exe') }
)
foreach ($t in $targets) {
    # цель должна существовать в графе ninja: проверяем dry-run до удаления
    & $Ninja -C $t.dir -n $t.list 2>&1 | ForEach-Object { Write-Host ("  [pre] {0}" -f $_) }
    $rc = $LASTEXITCODE
    if ($rc -ne 0) { Write-Host ("ОТКАЗ: ninja -n по целям {0} rc={1} - цель не найдена, удаление небезопасно" -f ($t.list -join ' '), $rc); Stop-Transcript | Out-Null; exit 2 }
    foreach ($f in $t.list) {
        $full = Join-Path $t.dir $f
        if (Test-Path -LiteralPath $full) {
            $sz = (Get-Item -LiteralPath $full).Length
            Remove-Item -LiteralPath $full -Force
            if (Test-Path -LiteralPath $full) { Write-Host "ОТКАЗ: $f не удалился"; Stop-Transcript | Out-Null; exit 1 }
            Write-Host ("  удалён {0} ({1} Б) - прогон перелинкует из готовых объектов" -f $f, $sz)
        } else { Write-Host ("  НЕТ: {0} - удалять нечего, но цель живёт в графе" -f $full) }
    }
}

Write-Host '=== прогон носителя kit502 (шаги 1 -> 1b -> 2 -> 3) ==='
$pwshExe = (Get-Process -Id $PID).Path
& $pwshExe -NoProfile -NonInteractive -File $Carrier `
    -StrataBuildDir $StrataBuild -LlamaBuildDir $LlamaBuild `
    -Out 'F:\tmp\sync1622-dist' -Stage 'F:\tmp\sync1622-stage\gpu-infer-kit' `
    -Version '2026-11-16' -WorkDir $WorkDir -Store $Store
$rc = $LASTEXITCODE
Write-Host ("=== носитель вернул rc={0} ===" -f $rc)
"carrier_rc=$rc" | Set-Content -LiteralPath (Join-Path $WorkDir 'sync1626-carrier.rc') -Encoding ASCII
Stop-Transcript | Out-Null
exit $rc
