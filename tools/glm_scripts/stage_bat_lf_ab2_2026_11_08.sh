#!/bin/bash
# A/B мерка дефекта разбора батника (второе исполнение). Первая редакция молчала в обеих
# ветках: вырезала лесенку по индексу подстроки ":point" и получала битый файл, то есть
# не отличала «дефекта нет» от «мерка не работала». Здесь правка построчная, структура
# (rem-шапка, if с блоком, метка :point, переносы кареткой) сохранена, и есть положительный
# контроль: CRLF-копия обязана напечатать строку с --engine llama, иначе вердикт МЕРКА НЕ РАБОТАЕТ.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
D="E:/tmp/bat-ab"
SRC="C:/Projects/Strata-3060Ti/harness/scripts/run-stock-llama-gpu.bat"

python - "$SRC" "$D" <<'PY'
import pathlib, sys
src, d = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
lines = src.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
out = []
for ln in lines:
    s = ln.strip()
    if s.startswith('set "PY='):
        out.append('set "PY=echo"'); continue
    if s.startswith('set "GATE='):
        out.append('set "GATE=echo"'); continue
    if s.startswith("call :point ") and not s.startswith("call :point 65536"):
        continue                      # лесенку режем до одной точки
    if s == "if errorlevel 1 exit /b 1":
        out.append("if errorlevel 1 exit /b 1"); continue
    out.append(ln)
txt = "\n".join(out)
(d / "lf.bat").write_bytes(txt.replace("\r\n", "\n").encode("utf-8"))
(d / "crlf.bat").write_bytes(txt.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
for n in ("lf.bat", "crlf.bat"):
    raw = (d / n).read_bytes()
    print(n, "байт=", len(raw), "CRLF=", raw.count(b"\r\n"), "одиночных LF=",
          raw.count(b"\n") - raw.count(b"\r\n"), "строк=", raw.decode("utf-8").count("\n") + 1)
PY

for v in crlf lf; do
  echo
  echo "===== прогон $v.bat 65536 190000 ====="
  cmd.exe //c "E:\\tmp\\bat-ab\\$v.bat 65536 190000" > "E:/tmp/bat-ab/$v.out" 2>&1
  echo "rc=$?"
  cat "E:/tmp/bat-ab/$v.out"
done

echo
echo "===== контроль ====="
for v in crlf lf; do
  if grep -q -- "--engine llama" "E:/tmp/bat-ab/$v.out"; then v_ok="ДА"; else v_ok="НЕТ"; fi
  if grep -qE "не распознано|not recognized" "E:/tmp/bat-ab/$v.out"; then bad="ЕСТЬ"; else bad="нет"; fi
  echo "  $v: строка запуска напечатана=$v_ok, команд-обрывков=$bad"
done
