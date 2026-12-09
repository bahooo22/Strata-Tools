param(
    [string]$Build = 'F:\tmp\sync1622-build-strata',
    [string]$Tag = 'grid16-pin-postreboot',
    [string]$Combos = '256|8,256|8'
)
# Контрольный прогон после перезагрузки 19.11: клетка kat-iq4xs 160k, combo 256|8.
# Вызов без параметров - пин sync1622 дважды (первая точка холодная, вторая тёплая);
# параметрами можно переснять любую сборку в том же состоянии машины.
$ErrorActionPreference = 'Stop'

$Glm = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm'
$OutDir = Join-Path $Glm '2026-11-19_session'
$Script = Join-Path $Glm 'scripts\grid16_run_2026-11-16.py'
$Log = Join-Path $OutDir "postreboot-run-$Tag.log"
$Err = Join-Path $OutDir "postreboot-run-$Tag.err"

# Сборку передаём переменной окружения: файл E:\tmp\grid16\build-dir.txt смотрит на sync1636,
# а env его перебивает (тот же вход, что у вчерашней пары grid16-pin-mq16-1).
$env:STRATA_BUILD_DIR = $Build

# Второй носитель пути - не трогаем: здесь важен только exe движка.
# $Args - автоматическая переменная области видимости скрипта, поэтому аргументы называются $PyArgs.
$PyArgs = @('-X', 'utf8', $Script, '--run', 'kat-iq4xs', '--legs', 'strata', '--windows', '160k',
            '--tune', '--tune-combos', $Combos, '--tag', $Tag)

$Proc = Start-Process -FilePath 'python' -ArgumentList $PyArgs -WorkingDirectory $OutDir -RedirectStandardOutput $Log -RedirectStandardError $Err -WindowStyle Hidden -PassThru
Write-Output "pid=$($Proc.Id)"
Write-Output "log=$Log"
Write-Output "build=$env:STRATA_BUILD_DIR"
