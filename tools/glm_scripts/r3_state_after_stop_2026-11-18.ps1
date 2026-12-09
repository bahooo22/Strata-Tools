# -*- coding: utf-8 -*-
<#
.SYNOPSIS
    Состояние стенда после остановки серии r3 (18.11): кто держит GPU, что записано
    в журнал, в каком состоянии три дерева.
.DESCRIPTION
    Ничего не убивает и не удаляет - только меряет. Процессы помечаются по времени
    запуска и командной строке, чтобы отличить свои (подняты носителем сетки) от чужих.
#>
$ErrorActionPreference = 'Continue'
$py = 'python'
$jsonl = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session\grid16-2026-11-18.jsonl'
$samples = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session'

Write-Host '=== 1. процессы движка/сервера (имя, PID, запуск, владею ли я) ==='
$procs = @(Get-Process strata, strata-q36, serve.server, llama-server, python -ErrorAction SilentlyContinue)
if ($procs.Count -eq 0) { Write-Host 'нет ни одного процесса движка/сервера/python' }
foreach ($p in $procs) {
    $cl = ''
    try { $cl = (Get-CimInstance Win32_Process -Filter "ProcessId=$($p.Id)").CommandLine } catch { $cl = '<нет доступа>' }
    if ($cl.Length -gt 190) { $cl = $cl.Substring(0, 190) + '...' }
    Write-Host ("{0,-14} pid={1,-7} start={2:HH:mm:ss}" -f $p.ProcessName, $p.Id, $p.StartTime)
    Write-Host ("    {0}" -f $cl)
}

Write-Host ''
Write-Host '=== 2. GPU: потребители и занятость ==='
nvidia-smi --query-gpu=utilization.gpu,memory.used,clocks.sm,clocks.mem,pstate --format=csv,noheader
$apps = @(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader 2>$null | ForEach-Object { "$_" })
if ($apps.Count -eq 0) { Write-Host 'compute-приложений нет' } else { $apps | ForEach-Object { Write-Host "   $_" } }

Write-Host ''
Write-Host '=== 3. журнал сетки: записи r3 и чем они легли ==='
& $py -X utf8 -c @"
import json, os
p = r'$jsonl'
recs = []
with open(p, 'r', encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if line:
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError:
                print('БИТЫЙ JSON')
print('всего записей: %d' % len(recs))
for r in recs:
    t = str(r.get('tag', ''))
    if 'r3' in t or 'r4' in t:
        print('  %s build=%s pp=%s tg=%s knobs=%s combo=%s model=%s stamp=%s' % (
            t, r.get('build'), r.get('pp'), r.get('tg'), r.get('knobs'), r.get('combo'),
            os.path.basename(str(r.get('model_path'))), r.get('stamp')))
"@

Write-Host ''
Write-Host '=== 4. часовые сэмплы r3 ==='
foreach ($cf in @(Get-ChildItem -Path $samples -Filter 'clocks-grid16-*r3*.csv' -ErrorAction SilentlyContinue)) {
    Write-Host ("{0}: строк {1}" -f $cf.Name, @(Get-Content $cf.FullName).Count)
}

Write-Host ''
Write-Host '=== 5. деревья: что где live ==='
foreach ($repo in @('C:\Projects\Strata-3060Ti\engine', 'C:\Projects\Strata-3060Ti\engine-v2', 'C:\Projects\Strata-3060Ti\llama.cpp')) {
    Write-Host ("--- {0}" -f $repo)
    git -C $repo rev-parse --abbrev-ref HEAD 2>&1 | ForEach-Object { Write-Host "    HEAD: $_" }
    git -C $repo log -1 --format='    %h %s' 2>&1 | ForEach-Object { Write-Host $_ }
    git -C $repo status --porcelain 2>&1 | Measure-Object -Line | ForEach-Object { Write-Host "    грязных записей: $($_.Lines)" }
}
Write-Host ''
Write-Host '=== 6. ветки порта (локальные) ==='
git -C 'C:\Projects\Strata-3060Ti\engine' branch --list 'port/*' 2>&1 | ForEach-Object { Write-Host "  $_" }
Write-Host ''
Write-Host '=== 7. размер дерева v2 (носитель под решение об удалении) ==='
foreach ($d in @('C:\Projects\Strata-3060Ti\engine-v2', 'F:\tmp\sync1622-build-strata')) {
    if (Test-Path $d) {
        $bytes = (Get-ChildItem -Path $d -Recurse -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
        Write-Host ("{0}: {1:N0} Б ({2:N2} ГиБ)" -f $d, $bytes, ($bytes / 1GB))
    } else { Write-Host ($d + ': нет каталога') }
}
Write-Host 'rc_state=0'
