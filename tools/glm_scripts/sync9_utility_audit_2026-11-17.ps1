#Requires -Version 7.0
<#
.SYNOPSIS
    Аудит «все ли полезные оптимизации легли в engine main и llama master» (sync9, 17.11.2026).

.DESCRIPTION
    Вопрос пользователя после сведения веток sync8. Мера отвечает по первичнику, а не по памяти о
    коммитах, четырьмя независимыми признаками:

    1. ПРИСУТСТВИЕ ПО СОДЕРЖИМОМУ. Маркеры каждой оптимизации ищутся в tree самого коммита
       (`git grep <маркер> <rev>`) - не в рабочем дереве, которое может быть занято чужой сборкой.
       Обязательные (GO) обязаны найтись; отклонённые (NO-GO) обязаны НЕ найтись. Этот признак не
       ломается ни переписыванием хешей, ни cherry-pick'ом.
    2. НЕПОКРЫТЫЕ ОСТАТКИ patch-id. Для каждой живой ветки и нашей ветки форка считается
       `git cherry main|master <ref>`; «+» = коммиты без patch-id-эквивалента в целевой ветке.
       Печатаются subject и автор, чтобы было видно, полезное это или docs/отклонённое.
    3. ПРАВКИ ВНЕ ВЕТОК. sync8 сносил worktree-деревья, ценное вынесено .patch-файлами; плюс stash.
       Каждый патч проверяется `git apply -R --check`: проходит реверс - содержание уже в дереве;
       не проходит, но применим напрямую - это незакрытая полезная правка.
    4. ПОБАЙТОВЫЙ ЯКОРЬ. Blob файла, чьё нужность доказывали 16.11, сверяется по хешу.

    Учтённые ловушки: shallow-репозиторий делает ancestor-проверки слепыми (печатается флаг, и
    вывод строится на признаке 1); rc никогда не берётся из пайпа; удалённые ветки апстрима не
    перечисляются - их patch-id в нашей базе не является полезным, отбор по автору головы.

.OUTPUTS
    Таблицы в консоль, полный лог в WorkDir и копия в Store.
    Коды: 0 - пропусков нет; 1 - есть незакрытые пункты (список печатается);
    2 - проверка не состоялась (нет дерева).
#>
[CmdletBinding()]
param(
    [string]$Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string]$Llama = 'C:\Projects\Strata-3060Ti\llama-master',
    [string]$PatchDir = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session',
    [string]$WorkDir = 'E:\tmp\sync9',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session',
    [int]$MaxShow = 12
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$script:Log = New-Object System.Collections.Generic.List[string]
$script:Bad = New-Object System.Collections.Generic.List[string]

function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }

function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'sync9-utility-audit.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Write-Host ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'sync9-utility-audit.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Write-Host ("  копия в хранилище: {0}" -f (Join-Path $Store 'sync9-utility-audit.log'))
        } catch { Write-Host ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Write-Host ("  хранилище недоступно: {0}" -f $Store) }
}

# git без пайпа: код возврата снимается сразу, вывод собирается в одну строку.
function G([string]$Repo, [string[]]$GitArgs) {
    $out = & git -C $Repo @GitArgs 2>&1
    $rc = $LASTEXITCODE
    return , @($rc, ($out -join "`n"))
}

function RefList([string]$Repo, [string]$Namespace, [string]$Except) {
    $r = G $Repo @('for-each-ref', '--format=%(refname:short)', $Namespace)
    return @($r[1] -split "`n" | Where-Object { $_ -ne '' -and $_ -notmatch '/HEAD$' -and $_ -ne $Except })
}

# Наши ли коммиты в голове ветки: ветки апстрима отбрасываем по автору головы.
function IsOurs([string]$Repo, [string]$Ref) {
    $a = (G $Repo @('log', '-1', '--format=%an <%ae>', $Ref))[1].ToLower()
    return ($a -match 'bahooo|bahooo22')
}

# ----------------------------------------------------------------------------- списки оптимизаций
# GO - обязано лежать в целевой ветке. NO-GO - отклонённые эксперименты: их presence в рабочей
# ветке означало бы случайное вливание чужого(no-go) кода.
$GoEngine = @(
    @{ n = 'super-chunk';        p = 'SUPER_CHUNK|xsuper|super_chunk' },
    @{ n = 'att-mb';             p = 'att_mb|--att-mb|ATT_MB' },
    @{ n = 'vram-reserve';       p = 'vram_reserve|--vram-reserve-mib' },
    @{ n = 'FA mma';             p = 'fa_mma|mma_fa|fattn_mma|q36_fa' },
    @{ n = 'swiglu_quant';       p = 'swiglu_quant' },
    @{ n = 'quantize_scatter';   p = 'quantize_scatter' },
    @{ n = 'pacc/split-K';       p = 'pacc|split_k' },
    @{ n = 'rmax';               p = 'rmax' },
    @{ n = 'route-ядра';         p = 'route_kernel|route_merge|route_prior' },
    @{ n = 'MMQ q2_k';           p = 'q2_k' },
    @{ n = 'q4k-down-experts';   p = 'down_experts|q4k_down' },
    @{ n = 'start_failure_hint'; p = 'start_failure_hint' },
    @{ n = 'keepawake';          p = 'keepawake|prevent_sleep' },
    @{ n = 'OOM MiB';            p = 'free_mib|available_mib|_mib' },
    @{ n = 'kv-alias';           p = 'cache-type-k' },
    @{ n = 'MTP';                p = 'mtp_' },
    @{ n = 'ncmoe';              p = 'n_cpu_moe|ncmoe' }
)
$NoGoEngine = @(
    @{ n = 'gdn_scan (отклонён)';   p = 'gdn_scan' },
    @{ n = 'lazy-att (no-go)';      p = 'lazy_att|lazy-att' },
    @{ n = 'hybrid-rows (no-go)';   p = 'hybrid_rows|hybrid-rows' },
    @{ n = 'FA q4_0 (no-go)';       p = 'fa_q40|fa-q40' },
    @{ n = 'decode-optim (откл.)';  p = 'decode_optim' }
)
$GoLlama = @(
    @{ n = 'счётчик графа';  p = 'GGML_CUDA_GRAPH_NODES' },
    @{ n = 'upload-stream';  p = 'GGML_CUDA_UPLOAD_STREAM|ggml_cuda_upload_stream_enabled' },
    @{ n = 'moe-cache room'; p = 'device_room' },
    @{ n = 'h2d hooks';      p = 'h2d_hook|h2d_event' },
    @{ n = 'trace_bytes';    p = 'trace_bytes' }
)

# ------------------------------------------------------------------------------------- признак 1
# Поиск только по кодовым путям. Иначе «присутствие» доказывает документация: у отклонённого
# gdn_scan 61 попадание, и все - в docs/research/rejected-levers.md, а у att-mb первое попадание -
# в LOCAL.en.md. Таблица «есть/нет» обязана отвечать про КОД.
$CodePaths = @('*.cu', '*.cuh', '*.cpp', '*.cc', '*.c', '*.h', '*.hpp', '*.py', '*.cmake', '*.mjs')

function Test-Presence([string]$Label, [string]$Repo, [string]$Rev, $Go, $NoGo) {
    Say ''
    Say ("=== 1. ПРИСУТСТВИЕ В КОДЕ: {0} (только {1}) ===" -f $Label, ($CodePaths -join ' '))
    if ((G $Repo @('rev-parse', '--verify', "$Rev^{commit}"))[0] -ne 0) {
        Say ("  ОТКАЗ: ref {0} не разрешается в {1}" -f $Rev, $Repo)
        $script:Bad += ("{0}: ref {1} не существует" -f $Label, $Rev); return
    }
    $missGo = 0
    $leakNoGo = 0
    foreach ($x in $Go) {
        $r = G $Repo @('grep', '-I', '-n', '-E', $x.p, $Rev, '--') + $CodePaths
        $lines = @($r[1] -split "`n" | Where-Object { $_ -ne '' })
        if ($lines.Count -gt 0) {
            Say ("  GO     {0,-20} в коде {1,5}  первый: {2}" -f $x.n, $lines.Count, $lines[0])
        } else {
            Say ("  GO     {0,-20} В КОДЕ НЕ НАЙДЕНО" -f $x.n)
            $missGo++
            $script:Bad += ("{0}: обязательная правка «{1}» не найдена в коде" -f $Label, $x.n)
        }
    }
    foreach ($x in $NoGo) {
        $r = G $Repo @('grep', '-I', '-n', '-E', $x.p, $Rev, '--') + $CodePaths
        $lines = @($r[1] -split "`n" | Where-Object { $_ -ne '' })
        if ($lines.Count -gt 0) {
            Say ("  NO-GO  {0,-20} ПРОТЕКЛО В КОД {1,5}  {2}" -f $x.n, $lines.Count, $lines[0])
            $leakNoGo++
            $script:Bad += ("{0}: отклонённое «{1}» присутствует в коде" -f $Label, $x.n)
        } else {
            Say ("  NO-GO  {0,-20} в коде отсутствует (верно)" -f $x.n)
        }
    }
    Say ("  итого: обязательных пропусков {0}, отклонённого протекло {1}" -f $missGo, $leakNoGo)
}

# ------------------------------------------------------------------------------------- признак 2
function Test-Remnants([string]$Label, [string]$Repo, [string]$Main, $Refs) {
    Say ''
    Say ("=== 2. НЕПОКРЫТЫЕ ОСТАТКИ patch-id против {0} ({1}) ===" -f $Main, $Label)
    Say ("  shallow = {0} - при true ancestor-меры слепы, вердикт держится на признаке 1" -f
        (G $Repo @('rev-parse', '--is-shallow-repository'))[1].Trim())
    foreach ($ref in $Refs) {
        if ((G $Repo @('rev-parse', '--verify', "$ref^{commit}"))[0] -ne 0) {
            Say ("  {0,-40} НЕТ ТАКОГО REF" -f $ref); continue
        }
        # Фильтр ПО ДОГОНЕРУ: cherry по чужой ветке апстрима стоит десятки тысяч строк вывода и
        # ничего не доказывает - полезной наша оптимизация бывает только у нашего автора.
        if (-not (IsOurs $Repo $ref)) {
            Say ("  {0,-40} пропущена: автор головы чужой" -f $ref); continue
        }
        $r = G $Repo @('cherry', '--verbose', $Main, $ref)
        if ($r[0] -ne 0) {
            Say ("  {0,-40} cherry rc={1}: {2}" -f $ref, $r[0], ($r[1] -replace "`n", ' '))
            $script:Bad += ("{0}: cherry по {1} не состоялся" -f $Label, $ref); continue
        }
        $plus = @($r[1] -split "`n" | Where-Object { $_ -like '+ *' })
        $minus = @($r[1] -split "`n" | Where-Object { $_ -like '- *' })
        Say ("  {0,-40} невлито {1,3}  покрыто {2,4}  наша ветка" -f $ref, $plus.Count, $minus.Count)
        if ($plus.Count -eq 0) { continue }
        $shown = 0
        foreach ($line in $plus) {
            if ($shown -ge $MaxShow) {
                Say ("      ... ещё {0} (полный список: git cherry -v {1} {2})" -f ($plus.Count - $shown), $Main, $ref)
                break
            }
            $h = $line.Substring(2).Trim().Split(' ')[0]
            $meta = (G $Repo @('log', '-1', '--format=%h | %an | %ad | %s', '--date=format:%d.%m %H:%M', $h))[1]
            Say ("      + {0}" -f $meta)
            $shown++
        }
    }
}

# ------------------------------------------------------------------------------------- признак 3
function Test-OutOfBranch([string]$Label, [string]$Repo) {
    Say ''
    Say ("=== 3. ПРАВКИ ВНЕ ВЕТОК ({0}) ===" -f $Label)
    $st = G $Repo @('stash', 'list')
    if ($st[1].Trim() -eq '') {
        Say '  stash пуст'
    } else {
        Say ("  stash ({0} шт.):" -f (@($st[1] -split "`n" | Where-Object { $_ -ne '' }).Count))
        foreach ($s in ($st[1] -split "`n" | Where-Object { $_ -ne '' })) { Say ("    {0}" -f $s) }
        $script:Bad += ("{0}: в stash лежат незакоммиченные правки - разобрать" -f $Label)
    }
    $files = @(Get-ChildItem -LiteralPath $PatchDir -Filter '*.patch' -File -ErrorAction SilentlyContinue)
    if ($files.Count -eq 0) {
        Say ("  в {0} нет .patch" -f $PatchDir); return
    }
    foreach ($f in $files) {
        $rcFwd = (G $Repo @('apply', '--check', $f.FullName))[0]
        $rcRev = (G $Repo @('apply', '-R', '--check', $f.FullName))[0]
        if ($rcRev -eq 0) {
            $verdict = 'УЖЕ В ДЕРЕВЕ (реверс проходит) - терять нечего'
        } elseif ($rcFwd -eq 0) {
            $verdict = 'НЕ В ДЕРЕВЕ и применим - НЕЗАКРЫТАЯ ПРАВКА'
            $script:Bad += ("патч {0} не влит в {1}" -f $f.Name, $Label)
        } else {
            $verdict = 'ни реверс, ни прямое применение не проходят - разбирать по diff'
            $script:Bad += ("патч {0} не сверяется с {1} автоматически" -f $f.Name, $Label)
        }
        Say ("  {0} ({1} Б)  rc_fwd={2} rc_rev={3}" -f $f.Name, $f.Length, $rcFwd, $rcRev)
        Say ("      {0}" -f $verdict)
    }
}

# =================================================================================================
Say 'sync9: все ли полезные оптимизации легли в main/master (17.11.2026)'
Say ("engine = {0}" -f $Engine)
Say ("llama  = {0}" -f $Llama)
foreach ($d in @($Engine, $Llama)) {
    if (-not (Test-Path -LiteralPath (Join-Path $d '.git'))) {
        Say ("ОТКАЗ: нет репозитория {0}" -f $d); Save-Log; exit 2
    }
}
Say ("engine main  = {0}" -f (G $Engine @('rev-parse', '--short', 'main'))[1].Trim())
Say ("llama master = {0}" -f (G $Llama @('rev-parse', '--short', 'master'))[1].Trim())

Test-Presence 'engine main' $Engine 'main' $GoEngine $NoGoEngine
Test-Presence 'llama master' $Llama 'master' $GoLlama @()

# Ветки: локальные (кроме целевой) + наши ветки форка/upstream. Чужие remote-ветки апстрима
# отбрасываются по автору головы - их содержимое не является нашей оптимизацией.
$engineRefs = @(RefList $Engine 'refs/heads' 'main') + @(RefList $Engine 'refs/remotes/origin' '')
$llamaRefs = @(RefList $Llama 'refs/heads' 'master') + @(RefList $Llama 'refs/remotes/fork' '')

Test-Remnants 'engine' $Engine 'main' $engineRefs
Test-Remnants 'llama' $Llama 'master' $llamaRefs

Test-OutOfBranch 'engine' $Engine
Test-OutOfBranch 'llama' $Llama

Say ''
Say '=== 4. ПОБАЙТОВЫЙ ЯКОРЬ ==='
$blob = (G $Llama @('rev-parse', 'master:src/llama-mmap.cpp'))[1].Trim()
$anchorOk = ($blob -like '4d1cd31e9863*')
Say ("  src/llama-mmap.cpp в master = {0} (доказанный 16.10 эталон 4d1cd31e9863...) -> {1}" -f
    $blob, $(if ($blob) { $(if ($anchorOk) { 'СОВПАДАЕТ' } else { 'РАЗЛИЧАЕТСЯ' }) } else { 'НЕТ ФАЙЛА' }))
if (-not $anchorOk) { $script:Bad += 'якорь llama-mmap.cpp (реверт #26014) не совпал' }

Say ''
Say '=== ВЕРДИКТ ==='
if ($script:Bad.Count -eq 0) {
    Say 'ПРОПУСКОВ НЕТ: обязательные маркеры найдены, отклонённое отсутствует, остатки и патчи разобраны.'
    Save-Log; exit 0
}
Say ("НЕЗАКРЫТЫХ ПУНКТОВ {0}:" -f $script:Bad.Count)
foreach ($b in $script:Bad) { Say ("  - {0}" -f $b) }
Say 'Метка «НЕ НАЙДЕНО» не равна «оптимизации нет»: маркеры наследуют список kit494, правка, названная иначе, здесь не найдётся.'
Save-Log
exit 1
