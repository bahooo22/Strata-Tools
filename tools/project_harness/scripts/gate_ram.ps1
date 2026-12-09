# Gate for Strata's before_load hook: refuse to load the 20 GB model while the PC does not have the RAM for it.
# Strata answers 503 and keeps the model unloaded when this script exits non-zero (engine/terminal/serve/server.py:4346-4401;
# атрибуты before_load* объявлены там же, :3910-3914). Первичник до layout 0.2.16 указывал serve/server.py:4399-4441.
# Usage: gate_ram.ps1 [minFreeGiB]
#   Порог 20 по замеру 30.10.2026: экспертный пул heretic/HauhauCS — 18.31 ГиБ (gguf_probe.py), сервер
#   с токенизатором держит ~0.5 ГиБ; в простое со stopped llama-server свободно 21.8 ГиБ.
param([double]$MinFreeGiB = 20)

$os = Get-CimInstance Win32_OperatingSystem
$freeGiB = $os.FreePhysicalMemory / 1MB
"[gate] free RAM {0:N1} GiB, need {1:N1} GiB" -f $freeGiB, $MinFreeGiB
if ($freeGiB -lt $MinFreeGiB) { exit 1 }
exit 0
