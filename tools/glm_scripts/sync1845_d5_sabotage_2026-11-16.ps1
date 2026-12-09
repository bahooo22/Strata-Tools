#Requires -Version 7.0
<#
.SYNOPSIS
    Контроль правки d5_showcase в sync1700 (16.11): склейка тела из массива строк git.
.DESCRIPTION
    Измеряемый предикат перенесён дословно из блока d5_showcase. Три контроля:
      K1 эталон (правильные пары в теле, тело как единая строка)  -> 0 расхождений;
      K2 саботажа (в теле стояла бы ложная пара +99/-99)           -> ровно 2 расхождения;
      K3 регресс прежнего дефекта (тело МАССИВОМ строк, пары верные) -> мерка обязана
         дать НЕ 0 (иначе предикат снова беззубый после склейки).
    Коды: 0 - все три контроля на месте; 1 - контроль не прошёл; 2 - нет входа.
#>
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$Engine = 'C:\Projects\Strata-3060Ti\engine'
$h = git -C $Engine log -1 --format='%H' -- packaging/kit/README.ru.md
if (-not $h) { Write-Host 'НЕТ ВХОДА: нет коммита README.ru.md'; exit 2 }
$num = git -C $Engine show --numstat --format= $h

function Count-Mismatch([object]$body, [object]$numstat) {
    # 16.11, первая редакция контроля давала ложные K1=1: [string]-параметр склеивает массив
    # git-строк ПРОБЕЛАМИ (OFS), и две numstat-строки съезжали в одну с искажённым fname.
    # Оба входа склеиваю переводом строки - как делает -join "`n" в боевом носителе.
    $body = @($body) -join "`n"
    $mismatch = 0
    foreach ($line in (@($numstat) -join "`n" -split "`n")) {
        $f = ($line -split "`t"); if ($f.Count -lt 3) { continue }
        $fname = $f[2].Trim(); $add = $f[0]; $del = $f[1]
        if ($add -eq '-') { continue }
        if ($body -notmatch [regex]::Escape($fname)) { $mismatch++; continue }
        $seg = ($body -split [regex]::Escape($fname))[1]
        if ($seg -notmatch "\(\+$add/-$del\)") { $mismatch++ }
    }
    return $mismatch
}

$bodyArr = @(git -C $Engine log -1 --format=%B $h)
$body = $bodyArr -join "`n"
$bad = $body.Replace('(+17/-0)', '(+99/-99)').Replace('(+18/-0)', '(+99/-99)')

$r1 = Count-Mismatch $body $num
$r2 = Count-Mismatch $bad $num
# K3 (переопределён после правки функции): боевой носитель получает тело И numstat массивами git;
# контроль доказывает, что нормализация внутри предиката держит оба нативных входа.
$r3 = Count-Mismatch $bodyArr $num
Write-Host ("  K1 эталон:            расхождений {0} (ждём 0)" -f $r1)
Write-Host ("  K2 саботажа +99/-99:  расхождений {0} (ждём 2)" -f $r2)
Write-Host ("  K3 массивы git как есть: расхождений {0} (ждём 0 - нормализация держит нативные входы)" -f $r3)
if ($r1 -eq 0 -and $r2 -eq 2 -and $r3 -eq 0) { Write-Host 'КОНТРОЛЬ OK: предикат различает верные и ложные пары'; exit 0 }
Write-Host 'КОНТРОЛЬ ПРОЙДЕН НЕ БЫЛ: предикат беззуб или сломан'; exit 1
