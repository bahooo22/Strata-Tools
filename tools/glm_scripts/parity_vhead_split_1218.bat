@echo off
rem Парити резки vhead_bitplane (сеанс 18.12): чистый перенос текста (EQUIV OK 0 diffs),
rem логиты обязаны быть бит-в-бит: 4096 - база head1deed, 32768 - база probes.
cd /d F:\tmp\build-nemotron-1217
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" run strata.exe vheadsplit 4096 32768
echo RUN_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp head1deed vheadsplit 4096
echo CMP1_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp probes vheadsplit 32768
echo CMP2_RC=%ERRORLEVEL%
echo PARITY-VHEAD-SPLIT-DONE
exit /b 0