@echo off
rem Парити переезда vhead_bitplane (сеанс 18.12): чистый git mv + правка пути в cmake,
rem логиты обязаны быть бит-в-бит с базой head1deed (4096).
cd /d F:\tmp\build-nemotron-1217
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" run strata.exe vheadmove4096 4096
echo RUN_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp head1deed vheadmove4096 4096
echo CMP_RC=%ERRORLEVEL%
echo PARITY-VHEAD-MOVE-DONE
exit /b 0