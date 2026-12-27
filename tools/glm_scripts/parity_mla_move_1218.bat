@echo off
rem Парити переезда mla_latent_attn (сеанс 18.12): чистый git mv трёх файлов + правки
rem путей в четырёх cmake-файлах; ни один из них не входит в эту сборку, логиты обязаны
rem остаться бит-в-бит с базой head1deed (4096).
cd /d F:\tmp\build-nemotron-1217
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" run strata.exe mlamove4096 4096
echo RUN_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp head1deed mlamove4096 4096
echo CMP_RC=%ERRORLEVEL%
echo PARITY-MLA-MOVE-DONE
exit /b 0