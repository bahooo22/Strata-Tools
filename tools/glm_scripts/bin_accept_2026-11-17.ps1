# Инвентарь и перенос артефактов приёмки bin/ + съёмка остатка *.stale-1748.
# Режимы: -Stale (только чтение: что держат .stale-1748 против живых выходов),
#         -Artifacts (копия мерок вечера в glm/2026-11-17_session/, идемпотентно).
# Запуск: powershell -File bin_accept_2026-11-17.ps1 -Stale -Artifacts -Out <файл отчёта>
# Отчёт пишется в -Out кодировкой UTF-8: консоль PowerShell печатает кириллицу в OEM и не читается.
[CmdletBinding()]
param(
    [switch]$Stale,
    [switch]$Artifacts,
    [string]$Out = "E:\tmp\bin-accept-report.txt"
)
$ErrorActionPreference = "Stop"
$D = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session"
$Log = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { $Log.Add($s) }

if ($Stale) {
    Say "=== остаток *.stale-1748 (обратимость move из гейта свежести) ==="
    $roots = @(
        "C:\Projects\Strata-3060Ti\engine\build-kit-portable",
        "F:\tmp\merge1740-build-llama",
        "F:\tmp\merge-build-llama"
    )
    $staleFiles = foreach ($r in $roots) {
        if (Test-Path $r) { @(Get-ChildItem -Path $r -Recurse -Filter "*.stale-1748" -File -ErrorAction SilentlyContinue) }
    }
    $staleFiles = @($staleFiles | Where-Object { $null -ne $_ })
    if ($staleFiles.Count -eq 0) { Say ("  ни одного *.stale-1748 не найдено (поиск по " + $roots.Count + " корням)") }
    foreach ($f in $staleFiles) {
        $live = $f.FullName -replace '\.stale-1748$', ''
        $h1 = (Get-FileHash -Algorithm SHA256 -LiteralPath $f.FullName).Hash.Substring(0, 8)
        Say ("  " + $f.FullName)
        Say ("    stale: " + $f.Length + " Б, mtime " + $f.LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss") + ", sha8 " + $h1)
        if (Test-Path -LiteralPath $live) {
            $ln = Get-Item -LiteralPath $live
            $h2 = (Get-FileHash -Algorithm SHA256 -LiteralPath $ln.FullName).Hash.Substring(0, 8)
            Say ("    живой: " + $ln.Length + " Б, mtime " + $ln.LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss") +
                 ", sha8 " + $h2 + " | байты равны: " + ($h1 -eq $h2))
        } else {
            Say ("    живого нет: " + $live + " отсутствует")
        }
    }
    $sum = 0
    foreach ($f in $staleFiles) { $sum += $f.Length }
    Say ("  итого файлов *.stale-1748: " + $staleFiles.Count + ", байт: " + $sum)
}

if ($Artifacts) {
    if (-not (Test-Path $D)) { New-Item -ItemType Directory -Path $D | Out-Null }
    Say "=== перенос мерок в $D ==="
    $src = @(
        "E:\tmp\bin-run-2.txt", "E:\tmp\bin-run-3.txt", "E:\tmp\bin-run-4.txt",
        "E:\tmp\bin-run-5.txt", "E:\tmp\bin-run-6.txt", "E:\tmp\bin-wait-3.txt",
        "E:\tmp\verify-run-5.txt", "E:\tmp\nv.txt", "E:\tmp\vram_bg_probe.py",
        "E:\tmp\proc_port_probe.py", "E:\tmp\live-bin-cfg.json",
        "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge\build-measure.json",
        "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge\elf-proof.json",
        "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge\build-strata.log",
        "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge\build-llama.log"
    )
    foreach ($s in $src) {
        if (-not (Test-Path -LiteralPath $s)) { Say ("  НЕТ (пропускаю): " + $s); continue }
        $item = Get-Item -LiteralPath $s
        $dst = Join-Path $D ("bin-" + $item.Name)
        if ((Test-Path -LiteralPath $dst) -and ((Get-Item -LiteralPath $dst).LastWriteTime -gt $item.LastWriteTime)) {
            Say ("  свежее на месте: bin-" + $item.Name); continue
        }
        Copy-Item -LiteralPath $s -Destination $dst -Force
        Say ("  положено: bin-" + $item.Name + "  " + (Get-Item -LiteralPath $dst).Length + " Б")
    }
    Say ("  файлов в каталоге: " + @(Get-ChildItem -LiteralPath $D -File).Count)
}

Set-Content -LiteralPath $Out -Value $Log -Encoding UTF8
Write-Output ("строк отчёта: " + $Log.Count + " -> " + $Out)
