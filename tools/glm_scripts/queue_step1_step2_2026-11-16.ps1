# Очередь GPU на 16.11 после починки носителя: шаг 1 (повторы Q4_K_M) и strata-нога шага 2.
# Порядок задан приоритетом пользователя: сначала сетка на Q4_K_M, затем добор huihui/kat-q5km.
# Предохранитель 40 мин здесь - защита от зависания; критерий годности ступени лесенки (15 мин)
# включается на шаге 4.
# Запуск: powershell -NoProfile -ExecutionPolicy Bypass -File queue_step1_step2_2026-11-16.ps1
$Py = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py'
$Sess = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
Set-Location (Split-Path $Py)

python -X utf8 $Py --run heretic-q4km --legs strata,llama --tag repeat --keep-going --max-minutes 40 `
  2>&1 | Out-File -FilePath "$Sess\queue-step1-repeat-q4km.log" -Encoding utf8
Write-Output (">>> step1-repeat-q4km rc={0} {1:HH:mm:ss}" -f $LASTEXITCODE, (Get-Date))

python -X utf8 $Py --run huihui-q5km --legs strata --windows 80k,96k,128k,160k --tag retry-tokfix --keep-going --max-minutes 40 `
  2>&1 | Out-File -FilePath "$Sess\queue-step2-strata-huihui.log" -Encoding utf8
Write-Output (">>> step2-strata-huihui rc={0} {1:HH:mm:ss}" -f $LASTEXITCODE, (Get-Date))

python -X utf8 $Py --run kat-q5km --legs strata --tag retry-tokfix --keep-going --max-minutes 40 `
  2>&1 | Out-File -FilePath "$Sess\queue-step2-strata-katq5km.log" -Encoding utf8
Write-Output (">>> step2-strata-katq5km rc={0} {1:HH:mm:ss}" -f $LASTEXITCODE, (Get-Date))

python -X utf8 $Py --report 2>&1 | Out-File -FilePath "$Sess\queue-report.log" -Encoding utf8
Write-Output (">>> report rc={0} {1:HH:mm:ss}" -f $LASTEXITCODE, (Get-Date))
