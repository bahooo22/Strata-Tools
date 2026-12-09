#!/usr/bin/env bash
# Зонд: рабочая форма вызова vcvars64.bat из Git Bash.
#
# Первая форма (cmd //c "call \"<bat>\" && set") провалилась: MSYS добавляет свои кавычки, и cmd
# получает вложенный литерал с кавычками внутри, а не имя файла - «не является внутренней или
# внешней командой», rc=1. Проверяю три обхода: bat-обёртка на диске, MSYS_NO_PATHCONV и
# MSYS2_ARG_CONV_EXCL. Мерка печатает rc и число непустых строк, потому что «пустой вывод» и
# «битая форма» - разные причины отказа.
VS='F:/Program Files/Microsoft Visual Studio/18/Professional'
WIN=$(printf '%s' "$VS/VC/Auxiliary/Build/vcvars64.bat" | tr '/' '\\')
D='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
WRAP='C:\\Projects\\Strata-3060Ti\\tmp\\vcvars-wrap.bat'
mkdir -p 'C:/Projects/Strata-3060Ti/tmp'
printf '@echo off\r\ncall "%s" >nul 2>&1\r\nset\r\n' "$WIN" > "$(cygpath -u "$WRAP")"

report() {  # $1=метка
  rc=$1; shift
  f=$1
  echo "--- $rc строк=$(grep -c . "$f" 2>/dev/null) INCLUDE=$(grep -c '^INCLUDE=' "$f" 2>/dev/null) размер=$(wc -c < "$f" 2>/dev/null) ---"
  grep -m1 '^PATH=' "$f" | cut -c1-60 | sed 's/^/    /'
}

cmd //c "$WRAP" > "$D/vc-a.txt" 2>&1; report "обёртка-bat rc=$?" "$D/vc-a.txt"
MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' cmd //c "call \"$WIN\" && set" > "$D/vc-b.txt" 2>&1
report "флаги MSYS rc=$?" "$D/vc-b.txt"
MSYS_NO_PATHCONV=1 cmd //c "\"$WIN\" && set" > "$D/vc-c.txt" 2>&1
report "прямой путь rc=$?" "$D/vc-c.txt"
