#!/bin/bash
# Куда ведёт junction C:\Projects\Strata-3060Ti и где репозиторий витринных docs.
echo "== reparse C:\\Projects\\Strata-3060Ti =="
cmd //c "dir /a C:\\Projects" 2>&1 | sed -n '1,40p'
echo
echo "== sync_docs.bat =="
cat "C:/Projects/Strata-3060Ti/docs/sync_docs.bat" 2>&1 | head -40
echo
echo "== кандидаты репозитория docs на E: =="
ls -d "E:/eXample/Documents/Source/Github/Strata-3060Ti" 2>&1
ls -d "E:/eXample/Documents/Source/Github"/*/ 2>&1 | head -30
