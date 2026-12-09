#!/usr/bin/env bash
# Почему pack_kit не увидел llama-бинарники: состав bin/ + следы шага раскладки в логе сборки.
set -u
ROOT="C:/Projects/Strata-3060Ti"
SLOG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
BL="$SLOG/build-kit-2026-11-12-rebuild.log"
PL="$SLOG/pack-kit-2026-11-12-rebuild.log"

echo "== A. dist/gpu-infer-kit/bin (что лежит и когда) =="
ls -l --time-style=long-iso "$ROOT/dist/gpu-infer-kit/bin" 2>&1 | head -20
echo "-- версия комплекта в dist:"
ls -1 "$ROOT/dist" | head -12

echo ""
echo "== B. шаг раскладки в логе сборки (UTF-8 с заменой) =="
python -X utf8 - "$BL" <<'PY'
import sys, pathlib, re
raw = pathlib.Path(sys.argv[1]).read_bytes()
for enc in ("utf-8", "cp866", "cp1251"):
    try:
        txt = raw.decode(enc)
        used = enc
        break
    except UnicodeDecodeError:
        continue
else:
    txt = raw.decode("utf-8", errors="replace"); used = "replace"
print(f"кодировка: {used}, байт: {len(raw)}")
lines = txt.splitlines()
pat = re.compile(r"bin|копир| расклад|llama|ggml|ОТКАЗ|ВНИМАНИЕ|готово|комплект", re.I)
hits = [(i + 1, l) for i, l in enumerate(lines) if pat.search(l)]
print(f"строк в логе: {len(lines)}, совпадений: {len(hits)}")
for i, l in hits[-40:]:
    print(f"{i}: {l[:190]}")
PY

echo ""
echo "== C. хвост лога упаковки =="
python -X utf8 - "$PL" <<'PY'
import sys, pathlib
raw = pathlib.Path(sys.argv[1]).read_bytes()
txt = None
for enc in ("utf-8", "cp866", "cp1251"):
    try:
        txt = raw.decode(enc); break
    except UnicodeDecodeError:
        continue
if txt is None:
    txt = raw.decode("utf-8", errors="replace")
lines = txt.splitlines()
print(f"строк: {len(lines)}")
for l in lines[-25:]:
    print("   " + l[:190])
PY
