@echo off
rem Мерж-гейт tests (сеанс 19.12): лёгкие шаги tools/check на worktree wt-merge-1218.
rem Ожидаемый код: CHECK_RC=0 - все выбранные шаги passed/skipped без failed.
cd /d C:\Projects\Strata-3060Ti\tmp\wt-merge-1218
python tools/check --only py-tests,py-tools,py-serve,docs --keep --json F:\tmp\build-merge-1218\check-py.json
echo CHECK_RC=%ERRORLEVEL%
echo CHECK-PY-DONE
exit /b 0