#!/bin/bash
# Где живут docs и harness: junctions, репозиторий harness, его статус и отслеживаемые файлы.
R="C:/Projects/Strata-3060Ti"
echo "== ls -la корня стенда =="
ls -la "$R" 2>&1 | head -40
echo
echo "== git -C harness status -sb =="
git -C "$R/harness" status -sb 2>&1 | head -40
echo
echo "== git -C harness tip =="
git -C "$R/harness" log --oneline -6 2>&1
echo
echo "== git -C harness ls-files (первые 40) =="
git -C "$R/harness" ls-files 2>&1 | head -40
echo
echo "== есть ли docs внутри harness =="
ls -d "$R/harness/docs" 2>&1
