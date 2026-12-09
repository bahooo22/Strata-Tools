#!/bin/bash
# Зонд перед прогоном N=8: живые процессы движков, промпт master.txt, свободная RAM.
# Каждый блок печатает свой rc; пустой список процессов = GPU свободен.
echo "=== процессы движков"
tasklist //FI "IMAGENAME eq strata-q36.exe" 2>&1 | grep -ci "strata-q36.exe"
echo "rc=$? (число строк с strata-q36; 0 = свободно)"
tasklist //FI "IMAGENAME eq llama-server.exe" 2>&1 | grep -ci "llama-server.exe"
echo "rc=$? (число строк с llama-server; 0 = свободно)"
tasklist //FI "IMAGENAME eq python.exe" 2>&1 | grep -ci "python.exe"
echo "rc=$? (число python-процессов: serve.server тоже здесь)"

echo "=== промпт"
ls -l "E:/tmp/master.txt"
echo "rc=$?"

echo "=== свободная RAM"
# Bash раскрывает $os внутри двойных кавычек — экранируем, иначе PowerShell получает пустое имя.
powershell -NoProfile -Command "\$os = Get-CimInstance Win32_OperatingSystem; '{0:N2} GiB free of {1:N2}' -f (\$os.FreePhysicalMemory/1MB), (\$os.TotalVisibleMemorySize/1MB)"
echo "rc=$?"

echo "=== профиль n8 существует"
ls -l "C:/Projects/Strata-3060Ti/harness/config/strata-kat-iq4xs-96k-n8.json"
echo "rc=$?"
