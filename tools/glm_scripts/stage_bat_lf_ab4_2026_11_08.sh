#!/bin/bash
# A/B #267, способ 3: вызов ровно так, как это делает очередь (этап E в
# glm/2026-11-08_session/gpu_queue_2026-11-08.sh:67):
#     MAXT=256 TAG=stock-gpu-256 cmd //c "$HARNESS\\run-stock-llama-gpu.bat" > log 2>&1
# Прежняя A/B (bat-lf-ab3) гоняла через powershell cmd /c и не воспроизвела мусор - вывод
# был «LF не при чём», но способ вызова отличался от виновника. Здесь сравниваются
# одинаковые dry-run-файлы (сервер НЕ запускается) двумя формами: с аргументами и лесенкой,
# при заданных MAXT/TAG и редиректом stdout+stderr в файл, как в очереди.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/bat-lf-ab4.txt"
exec > "$OUT" 2>&1

echo "===== сборка сухих копий (если уже есть - пересобрать так же) ====="
python - <<'PY'
import pathlib
src = pathlib.Path(r'C:\Projects\Strata-3060Ti\harness\scripts\run-stock-llama-gpu.bat')
d = pathlib.Path(r'E:\tmp\bat-ab')
text = src.read_bytes().decode('utf-8')
out = []
for ln in text.split('\n'):
    if ln.startswith('%GATE% 24'):
        ln = 'echo GATE_CALL: ' + ln
    elif ln.startswith('"%PY%" "%SP%"'):
        ln = 'echo RUN_CALL: ' + ln
    elif ln.startswith('echo === stock llama GPU'):
        ln = 'echo POINT_HEADER ctx=%1 chars=%2'
    out.append(ln)
body = '\n'.join(out)
lf = body.encode('utf-8')
crlf = body.replace('\n', '\r\n').encode('utf-8')
(d / 'drun-lf.bat').write_bytes(lf)
(d / 'drun-crlf.bat').write_bytes(crlf)
print(f"lf:   байт={len(lf)} CRLF={lf.count(b'\r\n')} LF-only={lf.count(b'\n') - lf.count(b'\r\n')}")
print(f"crlf: байт={len(crlf)} CRLF={crlf.count(b'\r\n')} LF-only={crlf.count(b'\n') - crlf.count(b'\r\n')}")
print("реальных запусков не осталось:", 'echo RUN_CALL: "%PY%"' in body)
PY

echo
echo "===== прогон 1: форма очереди, ТОЧКА С АРГУМЕНТАМИ ====="
for v in crlf lf; do
  echo "##### $v #####"
  MAXT=256 TAG=stock-gpu-256 cmd //c "E:\\tmp\\bat-ab\\drun-$v.bat 98304 260000" > /e/tmp/bat-ab/q1-$v.txt 2>&1
  echo "rc=$?"
  tr -d '\r' < /e/tmp/bat-ab/q1-$v.txt
done

echo
echo "===== прогон 2: форма очереди, ЛЕСЕНКА БЕЗ АРГУМЕНТОВ (как этап E) ====="
for v in crlf lf; do
  echo "##### $v #####"
  MAXT=256 TAG=stock-gpu-256 cmd //c "E:\\tmp\\bat-ab\\drun-$v.bat" > /e/tmp/bat-ab/q2-$v.txt 2>&1
  echo "rc=$?"
  tr -d '\r' < /e/tmp/bat-ab/q2-$v.txt | head -n 30
done

echo
echo "===== прогон 3: та же лесенка, но из cmd через call (иная форма) ====="
for v in crlf lf; do
  echo "##### $v #####"
  MAXT=256 TAG=stock-gpu-256 cmd //c "call E:\\tmp\\bat-ab\\drun-$v.bat" > /e/tmp/bat-ab/q3-$v.txt 2>&1
  echo "rc=$?"
  tr -d '\r' < /e/tmp/bat-ab/q3-$v.txt | head -n 12
done

echo
echo "===== вердикт ====="
python - <<'PY'
import pathlib
d = pathlib.Path(r'E:\tmp\bat-ab')
print(f"{'прогон':10} {'вариант':8} {'байт':>6} {'точек':>6} {'мусор_cmd':>10} {'пустые_кавычки':>15} {'RUN_раскрылся':>14}")
for w in ('q1', 'q2', 'q3'):
    for v in ('crlf', 'lf'):
        f = d / f'{w}-{v}.txt'
        if not f.exists():
            print(f"{w:10} {v:8} НЕТ ФАЙЛА")
            continue
        t = f.read_bytes().decode('utf-8', 'replace').replace('\r', '')
        pts = t.count('POINT_HEADER')
        junk = t.count('is not recognized')
        empty = '""' in t
        run = t.count('--engine llama')
        print(f"{w:10} {v:8} {len(t.encode()):>6} {pts:>6} {junk:>10} {('ДА' if empty else 'нет'):>15} {('да' if run else 'НЕТ'):>14}")
print()
print("Эталон прогона #267 (E:\\tmp\\queue-stock-gpu-256.log, 849 байт): 7 сообщений 'is not recognized',")
print("одна POINT-строка, '24' и '\"\"' как команды - то есть %GATE% и %PY% не раскрылись.")
PY
echo
echo "артефакт: $OUT"
