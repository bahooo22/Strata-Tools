@echo off
rem Парити резки mla_latent_attn (сеанс 18.12): чистый раскол на три .cuh части
rem (text-equiv 0 diffs), логиты обязаны быть бит-в-бит с базами head1deed (4096)
rem и probes (32768).
cd /d F:\tmp\build-nemotron-1217
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" run strata.exe mlasplit 4096 32768
echo RUN_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp head1deed mlasplit 4096
echo CMP4096_RC=%ERRORLEVEL%
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/nem_logits_parity_1218.py" cmp probes mlasplit 32768
echo CMP32768_RC=%ERRORLEVEL%
echo PARITY-MLA-SPLIT-DONE
exit /b 0