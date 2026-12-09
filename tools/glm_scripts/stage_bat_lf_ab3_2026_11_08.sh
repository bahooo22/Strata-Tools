#!/bin/bash
# A/B-мера #267: почему run-stock-llama-gpu.bat дал мусор cmd.exe.
#
# Первичник E:\tmp\queue-stock-gpu-256.log (849 байт): до первого заголовка точки
# печатаются обрывки русских слов как команды ('-71', 'ся', 'али', 'тся'), затем
# '24' is not recognized (%GATE% расширился в пусто) и '""' is not recognized
# (%PY% тоже пусто). То есть блок set не выполнился, а parser резал строки по байтам.
# Исходник: UTF-8 без BOM, 56 переводов только LF, CRLF=0.
#
# Мера: dry-run-копии (запуск заменён echo, сервер НЕ поднимается) в двух окончаниях,
# вызов способами, которыми его делает очередь. Положительный контроль — отдельный
# probe.bat: если он не передаёт аргументы, вывод о LF не выносится.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/bat-lf-ab3.txt"
DIR='E:\tmp\bat-ab'
mkdir -p /e/tmp/bat-ab
exec > "$OUT" 2>&1

echo "===== GPU и живые прогоны (справка, прогон не запускается) ====="
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>&1
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader 2>&1
echo "-- llama-server/strata процессы --"
tasklist //FI "IMAGENAME eq llama-server.exe" 2>&1 | tail -n +3 | head -4
tasklist //FI "IMAGENAME eq strata-q36.exe" 2>&1 | tail -n +3 | head -4

echo
echo "===== сборка dry-run вариантов ====="
python - <<'PY'
import pathlib
src = pathlib.Path(r'C:\Projects\Strata-3060Ti\harness\scripts\run-stock-llama-gpu.bat')
d = pathlib.Path(r'E:\tmp\bat-ab')
raw = src.read_bytes()
print(f"источник: байт={len(raw)} CRLF={raw.count(b'\r\n')} LF-only={raw.count(b'\n')-raw.count(b'\r\n')}")
text = raw.decode('utf-8')
lines = text.split('\n')
out = []
for ln in lines:
    s = ln
    if s.startswith('%GATE% 24'):
        s = 'echo GATE_CALL: ' + s
    elif s.startswith('"%PY%" "%SP%"'):
        s = 'echo RUN_CALL: ' + s
    elif s.startswith('echo === stock llama GPU'):
        s = 'echo ARGS=[%1][%2] ctx=%1 chars=%2'
    out.append(s)
body = '\n'.join(out)
lf = body.encode('utf-8')
crlf = body.replace('\n', '\r\n').encode('utf-8')
(d / 'drun-lf.bat').write_bytes(lf)
(d / 'drun-crlf.bat').write_bytes(crlf)
print(f"drun-lf:   байт={len(lf)} CRLF={lf.count(b'\r\n')} LF-only={lf.count(b'\n')-lf.count(b'\r\n')}")
print(f"drun-crlf: байт={len(crlf)} CRLF={crlf.count(b'\r\n')} LF-only={crlf.count(b'\n')-crlf.count(b'\r\n')}")
# проверка: замены действительно сделаны
for name in ('drun-lf.bat', 'drun-crlf.bat'):
    t = (d / name).read_bytes().decode('utf-8', 'replace')
    print(f"{name}: GATE_CALL={'ЕСТЬ' if 'GATE_CALL' in t else 'НЕТ'} RUN_CALL={'ЕСТЬ' if 'RUN_CALL' in t else 'НЕТ'} "
          f"реальный_запуск={'ОСТАЛСЯ (плохо)' if '\n\"%PY%\" \"%SP%\"' in t.replace(chr(13),'') else 'нет'}")
# probe.bat - контроль трубки: минимум строк, LF и CRLF
probe = '@echo off\necho PROBE_ARGS=[%1][%2]\necho PROBE_OK\n'
(d / 'probe-lf.bat').write_bytes(probe.encode('utf-8'))
(d / 'probe-crlf.bat').write_bytes(probe.replace('\n', '\r\n').encode('utf-8'))
print("probe-lf байт=", (d / 'probe-lf.bat').stat().st_size, "probe-crlf байт=", (d / 'probe-crlf.bat').stat().st_size)
PY

echo
echo "===== контроль трубки: probe.bat, оба способа вызова ====="
echo "--- способ PS: cmd /c ПУТЬ АРГ АРГ ---"
for v in probe-crlf probe-lf; do
  powershell -NoProfile -Command "cmd /c E:\tmp\bat-ab\\$v.bat 65536 190000" > /e/tmp/bat-ab/probe-ps-$v.txt 2>&1
  echo "$v rc=$? вывод: $(tr -d '\r' < /e/tmp/bat-ab/probe-ps-$v.txt | tr '\n' '|')"
done
echo "--- способ PS: & ПУТЬ АРГ АРГ ---"
for v in probe-crlf probe-lf; do
  powershell -NoProfile -Command "& cmd /c 'E:\tmp\bat-ab\\$v.bat' 65536 190000" > /e/tmp/bat-ab/probe-ps2-$v.txt 2>&1
  echo "$v rc=$? вывод: $(tr -d '\r' < /e/tmp/bat-ab/probe-ps2-$v.txt | tr '\n' '|')"
done

echo
echo "===== A/B dry-run: способ cmd /c ПУТЬ АРГ АРГ ====="
for v in drun-crlf drun-lf; do
  echo "##### $v #####"
  powershell -NoProfile -Command "cmd /c E:\tmp\bat-ab\\$v.bat 65536 190000" > /e/tmp/bat-ab/ab1-$v.txt 2>&1
  echo "rc=$?"
  tr -d '\r' < /e/tmp/bat-ab/ab1-$v.txt
done

echo
echo "===== A/B dry-run: способ & ПУТЬ АРГ АРГ (лесенка без аргументов) ====="
for v in drun-crlf drun-lf; do
  echo "##### $v (лесенка, только первая точка) #####"
  powershell -NoProfile -Command "& cmd /c 'E:\tmp\bat-ab\\$v.bat'" > /e/tmp/bat-ab/ab2-$v.txt 2>&1
  echo "rc=$?"
  tr -d '\r' < /e/tmp/bat-ab/ab2-$v.txt | head -n 20
done

echo
echo "===== вердикт ====="
python - <<'PY'
import pathlib, re
d = pathlib.Path(r'E:\tmp\bat-ab')
def read(p):
    f = d / p
    if not f.exists():
        return None
    return f.read_bytes().decode('utf-8', 'replace').replace('\r', '')
print("--- контроль трубки (аргументы дошли?) ---")
for v in ('probe-crlf', 'probe-lf'):
    for way in ('probe-ps', 'probe-ps2'):
        t = read(f'{way}-{v}.txt')
        if t is None:
            print(f"{way}/{v}: НЕТ ФАЙЛА")
            continue
        print(f"{way}/{v}: args=[{re.search(r'PROBE_ARGS=\[[^\]]*\]\[[^\]]*\]', t).group(0) if re.search(r'PROBE_ARGS=\[[^\]]*\]\[[^\]]*\]', t) else 'НЕТ'}] ok={'ЕСТЬ' if 'PROBE_OK' in t else 'НЕТ'}")
tube = all(('PROBE_ARGS=[65536][190000]' in (read(f'{w}-{v}.txt') or '')) and 'PROBE_OK' in (read(f'{w}-{v}.txt') or '')
            for w in ('probe-ps', 'probe-ps2') for v in ('probe-crlf', 'probe-lf'))
print(f"ТРУБКА: {'работает - мерка годна' if tube else 'НЕ передаёт аргументы - вывод о LF выносить нельзя'}")
print("--- A/B dry-run ---")
for v in ('drun-crlf', 'drun-lf'):
    for w in ('ab1', 'ab2'):
        t = read(f'{w}-{v}.txt')
        if t is None:
            print(f"{w}/{v}: НЕТ ФАЙЛА")
            continue
        gate = 'да' if 'GATE_CALL: powershell' in t else 'НЕТ'
        print(f"{w}/{v}: байт={len(t.encode())} строка_запуска={'ЕСТЬ' if '--engine llama' in t else 'НЕТ'} "
              f"GATE_раскрылся={gate} "
              f"обрывки_командами={'ДА' if 'not recognized' in t else 'нет'} "
              f"пустые_кавычки={'ДА' if chr(34)+chr(34) in t else 'нет'}")
PY
echo
echo "полные тексты A/B лежат в E:\\tmp\\bat-ab ; артефакт: $OUT"
