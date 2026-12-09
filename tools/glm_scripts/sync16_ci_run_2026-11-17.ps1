# =============================================================================
# sync16: полный прогон комплекта в CI (kit-release.yml) - префлайт, запуск, статус.
# =============================================================================
# Режимы:
#   -Check     только префлайт (по умолчанию) - ничего не пишет на GitHub;
#   -Dispatch  префлайт + workflow_dispatch kit-release.yml на названный ref;
#   -Status    polling запущенного прогона + пошаговая сводка.
# Почему префлайт обязателен: workflow берёт состав из ГОЛОВ НА GITHUB (checkout по ref),
# а не из локальных деревьев. Локальный main, которого нет на origin, даёт зелёный прогон
# над чужим составом - ровно класс «мера не про то».
# Токен берётся git credential fill и НИКОГДА не печатается; GitHub MCP в этой сессии не
# работает ни на чтение, ни на запись (-32602), gh CLI нет - остаётся REST через urllib.
# Запуск: pwsh -NoProfile -ExecutionPolicy Bypass -File sync16_ci_run_2026-11-17.ps1 [-Dispatch|-Status]
#requires -Version 7.0
[CmdletBinding()]
param(
    [switch] $Dispatch,
    [switch] $Status,
    [string] $Ref = 'main',
    [string] $Workflow = 'kit-release.yml',
    [string] $RunIdFile = 'E:\tmp\sync16_run_id.txt'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$Engine   = 'C:\Projects\Strata-3060Ti\engine'
$Kit      = 'C:\Projects\Strata-3060Ti\llama-kit'
$Owner    = 'bahooo22'
$Repo     = 'Strata'
$Api      = "https://api.github.com/repos/$Owner/$Repo"

function Sec([string]$Text) {
    Write-Output ''
    Write-Output ('###### ' + $Text + ' ######')
}

function RunGit([string]$RepoPath, [string[]]$GitArgs) {
    $o = & git -C $RepoPath @GitArgs 2>&1
    return @($LASTEXITCODE, ($o -join "`n"))
}

function Token() {
    # credential fill для конкретного хоста; сам токен наружу не печатается.
    $inp = "protocol=https`nhost=github.com`n"
    $out = $inp | & git credential fill 2>&1
    $pair = @{}
    foreach ($l in $out) {
        if ($l -match '^(\w+)=(.*)$') { $pair[$Matches[1]] = $Matches[2] }
    }
    if (-not $pair['password']) { return $null }
    if (-not $pair['username']) { return $null }
    return @{ user = $pair['username']; tok = $pair['password'] }
}

function ApiGet([string]$Url, $Cred) {
    $req = [System.Net.HttpWebRequest]::Create($Url)
    $req.Method = 'GET'
    $req.Headers.Add('Authorization', 'Bearer ' + $Cred.tok)
    $req.Headers.Add('User-Agent', 'strata-kit-sync16')
    $req.Headers.Add('Accept', 'application/vnd.github+json')
    $req.Headers.Add('X-GitHub-Api-Version', '2022-11-28')
    try {
        $resp = $req.GetResponse()
        $sr = New-Object System.IO.StreamReader($resp.GetResponseStream())
        $body = $sr.ReadToEnd()
        $code = [int]$resp.StatusCode
        $resp.Close()
        return @($code, $body)
    } catch [System.Net.WebException] {
        $r = $_.Exception.Response
        $code = if ($r) { [int]$r.StatusCode } else { -1 }
        $body = ''
        if ($r) {
            $sr = New-Object System.IO.StreamReader($r.GetResponseStream())
            $body = $sr.ReadToEnd()
        }
        return @($code, $body)
    }
}

# ------------------------------------------- 1. головы: локальные и удалённые (git)
Sec "1. головы: локальные против удалённых (без пуша)"
$null = RunGit $Engine @('fetch', 'origin', '--prune')
$null = RunGit $Kit @('fetch', 'fork', '--prune')

$checks = @(
    @{ name = 'engine main'; repo = $Engine; local = 'main'; remote = 'origin/main' }
    @{ name = 'llama-kit kit-all-sync'; repo = $Kit; local = 'kit-all-sync'; remote = 'fork/kit-all-sync' }
)
$shaRemote = @{}
foreach ($c in $checks) {
    $rl = RunGit $c.repo @('rev-parse', '--short=9', $c.local)
    $rr = RunGit $c.repo @('rev-parse', '--short=9', $c.remote)
    $fl = RunGit $c.repo @('rev-list', '--count', "$($c.remote)..$($c.local)")
    $fr = RunGit $c.repo @('rev-list', '--count', "$($c.local)..$($c.remote)")
    $clean = RunGit $c.repo @('status', '--porcelain')
    $nClean = (@($clean[1] -split "`n" | Where-Object { $_ })).Count
    Write-Output ("  {0,-24} локально {1} | {2} {3} | впереди {4}, позади {5} | грязных {6}" -f
        $c.name, $rl[1], $c.remote, $rr[1], $fl[1], $fr[1], $nClean)
    $full = RunGit $c.repo @('rev-parse', $c.remote)
    $shaRemote[$c.name] = $full[1]
}

# --------------------------------------- 2. workflow-файл и ref на GitHub (REST)
$cred = Token
Sec '2. доступ к REST и наличие workflow'
if ($null -eq $cred) {
    Write-Output '  git credential fill не дал токен - CI-трек недоступен (проверка не состоялась)'
    return
}
Write-Output ("  токен получен (пользователь {0}, длина {1} - сам токен не печатается)" -f
    $cred.user, $cred.tok.Length)

$u = "$Api/actions/workflows?per_page=20"
$res = ApiGet $u $cred
Write-Output ("  rc={0} GET /actions/workflows" -f $res[0])
if ($res[0] -ne 200) { Write-Output ('  ответ: ' + $res[1].Substring(0, [Math]::Min(400, $res[1].Length))); return }
$wf = ($res[1] | ConvertFrom-Json).workflows | Where-Object { $_.path -eq ".github/workflows/$Workflow" }
if (-not $wf) {
    Write-Output "  $Workflow не виден в списке workflow репы - запуск невозможен"
    return
}
Write-Output ("  workflow: {0} | id={1} | state={2}" -f $wf.name, $wf.id, $wf.state)

# ref, на котором живёт файл: берём список branch/tag и проверяем наличие файла на названном ref
$u2 = "$Api/contents/.github/workflows/$Workflow`?ref=$Ref"
$res2 = ApiGet $u2 $cred
Write-Output ("  rc={0} GET contents /workflow на ref {1}" -f $res2[0], $Ref)
if ($res2[0] -eq 200) {
    $j = $res2[1] | ConvertFrom-Json
    Write-Output ("  файл на ref {0}: {1} Б, sha {2}" -f $Ref, $j.size, $j.sha.Substring(0, 12))
    # sha содержимого файла = blob sha: сверяем с локальным деревом, чтобы прогон мерил ТО ЖЕ содержимое
    $lb = RunGit $Engine @('rev-parse', "refs/remotes/origin/${Ref}:.github/workflows/$Workflow")
    Write-Output ("  blob того же файла в origin/{0}: {1} | совпадение: {2}" -f
        $Ref, $lb[1].Trim(), ($lb[1].Trim() -eq $j.sha))
} else {
    Write-Output ('  ответ: ' + $res2[1].Substring(0, [Math]::Min(400, $res2[1].Length)))
}

# llama-нога прогона берёт LLAMA_REF из env файла - печатаем, что реально соберётся
Sec '3. что соберёт прогон (env из файла на ref)'
$r3 = RunGit $Engine @('show', "origin/${Ref}:.github/workflows/$Workflow")
foreach ($k in @('LLAMA_REPO', 'LLAMA_REF', 'GGML_PIN', 'ARCH', 'CUDA_VERSION')) {
    $line = ($r3[1] -split "`n" | Select-String -SimpleMatch "  ${k}:") | Select-Object -First 1
    Write-Output ("  {0,-14} {1}" -f $k, ($line -replace '^\s+', ''))
}
Write-Output ("  HEAD fork/kit-all-sync (это и соберётся как llama-нога): {0}" -f $shaRemote['llama-kit kit-all-sync'])

# --------------------------------------------------------------- 4. запуск
Sec '4. запуск / статус'

# Самый свежий workflow_dispatch-прогон этого файла на названном ref. Нужен и после POST
# (ответ 204 не несёт id), и в режиме -Status без сохранённого id.
function Find-DispatchRun($CredIn) {
    $rf = ApiGet "$Api/actions/workflows/$Workflow/runs?per_page=10" $CredIn
    if ($rf[0] -ne 200) {
        Write-Output ("  rc={0} GET runs: {1}" -f $rf[0], $rf[1])
        return $null
    }
    return @(($rf[1] | ConvertFrom-Json).workflow_runs |
        Where-Object { $_.head_branch -eq $Ref -and $_.event -eq 'workflow_dispatch' })
}

if ($Status) {
    $rid = $null
    if (Test-Path -LiteralPath $RunIdFile) { $rid = (Get-Content -LiteralPath $RunIdFile -Raw).Trim() }
    if (-not $rid) {
        $found = @(Find-DispatchRun $cred)
        if ($found.Count -eq 0) { Write-Output "  ни id-файла, ни dispatch-прогона на ref $Ref нет"; return }
        $rid = $found[0].id
        Set-Content -LiteralPath $RunIdFile -Value $rid -Encoding ascii
        Write-Output ("  id взят из списка прогонов (файла не было): {0}" -f $rid)
    }
    $r = ApiGet "$Api/actions/runs/$rid" $cred
    if ($r[0] -ne 200) { Write-Output ("  rc={0} GET run {1}: {2}" -f $r[0], $rid, $r[1]); return }
    $run = $r[1] | ConvertFrom-Json
    Write-Output ("  run {0}: status={1} conclusion={2} started={3} updated={4}" -f
        $run.id, $run.status, $run.conclusion, $run.run_started_at, $run.updated_at)
    Write-Output ("  url: {0}" -f $run.html_url)
    $rj = ApiGet "$Api/actions/runs/$rid/jobs" $cred
    if ($rj[0] -eq 200) {
        foreach ($st in ($rj[1] | ConvertFrom-Json).jobs.steps) {
            Write-Output ('    {0,-58} {1} {2}' -f $st.name, $st.status, $st.conclusion)
        }
    } else { Write-Output ("  rc={0} GET jobs" -f $rj[0]) }
    return
}

if (-not $Dispatch) {
    Write-Output '  режим -Check: запуск не выполнялся (нужен явный -Dispatch)'
    return
}

# Пустой tag = полная сборка, упаковка, формат-гейт и живой смоук БЕЗ публикации ассета.
$body = '{"ref":"' + $Ref + '","inputs":{"tag":""}}'
Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
$client.DefaultRequestHeaders.Add('User-Agent', 'strata-kit-sync16')
$client.DefaultRequestHeaders.Add('Authorization', 'Bearer ' + $cred.tok)
$content = New-Object System.Net.Http.StringContent($body, [System.Text.Encoding]::UTF8, 'application/json')
$task = $client.PostAsync("$Api/actions/workflows/$Workflow/dispatches", $content)
# GetAwaiter().GetResult() вместо Wait()/.Result: у Wait() над живой сетевой задачей в
# консольном хосте уже был дедлок (урок 16.11 по меркам).
$resp = $task.GetAwaiter().GetResult()
Write-Output ("  POST dispatches -> {0} ({1})" -f [int]$resp.StatusCode, $resp.StatusCode)
# Замер 17.11: GitHub отвечает 204 No Content, а НЕ 202 - тело у ответа пустое, и прежняя
# проверка «ждём 202» считала успешный запуск отказом, прогон оставался без id в носителях.
if (@(200, 202, 204) -notcontains [int]$resp.StatusCode) {
    $txt = $resp.Content.ReadAsStringAsync().Result
    Write-Output ('  ответ: ' + $txt.Substring(0, [Math]::Min(500, $txt.Length)))
    $client.Dispose()
    return
}
$client.Dispose()

# Инспекция созданного прогона: id приходит не в ответе POST, а только в списке прогонов.
Start-Sleep -Seconds 12
$found = @(Find-DispatchRun $cred)
foreach ($x in $found | Select-Object -First 3) {
    Write-Output ("  candidate run {0} status={1} started={2}" -f $x.id, $x.status, $x.run_started_at)
}
if ($found.Count -eq 0) { Write-Output '  dispatch-прогон пока не виден - повторить через -Status'; return }
Set-Content -LiteralPath $RunIdFile -Value $found[0].id -Encoding ascii
Write-Output ("  run id {0} записан в {1}; url {2}" -f $found[0].id, $RunIdFile, $found[0].html_url)
