#!/usr/bin/env bash
# H. Для каждого из 4 коммитов kit-all, которых git cherry не нашёл в main по patch-id:
#    берутся добавленные строки патча и проверяется их присутствие в HEAD.
#    Вердикт «патч применяется» доказаниями считаются только найденные строки, а не заголовок.
set -u
R="C:/Projects/Strata-3060Ti"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd "$R/engine" || exit 1

python -X utf8 - <<'PY'
import subprocess, re, sys

COMMITS = [
    ("9f010814", "super-chunk: residual x -> xsuper"),
    ("e74ccf1e", "need/free MiB при OOM expert/staging"),
    ("c92619d8", "down-эксперты Q4_K: grouped-ядро fmt 12"),
    ("56d4e078", "тесты: flag_order + gemm_w16_parity на MSVC"),
]

def sh(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout, r.returncode

for sha, label in COMMITS:
    out, rc = sh(["git", "show", "--format=", "-U0", sha])
    if rc != 0:
        print(f"-- {sha} {label}: НЕ ПРОЧИТАНО (rc={rc})"); continue
    added, cur = [], None
    for line in out.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:].strip(); continue
        if line.startswith("+") and not line.startswith("+++"):
            t = line[1:].strip()
            if len(t) >= 25 and not t.startswith(("//", "/*", "*")):
                added.append((cur, t))
    # берём самые содержательные строки: с идентификаторами, не с фигурных скобок
    picked = [(f, t) for f, t in added if re.search(r"[A-Za-z_]{4,}", t)][:8]
    if not picked:
        print(f"-- {sha} {label}: нет пригодных строк (added={len(added)})"); continue
    present = 0
    details = []
    for f, t in picked:
        g, grc = sh(["git", "grep", "-F", "-I", "-c", t, "HEAD", "--", f])
        n = 0
        for l in g.splitlines():
            try: n += int(l.rsplit(":", 1)[1])
            except Exception: pass
        if n: present += 1
        details.append((n, f, t[:72]))
    print(f"-- {sha} {label}: добавленных строк {len(added)}, проверено {len(picked)}, найдено в HEAD {present}")
    for n, f, t in details:
        print(f"     [{'есть' if n else 'НЕТ':4}] {f}: {t}")
PY

echo
echo "== H2. тот же тест для двух '-' коммитов (sanity: мерка обязана давать 'есть') =="
for c in 2da10bfb 0f37b86e; do
  echo "  $c: $(git show --format='%s' -s $c)"
done

echo
echo "== H3. маркеры мер в главном дереве: что именно читает гейт окна (#5715) =="
git grep -n -I -E 'kv_bytes_per_token|q_q|KV type.*MiB|kv_q_size' HEAD -- src/qwen35/q36_engine.cu | head -8
