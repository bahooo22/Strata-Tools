#!/usr/bin/env bash
# Мерка входов для автоматики GitHub Actions (12.11): вес комплекта, версия CUDA из меры,
# наличие генератора runtime-deps.json, что уже лежит в .github обоих форков, и состояние git.
# Только чтение; ничего не собирает и не пушит.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

S="C:/Projects/Strata-3060Ti"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"

echo "### 1. вес дерева комплекта и готовых zip ###"
du -sk "$S/dist/gpu-infer-kit" 2>/dev/null | awk '{print "dist/gpu-infer-kit: " $1/1024 " МиБ (дерево)"}'
ls -la "$S"/dist/*.zip 2>/dev/null | awk '{printf "%s  %.1f МиБ\n", $NF, $5/1048576}'
echo "--- вес по файлам в bin ---"
ls -la "$S/dist/gpu-infer-kit/bin" 2>/dev/null | awk 'NR>1 && $5>0 {printf "%-28s %9.1f MiB\n", $NF, $5/1048576}'

echo
echo "### 2. версия CUDA и компиляторы из build-measure.json ###"
python -X utf8 - "$S/dist/gpu-infer-kit/build-measure.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
def show(k, v, ind="  "):
    if isinstance(v, dict):
        print(f"{ind}{k}:")
        for kk, vv in v.items():
            show(kk, vv, ind + "  ")
    elif isinstance(v, list):
        print(f"{ind}{k}: [{len(v)}] {', '.join(str(x)[:60] for x in v[:4])}")
    else:
        print(f"{ind}{k}: {str(v)[:110]}")
for k in ("cuda", "started", "arch", "architectures", "portable"):
    if k in d:
        show(k, d[k])
for k, v in d.items():
    if k in ("cuda", "started", "arch", "architectures", "portable", "engines"):
        continue
    show(k, v)
PY

echo
echo "### 3. генератор runtime-deps.json ###"
ls -la "$G"/scripts/kit_dll_deps* 2>/dev/null || echo "в glm/scripts НЕ НАЙДЕН"
find "C:/Projects/Strata-3060Ti" -maxdepth 3 -name "*dll_deps*" 2>/dev/null | sed 's/^/в стенде: /'

echo
echo "### 4. .github engine / llama.cpp / harness ###"
for r in engine llama.cpp harness; do
  echo "--- $r ---"
  ls "$S/$r/.github/workflows" 2>/dev/null | tr '\n' ' '; echo
  echo -n "remote: "; git -C "$S/$r" remote -v 2>/dev/null | head -2 | tr '\n' ' '; echo
  echo -n "branch/tip: "; git -C "$S/$r" log -1 --format='%h %s' 2>/dev/null
  echo -n "dirty: "; git -C "$S/$r" status --porcelain 2>/dev/null | wc -l
done

echo
echo "### 5. есть ли уже упоминание комплекта в workflow любого из них ###"
for r in engine llama.cpp harness; do
  n=$(git -C "$S/$r" grep -l -E 'gpu-infer-kit|build_kit|pack_kit|START\.bat' HEAD -- .github 2>/dev/null | wc -l)
  echo "$r:workflow-файлов с упоминанием = $n"
done

echo
echo "### 6. запускаются ли selftest-гейты на этой машине ###"
pwsh -NoProfile -File "$S/harness/scripts/build_kit.ps1" -SelfTest 2>&1 | tail -3
echo "rc(build_kit -SelfTest)=$?"
pwsh -NoProfile -File "$S/harness/scripts/pack_kit.ps1" -SelfTest 2>&1 | tail -3
echo "rc(pack_kit -SelfTest)=$?"
