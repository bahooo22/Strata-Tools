<#
  Проба «_prefill упирается в вытеснение модели из page cache_ (задача #33, 19.11).

  Смысл: точка 160k на пин- exe дала 596.5 pp вместо 924.5 при тех же тактах
  (медиана SM 1890 / MEM 7801 в корзине util>90 % совпадает в быстрой и медленной точках).
  Значит узел не в часах. Кандидат: Strata держит expert-arena в host RAM и при нехватке
  страниц читает gguf с диска прямо во время prefill (re-read factor из 08.11). Мера
  разводит три причины отказа: процесс не найден, диск не найден, счётчик не читается.

  Режимы:
    -SelfTest    саботаж-контроль (заведомо absent-имена обязаны дать ABSENT, а не 0)
    по умолчанию снимает окно счётчиков и печатает пик/среднее за секунду
  Возврат: 0 - проба снята; 2 - нет счётчиков/инструмента; 3 - саботаж-контроль красных.
#>
[CmdletBinding()]
param(
    [int] $Seconds = 30,
    [string] $ProcName = "strata-q36",
    [string] $Out = "",
    [switch] $SelfTest
)

$ErrorActionPreference = "Stop"

function Get-DiskRead {
    $disk = @(Get-CimInstance -ClassName Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name='_Total'" -ErrorAction SilentlyContinue)
    if ($disk.Count -eq 0) { return @{ state = "no-counter"; bytes = $null } }
    $r = $disk[0]
    $media = @(Get-CimInstance -ClassName Win32_DiskDrive -ErrorAction SilentlyContinue |
        Where-Object { $_.MediaType -eq "Fixed hard disk media" } | Measure-Object).Count
    if ($media -eq 0) { $media = "нет" }
    return @{ state = "ok"; bytes = [int64]$r.DiskReadBytesPersec; media = $media }
}

function Get-ProcIo([string] $name) {
    $p = @(Get-CimInstance -ClassName Win32_PerfFormattedData_PerfProc_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "$name*" })
    if ($p.Count -eq 0) { return @{ state = "absent"; read = $null; hardfault = $null } }
    $sumRead = 0L; $sumFault = 0L; $maxRss = 0L
    foreach ($x in $p) {
        $sumRead += [int64]$x.IOReadBytesPersec
        $sumFault += [int64]$x.PageFaultsPersec
        if ([int64]$x.WorkingSetPrivate -gt $maxRss) { $maxRss = [int64]$x.WorkingSetPrivate }
    }
    return @{ state = "ok"; read = $sumRead; hardfault = $sumFault; rss = $maxRss; count = $p.Count }
}

function Get-Memory {
    $m = @(Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Memory -ErrorAction SilentlyContinue)
    if ($m.Count -eq 0) { return @{ state = "no-counter" } }
    $x = $m[0]
    return @{ state = "ok"; availGiB = [math]::Round($x.AvailableMBytes / 1024.0, 2)
              cacheGiB = [math]::Round($x.CacheMBytes / 1024.0, 2)
              pagesIn = [int64]$x.PagesInputPersec }
}

if ($SelfTest) {
    $fail = 0
    $a = Get-ProcIo "net-takogo-processa"
    Write-Host ("саботаж процесс: state={0} read={1}" -f $a.state, $a.read)
    if ($a.state -ne "absent" -or $null -ne $a.read) { Write-Host "ПРОВАЛ: absent-имя дало не ABSENT"; $fail = 1 }
    $d = Get-DiskRead
    Write-Host ("диск: state={0} read/с={1} фикс. дисков={2}" -f $d.state, $d.bytes, $d.media)
    if ($d.state -eq "no-counter") { Write-Host "ПРОВАЛ: счётчик _Total не читается - проба слепая"; $fail = 1 }
    if ($null -ne $d.bytes -and $d.bytes -lt 0) { Write-Host "ПРОВАЛ: отрицательный поток"; $fail = 1 }
    $mem = Get-Memory
    Write-Host ("память: state={0} avail={1} ГиБ cache={2} ГиБ pages_in/с={3}" -f $mem.state, $mem.availGiB, $mem.cacheGiB, $mem.pagesIn)
    if ($mem.state -ne "ok") { Write-Host "ПРОВАЛ: счётчики памяти не читаются"; $fail = 1 }
    if ($fail -eq 0) { Write-Host "саботаж-контроль: зелёный" }
    exit $fail
}

$sample = New-Object System.Collections.Generic.List[string]
$peakDisk = 0L; $sumDisk = 0L; $nDisk = 0
$peakProc = 0L; $sumProc = 0L; $nProc = 0
$peakFault = 0L
$mem0 = Get-Memory
Write-Host ("до окна: avail={0} ГиБ cache={1} ГиБ pages_in/с={2}" -f $mem0.availGiB, $mem0.cacheGiB, $mem0.pagesIn)
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $Seconds) {
    $d = Get-DiskRead
    $p = Get-ProcIo $ProcName
    $line = "{0:HH:mm:ss} disk={1} proc={2}" -f (Get-Date),
        $(if ($d.state -eq "ok") { $d.bytes } else { $d.state }),
        $(if ($p.state -eq "ok") { "$($p.read) Б/с, faults $($p.hardfault), rss $([math]::Round($p.rss/1GB,2)) ГиБ x$($p.count)" } else { $p.state })
    $sample.Add($line)
    if ($d.state -eq "ok") { if ($d.bytes -gt $peakDisk) { $peakDisk = $d.bytes }; $sumDisk += $d.bytes; $nDisk++ }
    if ($p.state -eq "ok") {
        if ($p.read -gt $peakProc) { $peakProc = $p.read }
        $sumProc += $p.read; $nProc++
        if ($p.hardfault -gt $peakFault) { $peakFault = $p.hardfault }
    }
    Start-Sleep -Seconds 1
}
$mem1 = Get-Memory
Write-Host ("после окна: avail={0} ГиБ cache={1} ГиБ pages_in/с={2}" -f $mem1.availGiB, $mem1.cacheGiB, $mem1.pagesIn)
Write-Host ("диск: пик {0:N0} Б/с, среднее {1:N0} Б/с по {2} сэмлам" -f $peakDisk, $(if ($nDisk) { $sumDisk / $nDisk } else { 0 }), $nDisk)
Write-Host ("процесс {3}: пик чтения {0:N0} Б/с, среднее {1:N0} Б/с, пик жёстких faults/с {2:N0}" -f `
    $peakProc, $(if ($nProc) { $sumProc / $nProc } else { 0 }), $peakFault, $ProcName)
Write-Host ("вывод: если disk-пик совпадает с nonzero hardfault при живом процессе - страница модели вытеснена и prefill читает gguf")
if ($Out -ne "") {
    New-Item -ItemType Directory -Force -Path (Split-Path $Out) | Out-Null
    Set-Content -LiteralPath $Out -Value $sample -Encoding UTF8
    Write-Host ("сэмпы записаны: $Out")
}
if ($nDisk -eq 0) { Write-Host "ОТКАЗ: ни одного диска не снято"; exit 2 }
exit 0
