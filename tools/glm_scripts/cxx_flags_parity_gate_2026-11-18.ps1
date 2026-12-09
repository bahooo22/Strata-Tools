# Гейт паритета флагов компилятора по build.ninja дерева CMake + Ninja(MSVC).
# Причина появления (18.11): сравнение strata на пине 3cf03257f и strata на новой голове llama.cpp
# оказалось некорректным - в дереве build-api-v2 все 163 CXX-правила были собраны без /O2 /Ob2
# /DNDEBUG (host-C++ шёл с /Od), тогда как в пин-дереве 163 из 163 с ними; CUDA- и C-правила при этом
# совпадали. Мерка ниже ловит именно этот класс дефекта ДО измерения.
# CXX-правило = строка FLAGS с токеном -std:c++ (его вставляет CMake для каждого C++-файла).
# Возвраты: 0 паритет (каждое CXX-правило с /O2); 3 расхождение - измерение запрещено;
#           4 build.ninja не найден или не разобран - проверка не состоялась, а не «чисто».
# -Ref <дерево>: дополнительно сверить множества C- и CUDA-флагов с эталонным деревом.
param(
    [Parameter(Mandatory = $true)][string]$Tree,
    [string]$Ref = "",
    [switch]$Quiet
)

$ErrorActionPreference = "Stop"

function Get-FlagSets([string]$dir) {
    $ninja = Join-Path $dir "build.ninja"
    if (-not (Test-Path $ninja)) { return $null }
    $cxx = @(); $c = @(); $cu = @()
    foreach ($line in (Get-Content $ninja)) {
        if ($line -notmatch '^\s+FLAGS\s=\s(.*)$') { continue }
        $f = $matches[1]
        # nvcc-правила содержат --generate-code и форму -std=c++20 (через знак равенства); проверять их
        # первыми, иначе они попадают в host-классификацию и гейт молчит на пустом множестве CUDA-флагов.
        if ($f -match '--generate-code|-gencode') { $cu += $f }
        elseif ($f -match '-std:c\+\+') { $cxx += $f }
        elseif ($f -match '-std:c(11|17|23)\b') { $c += $f }
    }
    [pscustomobject]@{ cxx = $cxx; c = $c; cu = $cu }
}

function Summarize($s) {
    $total = @($s.cxx).Count
    $o2 = @($s.cxx | Where-Object { $_ -match '(^|\s)/O2(\s|$)' }).Count
    $ob2 = @($s.cxx | Where-Object { $_ -match '(^|\s)/Ob2(\s|$)' }).Count
    $nd = @($s.cxx | Where-Object { $_ -match '(^|\s)/DNDEBUG(\s|$)' }).Count
    $od = @($s.cxx | Where-Object { $_ -match '(^|\s)/Od(\s|$)' }).Count
    $cuSet = @($s.cu | Sort-Object -Unique)
    $cSet = @($s.c | Sort-Object -Unique)
    $cuO2 = @($s.cu | Where-Object { $_ -match '-Xcompiler=.?-O2' }).Count
    $std20 = @($s.cxx | Where-Object { $_ -match '-std:c\+\+20' }).Count
    [pscustomobject]@{
        cxx_total = $total; cxx_o2 = $o2; cxx_ob2 = $ob2; cxx_ndebug = $nd; cxx_od = $od; cxx_std20 = $std20
        c_rules = @($s.c).Count; c_distinct = $cSet.Count; c_sig = (($cSet -join "|"))
        cu_rules = @($s.cu).Count; cu_distinct = $cuSet.Count; cu_o2 = $cuO2; cu_sig = (($cuSet -join "|"))
    }
}

$s = Get-FlagSets $Tree
if ($null -eq $s -or (@($s.cxx).Count + @($s.c).Count + @($s.cu).Count) -eq 0) {
    Write-Host "ОТКАЗ МЕРКИ: в $Tree нет build.ninja с разбором FLAGS - проверка не состоялась"
    exit 4
}
$a = Summarize $s
$sigLen = if ($a.cu_sig) { (Get-FileHash -InputStream ([IO.MemoryStream]::new([Text.Encoding]::UTF8.GetBytes($a.cu_sig)))).Hash.Substring(0, 12) } else { "нет" }
if (-not $Quiet) {
    Write-Host ("дерево {0}" -f $Tree)
    Write-Host ("  CXX-правил: {0} (из них -std:c++20: {1}), с /O2: {2} /Ob2: {3} /DNDEBUG: {4} /Od: {5}" -f `
        $a.cxx_total, $a.cxx_std20, $a.cxx_o2, $a.cxx_ob2, $a.cxx_ndebug, $a.cxx_od)
    Write-Host ("  C-правил: {0} (уникальных наборов {1}); CUDA-правил: {2} (уникальных {3}, с -Xcompiler=-O2: {4}, подпись {5})" -f `
        $a.c_rules, $a.c_distinct, $a.cu_rules, $a.cu_distinct, $a.cu_o2, $sigLen)
}

$rc = 0
if ($a.cxx_total -eq 0 -or $a.cu_rules -eq 0) {
    Write-Host ("ОТКАЗ МЕРКИ: разобрано CXX {0}, CUDA {1} - классификация сломана, не «чисто»" -f $a.cxx_total, $a.cu_rules)
    exit 4
}
if ($a.cxx_o2 -ne $a.cxx_total) {
    Write-Host ("РАСХОЖДЕНИЕ: {0} из {1} CXX-правил без /O2 - host-C++ собран без оптимизации, сравнивать нельзя" -f ($a.cxx_total - $a.cxx_o2), $a.cxx_total)
    $rc = 3
}
if ($a.cu_o2 -ne $a.cu_rules) {
    Write-Host ("РАСХОЖДЕНИЕ: {0} из {1} CUDA-правил без -Xcompiler=-O2" -f ($a.cu_rules - $a.cu_o2), $a.cu_rules)
    $rc = 3
}

if ($Ref -ne "") {
    $sr = Get-FlagSets $Ref
    if ($null -eq $sr) { Write-Host "ОТКАЗ МЕРКИ: эталон $Ref не разбирается"; exit 4 }
    $b = Summarize $sr
    foreach ($k in @("c_sig", "cu_sig")) {
        if ($a.$k -ne $b.$k) {
            Write-Host ("РАСХОЖДЕНИЕ: набор флагов {0} не совпадает с эталоном ({1} правил против {2})" -f $k, $a.($k.Replace('_sig', '_rules')), $b.($k.Replace('_sig', '_rules')))
            $rc = 3
        } elseif (-not $Quiet) { Write-Host ("  {0}: совпадает с эталоном побайтово" -f $k) }
    }
    if ($a.cxx_total -ne $b.cxx_total -and -not $Quiet) {
        Write-Host ("  внимание: число CXX-правил {0} против {1} в эталоде - составы таргетов различаются" -f $a.cxx_total, $b.cxx_total)
    }
}

if (-not $Quiet -and $rc -eq 0) { Write-Host "паритет флагов: зелёный" }
exit $rc
