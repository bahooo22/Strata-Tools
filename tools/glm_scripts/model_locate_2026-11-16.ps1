#Requires -Version 5.1
<#
    Где лежат модели сетки после передислокации, и смотрит ли носитель туда, где они есть.

    Основание: указание пользователя 19:1x - «я сейчас переношу модели (q4_k_m на hdd; iq4_xs coder
    на ssd)», затем «готово». Источники истины для путей НОСИТЕЛЬ, а не профили: профили
    E:\tmp\grid16\grid16-*.json генерируются из сетки семейств в grid16_run_2026-11-16.py
    (:87 D_MODELS, :106/:115/:124/:133/:145 "model"), поэтому правка .json без правки носителя
    дала бы замер по прежнему пути. Имена файлов извлекаются из текста самого носителя -
    ничего не хардкодится и не берётся из памяти.

    Что мерит:
      1. пять путей семейств, как их видит носитель (D_MODELS + относительные части), и живы ли они;
      2. обход указанных дисков по точным именам файлов - где модель реально лежит;
      3. MediaType и свободное место диска-носителя (правило «замеры только с SSD», 09.11:
         128k с HDD падал по таймауту чтения, а не по VRAM);
      4. вердикт: какие семейства готовы к съёмке без правки, какие требуют правки носителя,
         какие переехали на HDD и потому несопоставимы.

    Коды: 0 - все пять путей носителя живы; 1 - путь носителя битый, но файл найден на другом
    диске (нужна правка носителя); 2 - файл не найден ни на одном указанном диске.

    Вызов:  powershell -File model_locate_2026-11-16.ps1 [-Roots 'D:','E:','F:','G:'] [-Quiet]
    Ничего не правит и не запускает - только чтение.
#>
param(
    [string[]]$Roots = @('D:', 'E:', 'F:', 'G:', 'L:'),
    [switch]$Quiet
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Carrier = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py'
$SKIP = @('$RECYCLE.BIN', 'System Volume Information', 'Windows', 'Program Files',
          'Program Files (x86)', 'ProgramData', 'node_modules', '.git', '.venv', 'AppData')

function Header([string]$Text) { if (-not $Quiet) { Write-Host "`n=== $Text ===" } }

function Info([string]$Text) { if (-not $Quiet) { Write-Host "  $Text" } }

# --- 1. что видит носитель ---------------------------------------------------
Header 'пути семейств, как их читает носитель'
if (-not (Test-Path -LiteralPath $Carrier)) {
    Write-Host "  ОТКАЗ: нет носителя $Carrier"; exit 2
}
$ctext = Get-Content -LiteralPath $Carrier -Raw -Encoding UTF8
$rootMatch = [regex]::Match($ctext, 'D_MODELS\s*=\s*pathlib\.Path\(r"([^"]+)"\)')
if (-not $rootMatch.Success) {
    Write-Host '  ОТКАЗ: в носителе не найдена строка D_MODELS - мера не состоялась'; exit 2
}
$modelRoot = $rootMatch.Groups[1].Value
$packMatch = [regex]::Match($ctext, 'PACKS\s*=\s*pathlib\.Path\(r"([^"]+)"\)')
$packsRoot = if ($packMatch.Success) { $packMatch.Groups[1].Value } else { 'НЕ НАЙДЕН' }
Info ("корень моделей в носителе: {0} | корень пачек: {1}" -f $modelRoot, $packsRoot)

# Блок FAMILIES разбирается постранично: у семейства путь модели бывает и в виде
# D_MODELS / "подкаталог" / "файл", и абсолютным pathlib.Path(r"...") - с 16.11 heretic-q4km
# лежит на HDD вне D_MODELS, и прежний регистр ловил только первую форму (4 семейства из 5).
$blockM = [regex]::Match($ctext, '(?s)FAMILIES[^\r\n]*\{\r?\n(.*?)\r?\n\}')
if (-not $blockM.Success) {
    Write-Host '  ОТКАЗ: в носителе не найден блок FAMILIES - мера не состоялась'; exit 2
}
$block = $blockM.Groups[1].Value
$keys = @([regex]::Matches($block, '(?m)^    "([a-z0-9\-]+)":\s*\{'))
$fams = @()
for ($i = 0; $i -lt $keys.Count; $i++) {
    $from = $keys[$i].Index
    $to = if ($i -lt $keys.Count - 1) { $keys[$i + 1].Index } else { $block.Length }
    $slice = $block.Substring($from, $to - $from)
    $mm = [regex]::Match($slice, '"model"\s*:\s*(?:D_MODELS\s*/\s*"([^"]*)"\s*/\s*"([^"]*)"|pathlib\.Path\(r"([^"]*)"\))')
    if (-not $mm.Success) { Info ("  семейства {0}: модель не разобрана" -f $keys[$i].Groups[1].Value); continue }
    $path = if ($mm.Groups[1].Success) { Join-Path (Join-Path $modelRoot $mm.Groups[1].Value) $mm.Groups[2].Value }
            else { $mm.Groups[3].Value }
    $pm = [regex]::Match($slice, '"pack"\s*:\s*(?:PACKS\s*/\s*"([^"]*)"\s*/\s*"([^"]*)"|None)')
    $pack = if (-not $pm.Success) { 'НЕ РАЗОБРАНО' }
            elseif ($pm.Groups[1].Success) { $pm.Groups[1].Value, $pm.Groups[2].Value -join [IO.Path]::DirectorySeparatorChar }
            else { 'нет пачки (None)' }
    $fams += [pscustomobject]@{
        Family = $keys[$i].Groups[1].Value
        Path   = $path
        Name   = Split-Path $path -Leaf
        Pack   = $pack
    }
}
if ($fams.Count -eq 0) { Write-Host '  ОТКАЗ: в носителе не разобрано ни одного семейства'; exit 2 }
$broken = @($fams | Where-Object { -not (Test-Path -LiteralPath $_.Path) })
foreach ($f in $fams) {
    $ok = Test-Path -LiteralPath $f.Path
    $packOk = if ($f.Pack -notmatch 'tokenizer') { '-' } elseif (Test-Path -LiteralPath (Join-Path $packsRoot $f.Pack)) { 'есть' } else { 'НЕТ' }
    Info ("{0,-14} модель {1,-5} пачка {2,-5} {3}" -f $f.Family, $(if ($ok) { 'есть' } else { 'НЕТ' }), $packOk, $f.Path)
}

# --- 2. обход дисков по точным именам --------------------------------------
$wanted = @($fams | ForEach-Object { $_.Name } | Sort-Object -Unique)
Header ("обход дисков по {0} именам моделей" -f $wanted.Count)
$found = @{}
foreach ($r in $Roots) {
    if (-not (Test-Path -LiteralPath "$r\")) { Info ("диска {0} нет" -f $r); continue }
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push("$r\")
    $files = 0
    $t0 = Get-Date
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        foreach ($n in $wanted) {
            try { $hit = @([System.IO.Directory]::GetFiles($dir, $n)) } catch { $hit = @() }
            foreach ($h in $hit) {
                $files++
                if (-not $found.ContainsKey($n)) { $found[$n] = @() }
                $found[$n] += $h
            }
        }
        try { $subs = @([System.IO.Directory]::GetDirectories($dir)) } catch { $subs = @() }
        foreach ($s in $subs) {
            $leaf = Split-Path $s -Leaf
            if ($SKIP -contains $leaf) { continue }
            $stack.Push($s)
        }
    }
    Info ("{0,-4} файлов-совпадений {1,3}  за {2,5:N1} с" -f $r, $files, ((Get-Date) - $t0).TotalSeconds)
}

# --- 3. карта дисков: MediaType и свободное место ---------------------------
Header 'носители'
$disks = @{}
foreach ($r in ($Roots | Sort-Object -Unique)) {
    if (-not (Test-Path -LiteralPath "$r\")) { continue }
    $free = $null; $total = $null; $media = 'не измерено'; $friendly = ''
    # Win32_LogicalDisk с двойным слешом в фильтре (DeviceID='D:\\') не матчит ничего -
    # свободное место молча оставалось пустым. Берём объём из .NET DriveInfo, он не зависит
    # от WMI-фильтра и не требует прав.
    try {
        # У DriveInfo свойство DriveType принимает 'Fixed'/'Removable'/'Network' - прежний
        # фильтр по 'Ready' (это DriveState) не выполнялся никогда, и свободное место
        # печаталось как -1,0 ГиБ при живых дисках.
        $di = New-Object System.IO.DriveInfo("$r\")
        if ($di.DriveType -eq 'Fixed') { $free = $di.AvailableFreeSpace; $total = $di.TotalSize }
    } catch { }
    try {
        $part = Get-Partition -DriveLetter $r.TrimEnd(':') -ErrorAction Stop
        $disk = Get-Disk -Number $part.DiskNumber -ErrorAction Stop
        $pd = @(Get-PhysicalDisk -ErrorAction Stop | Where-Object { $_.FriendlyName -eq $disk.FriendlyName })
        if ($pd.Count -gt 0) { $media = [string]$pd[0].MediaType; $friendly = [string]$pd[0].FriendlyName }
        else { $media = "нет записи о '{0}' в Get-PhysicalDisk" -f $disk.FriendlyName }
    } catch { $media = 'Get-Partition недоступен' }
    $disks[$r] = [pscustomobject]@{ Media = $media; Free = $free; Total = $total; Model = $friendly }
    Info ("{0,-4} {1,-9} {2,-28} свободно {3,7:N1} ГиБ из {4,7:N1}" -f $r, $media, $friendly,
          $(if ($null -ne $free) { $free / 1GB } else { -1 }), $(if ($null -ne $total) { $total / 1GB } else { -1 }))
}

# --- 4. сличение: где каждая модель и что с этим делать ---------------------
Header 'вердикт по семействам'
$needFix = 0; $absent = 0
foreach ($f in $fams) {
    $hits = @($found[$f.Name])
    $curOk = Test-Path -LiteralPath $f.Path
    if ($curOk) {
        Info ("{0,-14} путь носителя жив: {1}" -f $f.Family, $f.Path)
        continue
    }
    if ($hits.Count -eq 0) {
        Info ("{0,-14} ФАЙЛ НЕ НАЙДЕН ни на одном из: {1}" -f $f.Family, ($Roots -join ' '))
        $absent++
        continue
    }
    $needFix++
    foreach ($h in $hits) {
        $i = Get-Item -LiteralPath $h
        $dl = $h.Substring(0, 2)
        $media = if ($disks.ContainsKey($dl)) { $disks[$dl].Media } else { '?' }
        Info ("{0,-14} лежит на {1,-4} {2,-4} {3,6:N2} ГиБ  {4:dd.MM HH:mm}" -f
              $f.Family, $dl, $media, ($i.Length / 1GB), $i.LastWriteTime)
        Info ("{0,-14}   путь: {1}" -f '', $h)
    }
    if ($hits.Count -gt 1) {
        Info ("{0,-14}   ВНИМАНИЕ: нашлось {1} копий - правку носителя делать по одному явному пути" -f '', $hits.Count)
    }
}

Write-Host ''
# Write-Host "строка" -f x НЕ форматирует (печатает литерал {0}) - оператор -f требует
# круглых сковок; в первом прогоне этот вывод и печатал «{0} семейств».
if ($absent -gt 0) {
    Write-Host ("=== ИТОГ: {0} семейств вообще не найдено - съёмка невозможна ===" -f $absent); exit 2
}
if ($needFix -gt 0) {
    Write-Host ("=== ИТОГ: {0} семейств требуют правки путей в носителе; остальные {1} живы ===" -f
                $needFix, ($fams.Count - $needFix))
    exit 1
}
Write-Host ("=== ИТОГ: все {0} путей носителя живы, правка не нужна ===" -f $fams.Count)
exit 0
