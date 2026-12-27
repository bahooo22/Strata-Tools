param(
    [string]$Title = "Strata bench",
    [string]$Cmd
)
Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "chcp 65001 >nul & set PYTHONUTF8=1 & title $Title & $Cmd"
