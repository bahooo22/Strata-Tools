#!/usr/bin/env bash
# Мера §4.7 (#328): перескан каталога стенда после утренней чистки 12.11.
# Только чтение: du, stat, ls, git worktree list, df. Ничего не удаляет.
set -u
R=/c/Projects/Strata-3060Ti

size() {  # байты объекта (файл или каталог), ПУСТО если объекта нет
    local p=$1
    if [ -d "$p" ]; then du -sb -- "$p" 2>/dev/null | cut -f1
    elif [ -f "$p" ]; then stat -c %s -- "$p" 2>/dev/null
    fi
}
row() {  # МЕТКА ПУТЬ -> «существует/НЕТ, байты, гигабайты, mtime»
    local tag=$1 p=$2 b m
    b=$(size "$p")
    if [ -z "${b:-}" ]; then
        printf '%-9s %s :: НЕТ\n' "$tag" "${p#$R/}"
        return
    fi
    m=$(stat -c %y -- "$p" 2>/dev/null | cut -c1-16)
    printf '%-9s %s :: %13s Б  %6.2f ГБ  %s\n' "$tag" "${p#$R/}" "$b" "$(awk -v x="$b" 'BEGIN{print x/1073741824}')" "$m"
}
sum() {  # сумма байтов по списку существующих путей
    local t=0 b p
    for p in "$@"; do
        b=$(size "$p"); [ -n "${b:-}" ] && t=$((t + b))
    done
    awk -v x="$t" 'BEGIN{printf "%.2f ГБ (%d Б)\n", x/1073741824, x}'
}

DEAD=(
  engine/build-kit-portable engine/build-3cf engine/build-149f engine/build-q3
  engine/build-mtp-last engine/build-a engine/build-c-only engine/build-c
  engine/build-master-ggml engine/build-ggml-new
  engine-kit-kitall/build-kit-cold3 engine-kit-kitall/build-kit-cold
  llama-kit/build-kit llama-kit/build-kit-portable
)
DUP=(
  dist/gpu-infer-kit-2026-11-11.zip dist/gpu-infer-kit-kitall dist/gpu-infer-kit-kitall.zip
  dist/_superseded
)
KEEP=(
  engine/build-kit engine-kit-kitall/build-kit engine-kit-kitall/build-kit-cold2
  llama-kit/build-kit-cold dist/gpu-infer-kit dist/gpu-infer-kit-2026-11-12.zip
  llama-3cf
)

echo "=== 1. Верхний уровень $R ==="
du -sh -- "$R" 2>/dev/null | awk '{printf "ИТОГ дерева: %s\n", $1}'
for d in "$R"/*/; do
    printf '%8s  %s\n' "$(du -sh -- "$d" 2>/dev/null | cut -f1)" "$(basename "$d")"
done

echo
echo "=== 2. Кандидаты §4.7: мёртвые деревья сборки ==="
for p in "${DEAD[@]}"; do row КАНДИДАТ "$R/$p"; done
echo "Сумма живых кандидатов этой группы: $(sum "${DEAD[@]/#/$R/}")"

echo
echo "=== 3. Кандидаты §4.7: дубли и вытесненное в dist ==="
for p in "${DUP[@]}"; do row КАНДИДАТ "$R/$p"; done
echo "Сумма живых кандидатов этой группы: $(sum "${DUP[@]/#/$R/}")"
echo "ВСЕГО кандидатов: $(sum "${DEAD[@]/#/$R/}" "${DUP[@]/#/$R/}")"

echo
echo "=== 4. Рабочие деревья (запрет на удаление) — обязаны быть на месте ==="
for p in "${KEEP[@]}"; do row РАБОЧЕЕ "$R/$p"; done
echo "Сумма рабочего: $(sum "${KEEP[@]/#/$R/}")"

echo
echo "=== 5. dist целиком (плоский список) ==="
ls -1 "$R/dist"
echo "--- подкаталоги dist с содержимым ---"
for d in "$R"/dist/*/; do
    printf '%8s  %s  (%s записей верхнего уровня)\n' \
        "$(du -sh -- "$d" 2>/dev/null | cut -f1)" "$(basename "$d")" \
        "$(ls -1 "$d" 2>/dev/null | wc -l)"
done

echo
echo "=== 6. Реестр worktree: указывают ли записи на удалённые каталоги ==="
for repo in engine llama.cpp unlock harness; do
    if [ -e "$R/$repo/.git" ]; then
        echo "--- $repo ---"
        git -C "$R/$repo" worktree list --porcelain 2>&1 | grep -E '^(worktree|branch) ' || echo "нет worktree"
    fi
done

echo
echo "=== 7. Носители комплекта: живы ли пути, на которые ссылаются меры ==="
for f in engine/build-kit/strata-q36.exe engine/build-kit/strata.exe \
         llama-kit/build-kit-cold/bin/ggml-cuda.dll llama-kit/build-kit-cold/bin/llama-server.exe \
         dist/gpu-infer-kit/bin/strata-q36.exe; do
    row НОСИТЕЛЬ "$R/$f"
done

echo
echo "=== 8. Место на диске ==="
df -h /c | tail -n 1
