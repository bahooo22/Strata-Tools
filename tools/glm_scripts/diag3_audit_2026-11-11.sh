#!/usr/bin/env bash
# Третья диагностика красных строк аудита: какие блоки объявляют отчёты, что лежит в kit/run,
# какие SVG в копии форка llama, форма pr-status-now.json. Только чтение, ничего не пишет в дерево.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
L="$P/llama.cpp"
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
OUT="$SESS/diag3-audit-2026-11-11.txt"
: > "$OUT"
say() { printf '%s\n' "$*" >> "$OUT"; }

say "########## A. якори блоков в шести отчётах"
for d in 2026-11-11-full-measurement-report 2026-11-11-strata-fork-report 2026-11-11-llama-fork-report; do
  for l in "" ".ru"; do
    f="$P/docs/reports/$d$l.md"
    [ -f "$f" ] || { say "нет файла $d$l.md"; continue; }
    say "--- $d$l.md"
    grep -o '<!-- [A-Z_]* -->' "$f" | tr -d '<!--->' | tr '\n' ' ' >> "$OUT"
    say ""
  done
done

say ""
say "########## B. блоки, объявленные генератором"
python -X utf8 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/report_tables_2026-11-11.py' --lang ru 2>/dev/null | grep -o '<!-- [A-Z_]* -->' | tr -d '<!--->' | tr '\n' ' ' >> "$OUT"
say ""

say "########## C. kit/run: что это и как попало в комплект"
ls -la "$P/harness/kit/run" >> "$OUT" 2>&1
say "--- игнор?"
git -C "$P" check-ignore -v harness/kit/run/recommend.json >> "$OUT" 2>&1
say "rc_check_ignore=$?"
say "--- кто копирует run в dist"
grep -rn "run" "$P/harness/kit/build_kit.ps1" 2>/dev/null | head -20 >> "$OUT"
ls "$P/harness/kit" >> "$OUT" 2>&1
say "--- dist run"
ls -la "$P/dist/gpu-infer-kit-kitall/kit/run" >> "$OUT" 2>&1

say ""
say "########## D. SVG: docs/assets против копии форка llama"
ls "$P/docs/assets" | grep '\.svg$' | sort > /tmp/svg_docs.txt
ls "$L/bench-3060ti/assets" 2>/dev/null | grep '\.svg$' | sort > /tmp/svg_llama.txt
ls "$P/engine/docs/assets" 2>/dev/null | grep '\.svg$' | sort > /tmp/svg_engine.txt
say "docs=$(wc -l < /tmp/svg_docs.txt) engine=$(wc -l < /tmp/svg_engine.txt) llama=$(wc -l < /tmp/svg_llama.txt)"
say "--- чего нет в llama-копии:"
comm -23 /tmp/svg_docs.txt /tmp/svg_llama.txt >> "$OUT"
say "--- чего нет в engine-копии:"
comm -23 /tmp/svg_docs.txt /tmp/svg_engine.txt >> "$OUT"
say "--- что в llama-копии лишнее:"
comm -13 /tmp/svg_docs.txt /tmp/svg_llama.txt >> "$OUT"

say ""
say "########## E. pr-status-now.json: ключи"
python -X utf8 - <<'PY' >> "$OUT" 2>&1
import json, pathlib
p = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/pr-status-now.json")
d = json.loads(p.read_text(encoding="utf-8"))
print("верхний тип:", type(d).__name__, list(d)[:8] if isinstance(d, dict) else len(d))
rows = d["rows"] if isinstance(d, dict) and "rows" in d else d
print("строк:", len(rows))
print("ключи строки:", sorted(rows[0]) if rows else "-")
for r in rows:
    print("  %s #%s state=%s draft=%s mergeable=%s" % (r.get("repo"), r.get("pr"), r.get("state"), r.get("draft"), r.get("mergeable")))
PY

say ""
say "########## F. апстрим llama: что записано в аудите и что меряется"
say "3d94ffe4..origin/master = $(git -C "$L" rev-list --count 3d94ffe4..origin/master) комм."
say "kit-all..origin/master  = $(git -C "$L" rev-list --count kit-all..origin/master 2>/dev/null) комм."
say "3d94ffe4 предок origin/master: $(git -C "$L" merge-base --is-ancestor 3d94ffe4 origin/master && echo да || echo нет)"

say ""
say "########## G. пути стенда в дереве dist: по типам файлов"
grep -rIa -l -e 'D:\\' -e 'F:\\' "$P/dist/gpu-infer-kit-kitall" 2>/dev/null | head -20 >> "$OUT"
say "--- только текст (не бинарники):"
grep -rn 'D:\\\\Strata' --include='*.json' --include='*.ps1' --include='*.bat' --include='*.md' --include='*.py' "$P/dist/gpu-infer-kit-kitall" "$P/harness/kit" 2>/dev/null >> "$OUT"

cat "$OUT"
