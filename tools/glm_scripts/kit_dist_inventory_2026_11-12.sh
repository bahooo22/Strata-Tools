#!/usr/bin/env bash
# O. Read-only инвентарь раскладки комплекта перед тем, как просить ОДНО подтверждение на перекладку.
#    Вопрос #338: канон §4.4 зовёт комплект dist/gpu-infer-kit, а упаковщик 12.11 написал его в
#    dist/stage/gpu-infer-kit (дефолт pack_kit.ps1), и в dist/gpu-infer-kit осталась смесь прежних
#    прогонов. Удалять или перезаписывать гигабайты вне дерева по этой мерке НЕЛЬЗЯ - она только
#    считает байты, чтобы подтверждение было с цифрами.
set -u
R="C:/Projects/Strata-3060Ti"
echo "== df /c (путь MSYS, литерал C: печатает пусто) =="
df -B1 /c | tail -1 | awk '{printf "  свободно %.2f ГБ, занято %.2f ГБ\n", $4/1e9, $3/1e9}'

echo
echo "== каталоги dist/ с размерами и числом файлов =="
for d in "$R"/dist/*/; do
  n=$(find "$d" -type f 2>/dev/null | wc -l); rc=$?
  b=$(du -sb "$d" 2>/dev/null | cut -f1)
  printf '  %-56s %6s файлов  %14s байт  (find rc=%s)\n' "${d#$R/}" "${n:-?}" "${b:-?}" "$rc"
done

echo
echo "== архивы комплекта =="
for z in "$R"/dist/*.zip; do
  printf '  %-56s %14s  %s\n' "$(basename "$z")" "$(stat -c %s "$z")" "$(stat -c %y "$z" | cut -d. -f1)"
done

echo
echo "== чем отличаются живые деревья (канон vs то, что написал упаковщик) =="
for pair in "gpu-infer-kit:stage/gpu-infer-kit" ; do
  a="$R/dist/${pair%%:*}"; b="$R/dist/${pair##*:}"
  echo "  $a <-> $b"
  for f in build-measure.json elf-proof.json README.md START.bat bin/strata-q36.exe bin/ggml-cuda.dll; do
    sa=$( [ -e "$a/$f" ] && stat -c %s "$a/$f" 2>/dev/null || echo - )
    sb=$( [ -e "$b/$f" ] && stat -c %s "$b/$f" 2>/dev/null || echo - )
    ha=$( [ -f "$a/$f" ] && certutil -hashfile "$a/$f" SHA256 2>/dev/null | sed -n 2p || echo - )
    hb=$( [ -f "$b/$f" ] && certutil -hashfile "$b/$f" SHA256 2>/dev/null | sed -n 2p || echo - )
    same=$([ "$ha" = "$hb" ] && echo ОДИН || echo РАЗНЫЕ)
    printf '    %-22s %-14s | %-14s  %s\n' "$f" "${sa:-нет}" "${sb:-нет}" "$same"
  done
done
