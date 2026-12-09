#!/bin/bash
# Полный список точек llmfan Q5_K_S в llama + откуда могли взяться 700.4 и 660.5.
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
PROJ="C:/Projects/Strata-3060Ti"

echo "== все jsonl-точки с моделью ...-Q5_K_S.gguf (llmfan46) в llama =="
"C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe" -X utf8 - <<'PYEOF'
import json, pathlib
roots = [pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"),
         pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs")]
rows = []
for root in roots:
    for p in root.rglob("*.jsonl"):
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for line in txt.splitlines():
            if "Q5_K_S" not in line or '"pp"' not in line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            mp = (r.get("model_path") or r.get("model") or "")
            if "llmfan46" not in mp:
                continue
            rows.append((r.get("run_ts", "")[:10], r.get("engine", "?"), r.get("ctx"),
                         round(float(r.get("pp") or 0), 1), round(float(r.get("tg") or 0), 2),
                         r.get("ub"), r.get("ncmoe"), r.get("tag"), p.name))
print("точек:", len(rows))
for x in sorted(rows, reverse=True)[:40]:
    print("  %s eng=%-6s ctx=%-7s pp=%7s tg=%6s ub=%-5s ncmoe=%-4s tag=%s файл=%s"
          % (x[0], x[1], x[2], x[3], x[4], x[5], x[6], x[7], x[8]))
PYEOF

echo
echo "== где в тексте проекта и glm встречаются 700.4 / 660.5 (кроме profiles.md) =="
grep -rn --include=*.md -e '700\.4' -e '660\.5' "$PROJ/docs" "$PROJ/harness" "$GLM" 2>/dev/null |
  sed -E 's/^(.{170}).*/\1.../' | head -20
