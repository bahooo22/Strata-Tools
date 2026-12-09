#!/usr/bin/env bash
# Ищем след реального (не selftest) прогона install_cuda_redist.ps1 и снимаем git-состояние
# обоих форков. Ничего не собираем, не удаляем, не пушим.
set -u
ROOT='/c/Projects/Strata-3060Ti'
say() { printf '%s\n' "$*"; }

say '=== 1. Мерный отчёт красиста: cuda-redist-measure.json ==='
hits=0
for d in "$ROOT" /e/tmp /c/tmp "$ROOT/engine"; do
    [ -d "$d" ] || continue
    while IFS= read -r f; do
        hits=$((hits+1))
        say "-- $f"
        tr -d '\r' < "$f" | grep -E '"(result|cuda_version|index_bytes)"|"(name|files_moved|sha256)"' | head -30
    done < <(find "$d" -maxdepth 4 -name 'cuda-redist-measure.json' 2>/dev/null)
done
[ $hits -gt 0 ] || say '  ни одного мерного отчёта: реальный прогон красиста не задокументирован (или писался вне этих каталогов)'

say
say '=== 2. Каталого-кандидаты на роль CI-тулчейна (-Root) ==='
for d in "$ROOT"/*.json /c/Projects/Strata-3060Ti/cuda* /e/tmp/cuda* /e/tmp/*cuda* /f/cuda* /c/tmp/cuda*; do
    [ -e "$d" ] || continue
    [ -d "$d" ] || continue
    say "  каталог $d"
    ls -1 "$d" 2>/dev/null | head -12 | sed 's/^/      /'
done

say
say '=== 3. Что лежит в F:\CUDA\cuda-13.3 (эталон, на который ссылается комментарий) ==='
for f in bin/nvcc.exe bin/cuobjdump.exe nvvm/libdevice/libdevice.10.bc include/cuda_runtime.h \
         bin/cublas64_13.dll bin/cublasLt64_13.dll bin/x64; do
    p="/f/CUDA/cuda-13.3/$f"
    if [ -e "$p" ]; then say "  есть   $f"; else say "  НЕТ    $f"; fi
done

say
say '=== 4. Стендовый index красиста (если качали) ==='
for f in /e/tmp/redistrib_*.json /c/tmp/redistrib_*.json "$ROOT"/redistrib_*.json; do
    [ -f "$f" ] && say "  $f  ($(wc -c < "$f") Б)"
done
ls -1 /e/tmp/*.zip 2>/dev/null | head -12 | sed 's/^/  zip: /'

say
say '=== 5. git: чем обязаны origin (engine) и fork (llama) ==='
for r in engine llama.cpp harness; do
    d="$ROOT/$r"
    [ -d "$d/.git" ] || { say "  нет репы $r"; continue; }
    say "-- $r"
    git -C "$d" status -sb | head -3
    for rem in $(git -C "$d" remote); do
        ahead=$(git -C "$d" rev-list --count "HEAD" --not "remotes/$rem" 2>/dev/null || echo '-')
        say "   remotes/$rem: HEAD вне всех веток = $ahead"
    done
    for b in main kit-all-sync master; do
        for rem in origin fork; do
        git -C "$d" rev-parse --verify -q "remotes/$rem/$b" >/dev/null 2>&1 || continue
        cnt=$(git -C "$d" rev-list --left-right --count "$rem/$b...HEAD" 2>/dev/null)
            say "   $rem/$b vs HEAD (behind ahead): $cnt"
        done
    done
done

say
say '=== 6. Топовые коммиты того, что пойдёт в пуш ==='
git -C "$ROOT/engine" log --oneline -5 | sed 's/^/  engine: /'
git -C "$ROOT/llama.cpp" log --oneline -3 fork/kit-all-sync..HEAD 2>/dev/null | sed 's/^/  llama (вне fork): /'
say 'ИТОГ: поиск завершён'
exit 0
