#!/bin/bash
# Кому принадлежат 700.4/17.1 и 660.5/16.4: ищем значения во всех jsonl и логах.
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
HAR="C:/Projects/Strata-3060Ti/harness"

echo "== 700.4 и 660.5 в jsonl по всем сессиям =="
grep -rn --include=*.jsonl -e '700\.4' -e '660\.5' "$GLM" 2>/dev/null |
  sed -E 's/^(.{200}).*/\1.../' | head -12

echo
echo "== то же в harness/logs и harness/reports =="
grep -rn -e '700\.4' -e '660\.5' "$HAR/logs" "$HAR/reports" 2>/dev/null |
  sed -E 's/^(.{200}).*/\1.../' | head -12

echo
echo "== теги llmfan/q5 с pp около 660 или 700 (разбор jsonl по полям) =="
"C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe" -X utf8 - <<'PYEOF'
import json, pathlib, re
roots = [r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"]
hits = []
for root in roots:
    for p in pathlib.Path(root).rglob("*.jsonl"):
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if '"pp"' not in line:
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                pp = r.get("pp")
                if isinstance(pp, (int, float)) and (655 <= pp <= 705):
                    hits.append((round(pp, 1), r.get("tg"), r.get("tag"), r.get("model", "")[-40:],
                                 r.get("ctx"), r.get("ncmoe"), r.get("run_ts", "")[:10], p.name))
        except Exception:
            pass
print("точек с pp 655..705:", len(hits))
for h in sorted(hits, reverse=True)[:25]:
    print("  pp=%.1f tg=%s tag=%s ctx=%s ncmoe=%s date=%s model=...%s файл=%s"
          % (h[0], h[1], h[2], h[4], h[5], h[6], h[3], h[7]))
PYEOF
