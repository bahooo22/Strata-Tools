# Зонд: почему обвязка стартера пишет run/recommend.json нулевым файлом, хотя тот же вызов
# recommend.py --json из оболочки выдаёт 5503 байта. Разбираем ровно два различия:
# (1) конструкция `2>$null | Out-File` в Windows PowerShell 5.1 на потоке нативной команды и
# (2) сам вызов с теми же аргументами, что собирает start.ps1.
# BOM в начале файла обязателен: без него PowerShell 5.1 читает скрипт как ANSI и ломается на
# кириллице в строковых литералах - отказ тогда говорит про кодировку зонда, а не про обвязку.
# Ничего не правим: только снятие фактов.
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUTF8 = '1'
$K = 'C:/Projects/Strata-3060Ti/harness/kit'
$MODEL = 'D:/Strata/models/Qwen3.6-35B-A3B-UD-IQ3_S.gguf'
$G = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
Write-Host "python: $py"

function Q([string]$a) { if ($a -match '[\s"]') { return '"' + ($a -replace '"', '\"') + '"' } return $a }

Write-Host "`n=== 1) trivialny print cherez tu zhe konstrukciyu ==="
$p1 = Join-Path $G 'probe-plain.json'
if (Test-Path $p1) { Remove-Item $p1 -Force }
& $py -c "print('hello')" 2>$null | Out-File -LiteralPath $p1 -Encoding UTF8
Write-Host ("  rc={0}, fail={1} bait" -f $LASTEXITCODE, (Get-Item $p1 -ErrorAction SilentlyContinue).Length)

Write-Host "`n=== 2) tot zhe print, no stdout v peremennuyu ==="
$o = & $py -c "print('hello')" 2>$null
Write-Host ("  strok v peremennoy: {0}" -f (@($o).Count))

Write-Host "`n=== 3) recommend.py --json kak v start.ps1: stderr v null, stdout v Out-File ==="
$a3 = @((Q (Join-Path $K 'recommend.py')), '--gguf', (Q $MODEL), '--config',
        (Q (Join-Path $K 'run/config.json')), '--engine', 'auto',
        '--exe-strata', (Q (Join-Path $K 'bin/strata-q36.exe')),
        '--exe-llama', (Q (Join-Path $K 'bin/llama-server.exe')), '--json')
$p3 = Join-Path $G 'probe-reco-outfile.json'
if (Test-Path $p3) { Remove-Item $p3 -Force }
& $py @a3 2>$null | Out-File -LiteralPath $p3 -Encoding UTF8
Write-Host ("  rc={0}, fail={1} bait" -f $LASTEXITCODE, (Get-Item $p3 -ErrorAction SilentlyContinue).Length)

Write-Host "`n=== 4) tot zhe vyzyv, stderr v fayl vmesto null ==="
$e4 = Join-Path $G 'probe-reco-err.txt'
$p4 = Join-Path $G 'probe-reco-merge.json'
if (Test-Path $p4) { Remove-Item $p4 -Force }
& $py @a3 2> $e4 | Out-File -LiteralPath $p4 -Encoding UTF8
Write-Host ("  rc={0}, stdout={1} bait, stderr={2} bait" -f $LASTEXITCODE,
    (Get-Item $p4 -ErrorAction SilentlyContinue).Length, (Get-Item $e4 -ErrorAction SilentlyContinue).Length)
if ((Get-Item $e4 -ErrorAction SilentlyContinue).Length -gt 0) {
    Write-Host "  stderr:"; Get-Content $e4 -TotalCount 12 | ForEach-Object { Write-Host "    $_" }
}

Write-Host "`n=== 5) variant s 2>&1 (sliyaniye potokov, kak v Invoke-Kit) ==="
$p5 = Join-Path $G 'probe-reco-2and1.json'
if (Test-Path $p5) { Remove-Item $p5 -Force }
$lines = & $py @a3 2>&1
$lines | Out-File -LiteralPath $p5 -Encoding UTF8
Write-Host ("  rc={0}, strok={1}, fail={2} bait" -f $LASTEXITCODE, @($lines).Count,
    (Get-Item $p5 -ErrorAction SilentlyContinue).Length)
