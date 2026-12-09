# Очередь 5 (шаг 5, правильность): иглы четырёх оставшихся семейств - heretic-q5km, kat-iq4xs,
# huihui-q5km, kat-q5km. Q4_K_M снимают иглы очереди 2, здесь её нет.
# Окна: 160k (старый максимум по решению пользователя) и новое окно, если лесенка зафиксировала
# профиль maxwin с другим значением. Профиль выбирается по убыванию близости к лесенке:
# сетевой профиль ступени (-L<окно>), затем maxwin, затем обычный профиль окна.
# Просыпается после очередей 2, 4, 6, 7 и 9 (порядок изменён 16.11): шаг 5 плана требует
# «меры качества - на отобранном лучшем наборе параметров», а носитель сети best-оси в
# обычном прогоне не применяет. Поэтому первым идёт apply_best_2026-11-16.py - он переносит
# оси победителя из grid16-best-<fam>-strata.json в профили, которые читают иглы.
# Взаимное исключение стенда держат метки движков (grid16_run, needle_run, exe, llama-server).
#   powershell -File queue_needles_rest_2026-11-16.ps1           # ждать и идти
#   powershell -File queue_needles_rest_2026-11-16.ps1 -Check    # разбор + зонд занятости
#   powershell -File queue_needles_rest_2026-11-16.ps1 -NoWait
# Коды: 0 - все иглы зелёные, 1 - хотя бы одна игла дала rc=1, 2 - стадия не состоялась.
param(
    [switch]$Check,
    [switch]$NoWait,
    [int]$WaitHours = 36,
    [string]$Positions = "start,mid,end",
    [int]$Runs = 2,
    [int]$LoadBudget = 1800,
    [string]$Prof = "E:\tmp\grid16"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$py = "C:\Program Files\Python314\python.exe"
$S = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$SESS = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$PROF = $Prof
$log = "$SESS\queue5-needles.log"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

function Log([string]$m) {
    Add-Content -Path $log -Value $m -Encoding UTF8
    Write-Host $m
}

$marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "llama-server",
           "strata-q36.exe", "code_exec_2026-11-16.py", "serve.server",
           "apply_best_2026-11-16.py",
           "queue_step3plus_2026-11-16.ps1",
           "queue_llama_backfill_2026-11-16.ps1",
           "queue_tune_llama_2026-11-16.ps1",
           "queue_tune_strata_rest_2026-11-16.ps1",
           "queue_ladder_rest_2026-11-16.ps1",
           "queue_ladder_q4km_now_2026-11-16.ps1",
           "queue_iq4xs_tail_2026-11-16.ps1")
# Очереди 10 и 11 добавлены 16.11: они пишут профили maxwin, из которых здесь выбирается
# «новое окно» (Get-MaxWindow). Без их имён иглы просыпались бы в паузе между ступенями
# лесёнки и меряли по окну, которое ещё не зафиксировано. Цикла это не даёт: ни очередь 10,
# ни очередь 11 этого имени в своих метках не держат.

# Зонд - общий и инлайновый: дочерний powershell содержит текст запроса в своей командной
# строке и совпадает со всеми метками, то есть всегда даёт «занято» (мерка -
# stand_probe_2026-11-16.ps1 -SelfTest).
. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Get-StandBusy { Get-StandBusyCount -Marks $marks }

# Новое окно семейства: то же поле, что читает очередь 3, - иначе «новое окно» в своде и в
# съёмке игл разойдутся.
function Get-MaxWindow([string]$Fam) {
    $p = Join-Path $PROF "grid16-$Fam-maxwin.json"
    if (Test-Path $p) {
        try {
            $w = (Get-Content -Raw -Encoding UTF8 $p | ConvertFrom-Json).max_window
            if ($w) { return "$w" }
        } catch { }
    }
    return "160k"
}

function Get-CfgCtx([string]$Path) {
    try {
        $cfg = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
        $cargs = @($cfg.args)
        $i = [array]::IndexOf($cargs, "--max-context")
        if ($i -ge 0 -and ($i + 1) -lt $cargs.Count) { return [int]$cargs[$i + 1] }
    } catch { }
    return 0
}

function Get-NeedleCfg([string]$Fam, [string]$Win) {
    # Профиль выбирается по ФАКТИЧЕСКОМУ --max-context, а не по имени: порядок имён ставил
    # maxwin-профиль выше профиля окна, и игла "160k" снималась на контексте нового максимума
    # (замер probe_needle_cfg_maxwin_2026-11-17: 4 клетки на чужом контексте, 8 мер свод терял).
    # Оси победителя к этому моменту уже перенесены apply_best в профили окон.
    $want = [int]($Win -replace 'k$', '') * 1024
    foreach ($name in @("grid16-$Fam-$Win-L$Win.json", "grid16-$Fam-maxwin.json",
                        "grid16-$Fam-$Win.json")) {
        $p = Join-Path $PROF $name
        if (Test-Path -LiteralPath $p) {
            $ctx = Get-CfgCtx $p
            if ($ctx -eq $want) { return $p }
            Log "  профиль $name пропущен: --max-context $ctx, а окно $Win требует $want"
        }
    }
    return $null
}

if ($Check) {
    $fams = @("heretic-q5km", "kat-iq4xs", "huihui-q5km", "kat-q5km")
    Log "check: файл разобран, меток занятости $($marks.Count)"
    foreach ($f in $fams) {
        $new = Get-MaxWindow $f
        $wins = @("160k")
        if ($new -ne "160k") { $wins += $new }
        foreach ($w in $wins) {
            $cfg = Get-NeedleCfg $f $w
            Log ("check: {0} окно {1} профиль {2} ctx={3}" -f $f, $w,
                 $(if ($cfg) { Split-Path $cfg -Leaf } else { "НЕ НАЙДЕН" }),
                 $(if ($cfg) { Get-CfgCtx $cfg } else { 0 }))
        }
    }
    $n = Get-StandBusy
    Log "check: зонд занятости вернул $n (0 = стенд свободен, -1 = зонд не состоялся)"
    if ($n -lt 0) { exit 2 }
    exit 0
}

Log "=== очередь 5 старт $(Get-Date -Format 'HH:mm:ss') ==="
if (-not $NoWait) {
    $deadline = (Get-Date).AddHours($WaitHours)
    while ($true) {
        $busy = Get-StandBusy
        if ($busy -lt 0) { Log "зонд занятости не состоялся - идти вслепую нельзя"; exit 2 }
        if ($busy -eq 0) { break }
        if ((Get-Date) -gt $deadline) {
            Log "ожидание стенда исчерпано ($WaitHours ч), занято процессов: $busy"; exit 2
        }
        Start-Sleep -Seconds 180
    }
}
Log "стенд свободен $(Get-Date -Format 'HH:mm:ss')"

# Перенос подобранных осей в профили, которые читают иглы. rc=0 без строк APPLY означает,
# что best-файлов ещё нет (или оси уже в профилях) и иглы идут на табличных осях - это
# разводится в своде фильтром по tag. rc=2 - битой профиль, мерка не состоялась.
& $py -X utf8 "$S\apply_best_2026-11-16.py" *>> $log
$rcBest = $LASTEXITCODE
Log "[перенос best-осей] rc=$rcBest $(Get-Date -Format 'HH:mm:ss')"

$rcAll = 0
$port = 8191
foreach ($fam in @("heretic-q5km", "kat-iq4xs", "huihui-q5km", "kat-q5km")) {
    $wins = @("160k")
    $new = Get-MaxWindow $fam
    if ($new -ne "160k") { $wins += $new }
    foreach ($win in $wins) {
        $cfg = Get-NeedleCfg $fam $win
        if (-not $cfg) {
            Log "[иглы $fam $win] ПРОПУСК: профиль не найден ни под одним именем - мера не снята"
            if ($rcAll -eq 0) { $rcAll = 2 }
            continue
        }
        $outFile = "E:\tmp\needle-$fam-$win.jsonl"
        $stageLog = "$SESS\queue5-needle-$fam-$win.log"
        Log "[иглы $fam $win] $(Get-Date -Format 'HH:mm:ss') cfg=$(Split-Path $cfg -Leaf) port=$port -> $(Split-Path $outFile -Leaf)"
        & $py -X utf8 "$S\needle_run.py" --cfg $cfg --port "$port" `
            --positions $Positions --runs "$Runs" --max-tokens 64 --load-budget "$LoadBudget" `
            --out $outFile *> $stageLog
        $rc = $LASTEXITCODE
        Log "[иглы $fam $win] rc=$rc (лог $(Split-Path $stageLog -Leaf))"
        Get-Content $stageLog -Tail 2 | ForEach-Object { Log "  | $_" }
        if ($rc -eq 1 -and $rcAll -eq 0) { $rcAll = 1 } elseif ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }
        $port++
        Start-Sleep -Seconds 20
    }
}

& $py -X utf8 "$S\grid16_summary_2026-11-16.py" --md "$SESS\summary-five-columns-draft.md" *>> $log
Log "[свод] rc=$LASTEXITCODE"
Log "=== очередь 5 финал rc=$rcAll $(Get-Date -Format 'HH:mm:ss') ==="
exit $rcAll
