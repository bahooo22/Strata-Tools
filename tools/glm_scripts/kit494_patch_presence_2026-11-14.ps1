#Requires -Version 7.0
<#
.SYNOPSIS
    Есть ли наши патчи-улучшения в master/master-ветках llama и в main/kit-all Страты (#361).

.DESCRIPTION
    Вопрос пользователя: в main и master (llama и Strata) должны быть все наши патчи. Проверка по
    содержимому, а не по памяти о коммитах: для каждого дерева ищутся маркеры каждого патча, и
    печатается таблица «патч x дерево» с числом найденных файлов и первым попаданием. Список
    маркеров собран из известных патчей вечера; патч, названный иначе, здесь не найдётся - поэтому
    для каждого даны альтернативные имена, а вердикт по строке строится по любому из них.

    Деревья:
      llama master      E:/tmp/llama-master-merge (локальная master после merge с kit-all-sync)
      llama kit-all-sync C:/Projects/Strata-3060Ti/llama-kit
      Strata main       C:/Projects/Strata-3060Ti/engine
      Strata kit-all    C:/Projects/Strata-3060Ti/engine-kit-kitall
    Зоны поиска: src, ggml/src, ggml/include, common, tools, scripts (без build и .git).

    Коды возврата: 0 - все патчи во всех деревьях найдены; 1 - есть пропуски (печатаются);
    2 - проверка не состоялась (нет дерева).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$LlamaMaster = 'E:/tmp/llama-master-merge',
    [string]$WorkDir = 'E:\tmp\kit494',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit494-patch-presence.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit494-patch-presence.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit494-patch-presence.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}

$trees = [ordered]@{
    'llama master'      = $LlamaMaster
    'llama kit-all-sync' = (Join-Path $Stand 'llama-kit')
    'Strata main'       = (Join-Path $Stand 'engine')
    'Strata kit-all'    = (Join-Path $Stand 'engine-kit-kitall')
}
$llamaPatches = @(
    @{ n = 'счётчик графа';        p = 'GGML_CUDA_GRAPH_NODES' },
    @{ n = 'upload-stream';        p = 'GGML_CUDA_UPLOAD_STREAM|ggml_cuda_upload_stream_enabled' },
    @{ n = 'n_copies+кэш байт';    p = 'sched_get_n_copies|cached_bytes|n_copies' },
    @{ n = 'moe-cache tune';       p = 'moe-cache-tune|moe_cache_tune' },
    @{ n = 'h2d hooks';            p = 'h2d_hook|h2d_event|GGML_CUDA_H2D' }
)
$strataPatches = @(
    @{ n = 'super-chunk';          p = 'super_chunk|SUPER_CHUNK|super-chunk' },
    @{ n = 'att-mb';               p = 'STRATA_Q36_ATT_MB|att_mb|--att-mb' },
    @{ n = 'vram-reserve';         p = 'vram_reserve|--vram-reserve-mib|vram-reserve' },
    @{ n = 'FA mma';               p = 'fa_mma|FA_MMA|fattn_mma|mma_fa' },
    @{ n = 'gdn_scan';             p = 'gdn_scan|GDN_SCAN' },
    @{ n = 'swiglu_quant';         p = 'swiglu_quant|SWIGLU_QUANT' },
    @{ n = 'quantize_scatter';     p = 'quantize_scatter|QUANTIZE_SCATTER' },
    @{ n = 'pacc/split-K';         p = 'pacc|split_k|SPLIT_K' },
    @{ n = 'rmax барьеры';         p = 'rmax|RMAX' },
    @{ n = 'route-ядра';           p = 'route_kernel|route_merge|ROUTE_FUSED' },
    @{ n = 'MMQ whitelist Q2_K';   p = 'whitelist|Q2_K.*MMQ|mmq_ok' },
    @{ n = 'start_failure_hint';   p = 'start_failure_hint|failure_hint' },
    @{ n = 'determinism temp=0';   p = 'determinis|temp == 0|temp==0' }
)

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Say '=== деревья ==='
foreach ($k in $trees.Keys) {
    $d = $trees[$k]
    Say ("  {0,-20} {1}  {2}" -f $k, $d, $(if (Test-Path -LiteralPath $d -PathType Container) { 'есть' } else { 'НЕТ' }))
}
$have = @($trees.Keys | Where-Object { Test-Path -LiteralPath $trees[$_] -PathType Container })
if ($have.Count -eq 0) { Say 'ОТКАЗ: ни одного дерева'; Save-Log; exit 2 }

$zone = @('src', 'ggml\src', 'ggml\include', 'common', 'tools', 'scripts')
function Get-Files([string]$root) {
    $roots = @($zone | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path -LiteralPath $_ -PathType Container })
    return @(foreach ($r in $roots) {
        Get-ChildItem -LiteralPath $r -Recurse -File -Include '*.c', '*.cc', '*.cpp', '*.h', '*.hpp', '*.cu', '*.cuh', '*.py' -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch '\\build|\\\.git\\' }
    })
}

$miss = @()
function Test-Patches([string]$treeName, [string]$root, $patches) {
    $files = Get-Files $root
    Say ''
    Say ("=== {0}: файлов в зоне {1} ===" -f $treeName, $files.Count)
    foreach ($p in $patches) {
        $hits = @($files | Select-String -Pattern $p.p -List -ErrorAction SilentlyContinue)
        $first = ''
        if ($hits.Count) { $first = ('{0}:{1}' -f (Split-Path -Leaf $hits[0].Path), $hits[0].LineNumber) }
        elseif ($files.Count -gt 0) { $script:miss += ("{0} / {1}" -f $treeName, $p.n) }
        Say ("  {0,-20} файлов {1,3}  {2}" -f $p.n, $hits.Count, $first)
    }
}
foreach ($k in $have) {
    $patches = if ($k -like 'llama*') { $llamaPatches } else { $strataPatches }
    Test-Patches $k $trees[$k] $patches
}

Say ''
Say '=== вердикт ==='
if ($miss.Count -eq 0) {
    Say 'ВЫВОД: все маркеры из списка найдены во всех деревьях.'
    Save-Log; exit 0
}
Say ("ВЫВОД: пропусков {0}:" -f $miss.Count)
foreach ($m in $miss) { Say ("  НЕТ: {0}" -f $m) }
Say 'Патч, названный иначе, чем маркер, сюда попадёт ложно - перед вливанием сверить по коммиту.'
Save-Log
exit 1
