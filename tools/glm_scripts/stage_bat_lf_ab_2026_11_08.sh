#!/bin/bash
# A/B мерка дефекта разбора батника: один и тот же run-stock-llama-gpu.bat, две копии
# (переводы только LF против CRLF), а вместо python и powershell-гейта — echo, чтобы ничего
# не загружалось и не трогало GPU. Если LF-копия печатает команды-обрывки или теряет строку
# запуска, а CRLF-копия печатает ровную команду — дефект в окончаниях строк.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
D="E:/tmp/bat-ab"
mkdir -p "$D"
SRC="C:/Projects/Strata-3060Ti/harness/scripts/run-stock-llama-gpu.bat"

python - "$SRC" "$D" <<'PY'
import pathlib, sys
src, d = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
txt = src.read_text(encoding="utf-8")
# обезвреживаем внешние вызовы: гейт и python становятся echo
txt = txt.replace('set "PY=C:\\Projects\\Strata-3060Ti\\engine\\.venv\\Scripts\\python.exe"',
                  'set "PY=echo"')
txt = txt.replace('set "GATE=powershell -NoProfile -ExecutionPolicy Bypass -File '
                  'C:\\Projects\\Strata-3060Ti\\harness\\scripts\\gate_ram.ps1"', 'set "GATE=echo"')
# лесенку из 5 окон режем до одной точки, чтобы мерка была быстрой
cut = txt.find("call :point 81920")
txt = txt[:cut] + "exit /b 0\n" + txt[txt.find(":point"):] + "\n"
(d / "lf.bat").write_bytes(txt.replace("\r\n", "\n").encode("utf-8"))
(d / "crlf.bat").write_bytes(txt.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
for n in ("lf.bat", "crlf.bat"):
    raw = (d / n).read_bytes()
    print(n, "байт=", len(raw), "CRLF=", raw.count(b"\r\n"), "одиночных LF=",
          raw.count(b"\n") - raw.count(b"\r\n"))
PY

for v in lf crlf; do
  echo
  echo "===== прогон $v.bat 65536 190000 ====="
  cmd.exe //c "E:\\tmp\\bat-ab\\$v.bat 65536 190000" 2>&1
  echo "rc=$?"
done
