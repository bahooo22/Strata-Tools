$ErrorActionPreference = 'Continue'
$repo = 'E:\eXample\Documents\Source\Github\BaHooo.ReSharper.LanguagePack.ru'
$session = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-05_session'
New-Item -ItemType Directory -Force -Path $session | Out-Null
foreach ($t in @('ReSharperPlatformVs18_e6a7a229_000', 'dotTrace262_000', 'dotPeek262_000')) {
  $dir = Join-Path 'C:\Program Files (x86)\JetBrains\Installations' $t
  $out = Join-Path $session ("after-" + $t)
  New-Item -ItemType Directory -Force -Path $out | Out-Null
  & pwsh -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'build\dll-coverage-matrix.ps1') -InstallDir $dir -OutDir $out > (Join-Path $out 'console.txt') 2>&1
  Write-Output ("ran $t rc=$LASTEXITCODE")
}
