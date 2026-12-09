$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

Write-Host "=== 1. Деревья сборки в F:\tmp (что есть и когда) ==="
foreach ($d in Get-ChildItem 'F:\tmp' -Directory -Filter 'sync16*' | Sort-Object Name) {
    $bins = @(Get-ChildItem $d.FullName -Recurse -Include 'strata-q36.exe', 'llama-server.exe', 'llama.dll', 'ggml-cuda.dll', 'strata_kq.dll' -ErrorAction SilentlyContinue)
    Write-Host ("--- {0}  (файлов всего {1})" -f $d.Name, @(Get-ChildItem $d.FullName -Recurse -File -ErrorAction SilentlyContinue).Count)
    foreach ($b in $bins) {
        Write-Host ("    {0:MM-dd HH:mm:ss}  {1,12:N0} Б  {2}" -f $b.LastWriteTime, $b.Length, $b.FullName.Substring($d.FullName.Length + 1))
    }
}

Write-Host "`n=== 2. Версии в бинарниках sync1636 (llama-нога) ==="
foreach ($exe in @(Get-ChildItem 'F:\tmp\sync1636-build-llama' -Recurse -Filter 'llama-server.exe' -ErrorAction SilentlyContinue | Select-Object -First 1)) {
    Write-Host ("--- " + $exe.FullName)
    & $exe.FullName --version 2>&1 | Select-Object -First 4 | ForEach-Object { Write-Host ("    " + $_) }
}

Write-Host "`n=== 3. Кто ссылается на sync1622 / sync1636 в носителях ==="
$roots = @('C:\Projects\Strata-3060Ti\harness', 'C:\Projects\Strata-3060Ti\engine',
           'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts')
foreach ($r in $roots) {
    if (-not (Test-Path $r)) { continue }
    $hits = @(Get-ChildItem $r -Recurse -File -Include '*.ps1', '*.py', '*.json', '*.sh', '*.bat' -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch '\\(\.git|__pycache__|\.venv)\\' } |
        Select-String -Pattern 'sync1622|sync1636' -List -ErrorAction SilentlyContinue)
    Write-Host ("--- {0}: файлов с ссылками {1}" -f $r, $hits.Count)
    $hits | Select-Object -First 30 | ForEach-Object { Write-Host ("    " + $_.Path + "  :" + $_.LineNumber) }
}
