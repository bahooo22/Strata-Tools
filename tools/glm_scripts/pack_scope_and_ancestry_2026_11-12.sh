#!/usr/bin/env bash
# D: какие каталоги комплекта реально обновлены pack'ом.
# E: жив ли код носителей в текущих HEAD (kit-all -> main, kit-all-sync -> HEAD).
# F: что за носители записаны в меры внутри нового zip.
set -u
R="C:/Projects/Strata-3060Ti"

echo "== D. mtime ключевых файлов: рабочий комплект против стадии =="
for d in "$R/dist/gpu-infer-kit" "$R/dist/stage/gpu-infer-kit"; do
  echo "-- $d"
  [ -d "$d" ] || { echo "   каталога нет"; continue; }
  for f in bin/strata-q36.exe bin/ggml-cuda.dll build-measure.json elf-proof.json README.ru.md; do
    if [ -e "$d/$f" ]; then stat -c '   %TY-%Tm-%Td %TH:%TM %10s %n' "$d/$f"; else echo "   НЕТ $f"; fi
  done
done

echo
echo "== E. ancestry: носителев код до сих пор в HEAD? =="
echo "-- engine: коммит kit-all-носителя 0f37b86e"
git -C "$R/engine" cat-file -e 0f37b86e 2>/dev/null && echo "   объект есть в репе" || echo "   объекта НЕТ в репе"
for c in 0f37b86e ac346145; do
  if git -C "$R/engine" cat-file -e "$c^{commit}" 2>/dev/null; then
    git -C "$R/engine" merge-base --is-ancestor "$c" HEAD && echo "   $c: предок HEAD (код жив)" || echo "   $c: НЕ предок HEAD"
  else
    echo "   $c: нет такого коммита"
  fi
done
echo "   HEAD engine: $(git -C "$R/engine" log -1 --format='%h %ad %s' --date=short)  [$(git -C "$R/engine" rev-parse --abbrev-ref HEAD)]"
echo "-- llama-kit: коммит kit-all-sync-носителя c8b1899f9"
git -C "$R/llama-kit" cat-file -e "c8b1899f9^{commit}" 2>/dev/null && echo "   есть" || echo "   НЕТ"
git -C "$R/llama-kit" merge-base --is-ancestor c8b1899f9 HEAD 2>/dev/null && echo "   предок HEAD" || echo "   НЕ предок HEAD (или объект недоступен)"
echo "   HEAD llama-kit: $(git -C "$R/llama-kit" log -1 --format='%h %ad %s' --date=short)  [$(git -C "$R/llama-kit" rev-parse --abbrev-ref HEAD)]"

echo
echo "== F. меры внутри нового zip: какие носители записаны =="
python -X utf8 - "$R/dist/gpu-infer-kit-2026-11-12b.zip" <<'PY'
import sys, json, zipfile
z = zipfile.ZipFile(sys.argv[1])
for name in ("build-measure.json", "elf-proof.json", "kit-weight.json"):
    try:
        raw = z.read(name)
    except KeyError:
        print(f"  {name}: в архиве НЕТ"); continue
    d = json.loads(raw.decode("utf-8-sig"))
    print(f"-- {name} ({len(raw)} Б)")
    print(f"   версия/архитектуры: {d.get('version')} {d.get('archs')} cuda={d.get('cuda')} started={d.get('started')}")
    for eng, v in (d.get("engines") or {}).items():
        print(f"   {eng}: source={v.get('source')} branch={v.get('branch')} commit={v.get('commit')} dirty={v.get('dirty_paths')} build_dir={v.get('build_dir')} rc={v.get('build_rc')} {v.get('build_s')}s kind={v.get('build_kind')}")
    if "binaries" in d and "want_archs" in d:
        for b in d["binaries"]:
            print(f"   elf {b.get('label')}: path={b.get('path')}")
PY
