#!/usr/bin/env bash
# Аудит локальных форков Strata: что в каждом есть такого, чего нет в нашем дереве.
# Режимы: без аргументов = все семь; аргументы = имена форков.
# Для каждого: tip+дата, коммиты по sm_86/qwen35/cuda, уникальные STRATA_* ключи, свои файлы в engine/src.
set -u
FORKS_ROOT="/g/Research/forks"
OURS="/c/Projects/Strata-3060Ti/engine"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/forks-audit-2026-11-23.txt"
DEFAULT_LIST="XeStrata Strata-V100 Lamina Strata-CacheKV-kinoyu 4gbVramStrata StrataPool StrataGP"

# 1) множество ключей и файлов нашего дерева (один раз)
our_keys=$(mktemp)
our_files=$(mktemp)
keys_in() {   # $1 = каталог репозитория
    grep -rhno "STRATA_[A-Z0-9_]\{2,\}" \
        "$1/engine/src" "$1/engine/include" "$1/engine/tools" "$1/src" "$1/include" 2>/dev/null \
        | sed 's/.*\(STRATA_[A-Z0-9_]*\)/\1/' | sort -u
}
src_files() { # относительные пути файлов engine/src (без inkling2/sycl/metal)
    ( cd "$1" 2>/dev/null && find engine/src -type f \( -name '*.cu' -o -name '*.cuh' -o -name '*.cpp' -o -name '*.hpp' -o -name '*.h' \) 2>/dev/null \
      | grep -v -e inkling2 -e /sycl/ -e /metal/ | sort )
}
keys_in "$OURS" > "$our_keys"
src_files "$OURS" > "$our_files"
echo "ours: $(wc -l < "$our_keys") keys, $(wc -l < "$our_files") engine/src files"

: > "$OUT"
targets=("$@"); [ ${#targets[@]} -eq 0 ] && read -r -a targets <<< "$DEFAULT_LIST"

for f in "${targets[@]}"; do
    d="$FORKS_ROOT/$f"
    echo "===================== $f =====================" >> "$OUT"
    if [ ! -d "$d/.git" ]; then echo "  NOT A REPO at $d" >> "$OUT"; continue; fi
    git -C "$d" log -1 --format='  tip: %h %ad %s' --date=short >> "$OUT" 2>&1
    git -C "$d" config --get remote.origin.url | sed 's/^/  remote: /' >> "$OUT" 2>&1
    echo "  --- коммиты, задевшие sm_86 / qwen35 / cuda-дефолты (последние 12) ---" >> "$OUT"
    git -C "$d" log -12 --format='%h %ad %s' --date=short \
        -- engine/src/kernels/cuda engine/src/core/nv_defaults.cpp engine/src/qwen35 2>/dev/null >> "$OUT"
    fk=$(mktemp); fq=$(mktemp)
    keys_in "$d" > "$fk"
    src_files "$d" > "$fq"
    echo "  --- файлы engine/src, которых нет у нас (до 25) ---" >> "$OUT"
    comm -23 "$fq" "$our_files" | head -25 >> "$OUT"
    echo "  --- STRATA_* ключи, которых нет у нас (до 40) ---" >> "$OUT"
    comm -23 "$fk" "$our_keys" | head -40 >> "$OUT"
    echo "  (всего своих ключей: $(comm -23 "$fk" "$our_keys" | wc -l), своих файлов: $(comm -23 "$fq" "$our_files" | wc -l))" >> "$OUT"
    rm -f "$fk" "$fq"
done
rm -f "$our_keys" "$our_files"
cat "$OUT"
wc -l "$OUT"
