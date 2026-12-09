"""Разбор одного расхождения: почему локальный скан не видит то, что видит гейт в Actions.

    python kit418_probe_regex.py

Снимает паттерн из pack_kit.ps1 двумя способами (как он записан в PowerShell-строке и как он
реально ведёт себя в .NET-движке на спорной строке) и печатает символы спорной строки кодами,
чтобы отличить литеру диска с настоящим двоеточием от похожей буквы или другой пунктуации.
"""
from __future__ import annotations

import pathlib
import re

PACK = pathlib.Path("C:/Projects/Strata-3060Ti/engine/packaging/kit")
src = (PACK / "ci" / "pack_kit.ps1").read_text(encoding="utf-8")
m = re.search(r"\$STAND_PATH_RE = '([^']+)'", src)
raw = m.group(1)
print("raw из PowerShell: %r" % raw)

line = next(l for l in (PACK / "README.ru.md").read_text(encoding="utf-8").splitlines()
            if "kit417" in l)
print("строка: %r" % line[:80])
i = line.index("kit417")
seg = line[i - 6:i + 8]
print("символы вокруг:", " ".join("%s=U+%04X" % (c, ord(c)) for c in seg))

for name, pat in (("python raw", raw),
                  ("python \/ -> /", raw.replace("\\/", "/")),
                  ("питоняный [.]", r"(?i)(?<![a-z])[a-z]:[\\/]")):
    try:
        rx = re.compile(pat)
    except re.error as e:
        print("%-18s не собрался: %s" % (name, e))
        continue
    print("%-18s pattern=%r hit=%s" % (name, rx.pattern, bool(rx.search(line))))

# Как это делает PowerShell/.NET: тот же паттерн через отдельный прогон не проверяем, а сверяем
# что grep по исходнику гейта в логе Actions показал ровно эту строку - см. C:\tmp\kit418.
