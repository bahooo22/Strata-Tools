# Инвентарь: локальные ветки стенда vs их upstream/remote, без записи.
# Только чтение: for-each-ref, rev-list --left-right --count, ls-remote не трогаем.
# Запуск: pwsh -File push_state_scan_2026-11-16_2318.ps1
# Не компилирует, не пушит, не fetch-ит.

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Работа через git -C: общие .git у worktree-куста llama.cpp.
$Repos = [ordered]@{
    'engine'      = 'C:\Projects\Strata-3060Ti\engine'
    'harness'     = 'C:\Projects\Strata-3060Ti\harness'
    'unlock'      = 'C:\Projects\Strata-3060Ti\unlock'
    'llama-master'= 'C:\Projects\Strata-3060Ti\llama-master'
    'llama-kit'   = 'C:\Projects\Strata-3060Ti\llama-kit'
    'llama-3cf'   = 'C:\Projects\Strata-3060Ti\llama-3cf'
    'gpu-unlock'  = 'E:\eXample\Documents\Source\Github\Fork\gpu-unlock'
    'glm'         = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm'
}

function GitIn([string]$Dir, [string[]]$ArgsList) {
    $prev = $null
    # git -C не роняет процесс, если путь worktree-файл; вывод всегда массив строк.
    $out = & git -C $Dir @ArgsList 2>&1
    if ($LASTEXITCODE -ne 0) { return [pscustomobject]@{ Ok = $false; Lines = @($out); Rc = $LASTEXITCODE } }
    return [pscustomobject]@{ Ok = $true; Lines = @($out); Rc = 0 }
}

foreach ($name in $Repos.Keys) {
    $dir = $Repos[$name]
    if (-not (Test-Path -LiteralPath $dir)) { Write-Output "### $name : НЕТ ПУТИ"; continue }
    $toplevel = (GitIn $dir @('rev-parse', '--show-toplevel'))
    if (-not $toplevel.Ok) { Write-Output "### $name : НЕ GIT ($($toplevel.Lines -join ' '))"; continue }
    Write-Output "### $name : $($toplevel.Lines -join '')"

    $remotes = (GitIn $dir @('remote', '-v'))
    $urls = $remotes.Lines | ForEach-Object { ($_ -split '\s+')[0] } | Sort-Object -Unique
    Write-Output ("  remote: " + (($urls | Where-Object { $_ }) -join ', '))

    # HEAD этого worktree
    $head = (GitIn $dir @('rev-parse', '--abbrev-ref', 'HEAD')).Lines -join ''
    $headShort = (GitIn $dir @('rev-parse', '--short', 'HEAD')).Lines -join ''
    Write-Output "  HEAD: $head $headShort"

    # Ветки с upstream: сравнить с их remote-tracking
    $rows = (GitIn $dir @('for-each-ref', '--format=%(refname:short)|%(upstream:short)|%(upstream:track)', 'refs/heads')).Lines
    $unpushed = [System.Collections.Generic.List[string]]::new()
    foreach ($r in $rows) {
        if (-not $r) { continue }
        $p = $r -split '\|'
        $br = $p[0]; $up = $p[1]; $tr = $p[2]
        if ($tr -match '\[ahead (\d+)(, behind (\d+))?\]') {
            $a = [int]$Matches[1]; $b = 0
            if ($Matches[3]) { $b = [int]$Matches[3] }
            if ($a -gt 0 -or $b -gt 0) {
                $unpushed.Add(("    {0} -> {1}: ahead {2} / behind {3}" -f $br, $up, $a, $b))
            }
        }
    }
    if ($unpushed.Count -eq 0) { Write-Output "  ветки с upstream: все совпадают" }
    else { $unpushed | ForEach-Object { Write-Output $_ } }

    # Грязное дерево
    $dirty = (GitIn $dir @('status', '--porcelain')).Lines | Where-Object { $_ }
    Write-Output ("  грязных записей: " + @($dirty).Count)
    foreach ($d in ($dirty | Select-Object -First 12)) { Write-Output "    $d" }

    # Локальные теги, которых нет ни на одном remote (страховки)
    $tags = (GitIn $dir @('tag', '-l', 'backup/*')).Lines | Where-Object { $_ }
    Write-Output ("  backup-тегов локально: " + @($tags).Count)

    # Нет upstream-а ветки: сколько коммитов относительно каждой remote-головки
    $noUp = $rows | Where-Object { $_ -and (($_ -split '\|')[1] -eq '') } | ForEach-Object { ($_ -split '\|')[0] }
    if (@($noUp).Count) {
        foreach ($remoteUrl in $urls) {
            if (-not $remoteUrl) { continue }
            $m = (GitIn $dir @('rev-parse', '--verify', "$remoteUrl/master")).Lines -join ''
            if ($m -and (GitIn $dir @('cat-file', '-e', "$m")).Ok) {
                foreach ($br in ($noUp | Select-Object -First 40)) {
                    $cnt = (GitIn $dir @('rev-list', '--left-right', '--count', "$remoteUrl/master...$br")).Lines -join ''
                    if ($cnt -match '^(\d+)\s+(\d+)$') {
                        if ([int]$Matches[2] -gt 0) {
                            Write-Output ("    без upstream: {0} несёт {1} комм. сверх {2}/master" -f $br, $Matches[2], $remoteUrl)
                        }
                    }
                }
            }
        }
    }
    Write-Output ''
}
