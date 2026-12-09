#!/usr/bin/env bash
# Мерка #4: где именно живут спорные литералы и какие флаги есть у апстрима против наших.
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"

for lit in '--vram-reserve-mib' '--kv-type' 'errors="replace"' 'qwen35moe.full_attention_interval'; do
  echo "== $lit =="
  echo "  HEAD:"
  git -C "$E" grep -c -F -e "$lit" HEAD 2>/dev/null | sed 's|^HEAD:|    |' | sort -t: -k2 -rn | head -6
  echo "  $UP:"
  git -C "$E" grep -c -F -e "$lit" "$UP" 2>/dev/null | sed "s|^$UP:|    |" | sort -t: -k2 -rn | head -6
  echo
done

echo "== флаги argv движка: HEAD против $UP =="
python -X utf8 - "$E" "$UP" <<'PY'
import subprocess, sys, re
repo, up = sys.argv[1], sys.argv[2]
def flags(rev):
    out = subprocess.run(['git', '-C', repo, 'grep', '-h', '-o', '-E', '--',
                          r'"--[a-z0-9][a-z0-9-]*"', rev, '--', 'src/qwen35/q36_engine.cu'],
                         capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    return sorted(set(re.findall(r'--[a-z0-9][a-z0-9-]*', out)))
h, u = flags('HEAD'), flags(up)
hs, us = set(h), set(u)
print(f'HEAD флагов: {len(h)}   у апстрима: {len(u)}   общих: {len(hs & us)}')
print('только у нас  :', ' '.join(sorted(hs - us)))
print('только у них  :', ' '.join(sorted(us - hs)))
PY

echo
echo "== env-переменные движка: HEAD против $UP =="
python -X utf8 - "$E" "$UP" <<'PY'
import subprocess, sys, re
repo, up = sys.argv[1], sys.argv[2]
def envs(rev):
    out = subprocess.run(['git', '-C', repo, 'grep', '-h', '-o', '-E', '--',
                          r'"STRATA_[A-Z0-9_]+"', rev, '--', 'src/qwen35/q36_engine.cu'],
                         capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    return set(re.findall(r'STRATA_[A-Z0-9_]+', out))
h, u = envs('HEAD'), envs(up)
print(f'HEAD env: {len(h)}   у апстрима: {len(u)}   общих: {len(h & u)}')
print('только у нас :', ' '.join(sorted(h - u)))
print('только у них :', ' '.join(sorted(u - h)))
PY

echo
echo "== наш квант-фик в их гейте: контекст вызова (HEAD) =="
git -C "$E" grep -n -F -e 'per - kv_tok_f32' HEAD -- src/qwen35/q36_engine.cu
echo "-- есть ли у апстрима учёт кванта KV в их гейте? --"
git -C "$E" grep -n -E -e 'kv_type|kv_block_bytes' "$UP" -- include/strata/qwen35/context_fit.hpp src/qwen35/q36_engine.cu | head -12
rc=$?
echo "rc=$rc"
