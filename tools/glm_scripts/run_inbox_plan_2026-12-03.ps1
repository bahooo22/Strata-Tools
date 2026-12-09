# Фоновый конвейер прогонов inbox_autopilot --plan по песочницам log2md.
# Режимы: -Which small|full|both. Пишет stdout/err и временные метки в лог-файлы сеанса.
# Опасных действий нет: только --plan (чтение и печать), песочницы отделены от канона hardlink-деревом.
param(
    [ValidateSet("small", "full", "both")] [string] $Which = "both",
    [string] $Out = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-03_session\log2md"
)

$ErrorActionPreference = "Stop"
$autop = "C:\Projects\Strata-3060Ti\docs\inbox_autopilot.py"
$roots = [ordered]@{
    "small" = "C:\Projects\Strata-3060Ti\tmp\log2md-small"
    "full"  = "C:\Projects\Strata-3060Ti\tmp\log2md-dryrun"
}
$order = if ($Which -eq "both") { @("small", "full") } else { @($Which) }

foreach ($name in $order) {
    $root = $roots[$name]
    $log = Join-Path $Out ("plan-" + $name + ".log")
    $snapFile = Join-Path $Out ("snapshot-" + $name + "-during.txt")
    $before = (Get-Date).ToString("HH:mm:ss")
    "START $name root=$root at $before" | Tee-Object -FilePath $log
    $t0 = Get-Date
    $watch = Start-Process -FilePath "python" `
        -ArgumentList @($autop, "--root", $root, "--plan") `
        -NoNewWindow -PassThru -RedirectStandardOutput $log -RedirectStandardError ($log + ".err")
    # метки живости процесса, чтобы отличать I/O от CPU и видеть, что прогон не завис
    while (-not $watch.HasExited) {
        Start-Sleep -Seconds 60
        $watch.Refresh()
        $line = "{0} t={1}s cpuUser={2}s cpuPriv={3}s wsMB={4} handles={5}" -f `
            (Get-Date).ToString("HH:mm:ss"), `
            [int]((Get-Date) - $t0).TotalSeconds, `
            [math]::Round($watch.UserProcessorTime.TotalSeconds, 1), `
            [math]::Round($watch.PrivilegedProcessorTime.TotalSeconds, 1), `
            [math]::Round($watch.WorkingSet64 / 1MB, 1), $watch.HandleCount
        Add-Content -Path $snapFile -Value $line
    }
    $dur = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    "DONE $name rc=$($watch.ExitCode) secs=$dur" | Tee-Object -FilePath $log -Append
}
