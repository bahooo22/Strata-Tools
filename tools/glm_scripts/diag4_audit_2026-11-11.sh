#!/usr/bin/env bash
# Четвёртая диагностика: покрытие §4.5 мер, которые сводный аудит не меряет вовсе
# (копии описания комплекта в оба форка, файлы помощницы в коммите, битый вход,
# 5 классов железа, написание флага dry-run). Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
L="$P/llama.cpp"
E="$P/engine"
KIT="$P/harness/kit"
OUT='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/diag4-audit-2026-11-11.txt'
: > "$OUT"
say() { printf '%s\n' "$*" >> "$OUT"; }

say "########## A. файлы помощницы закоммичены в Strata?"
for f in packaging/make_share_bundle.py tools/test_make_share_bundle.py docs/share-bundle.md docs/share-bundle.ru.md; do
  printf '%-46s tracked=' "$f" >> "$OUT"
  git -C "$E" ls-files --error-unmatch "$f" >/dev/null 2>&1 && say "да" || say "НЕТ"
done
say "--- untracked в engine (верхний уровень интересующий комплект)"
git -C "$E" status --short | grep -Ei "packaging|share-bundle|kit" | head -20 >> "$OUT"

say ""
say "########## B. копии описания комплекта в оба форка"
for d in "$E/packaging/kit" "$L/bench-3060ti/kit"; do
  printf '%-50s ' "$d" >> "$OUT"
  if [ -d "$d" ]; then say "есть, файлов=$(ls -1 "$d" | wc -l)"; else say "НЕТ"; fi
done
say "--- что лежит в bench-3060ti"
ls -1 "$L/bench-3060ti" >> "$OUT" 2>&1
say "--- что лежит в engine/packaging"
ls -1 "$E/packaging" >> "$OUT" 2>&1

say ""
say "########## C. написание флага dry-run в START.bat"
grep -n -i "dry" "$KIT/START.bat" >> "$OUT" 2>&1
grep -n -i "dry\|DryRun" "$KIT/start.ps1" | head -10 >> "$OUT"

say ""
say "########## D. битый вход: три случая из §4.5"
python -X utf8 "$KIT/recommend.py" --gguf 'Z:/no-such-model.gguf' > /tmp/d1.log 2>&1; say "recommend несуществующий gguf rc=$? вывод: $(tail -n 1 /tmp/d1.log)"
printf 'не gguf вовсе' > /tmp/fake.gguf
python -X utf8 "$KIT/recommend.py" --gguf /tmp/fake.gguf > /tmp/d2.log 2>&1; say "recommend gguf без мета rc=$? вывод: $(tail -n 1 /tmp/d2.log)"
python -X utf8 "$KIT/detect.py" --fake-config /tmp/no-such-fake.json > /tmp/d3.log 2>&1; say "detect fake-файл отсутствует rc=$? вывод: $(tail -n 1 /tmp/d3.log)"
say "--- какие fake-классы есть в selftest detect"
grep -n "fake" "$KIT/detect.py" | head -20 >> "$OUT"
say "--- контрольные классы в selftest"
grep -nE "8192|16384|24576|32768|6144|class " "$KIT/detect.py" | head -20 >> "$OUT"

say ""
say "########## E. gdn: есть ли в kit-all раздельный gdn_scan и дамп состояния"
for m in gdn_scan STRATA_Q36_DUMP_STATE super_chunk; do
  printf '%-26s kit-all=' "$m" >> "$OUT"
  n=$(git -C "$E" grep -c "$m" kit-all -- src/qwen35/q36_engine.cu 2>/dev/null | head -1)
  say "${n:-0}"
done
say "--- main (для сравнения)"
for m in gdn_scan STRATA_Q36_DUMP_STATE super_chunk; do
  printf '%-26s main=' "$m" >> "$OUT"
  n=$(git -C "$E" grep -c "$m" main -- src/qwen35/q36_engine.cu 2>/dev/null | head -1)
  say "${n:-0}"
done

say ""
say "########## F. kit/run в dist: есть ли он в zip-манифесте и кто его создал"
ls -1 "$P/dist" >> "$OUT" 2>&1
say "--- время создания дерева и recommend.json"
stat -c '%y %n' "$P/dist/gpu-infer-kit-kitall/kit/run/recommend.json" "$P/dist/gpu-infer-kit-kitall.zip" >> "$OUT" 2>&1
say "--- что внутри kit/run в исходнике комплекта (harness)"
head -8 "$KIT/run/recommend.json" >> "$OUT" 2>&1

cat "$OUT"
