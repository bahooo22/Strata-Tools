#!/usr/bin/env bash
# Мерка 3: досчёт — сколько новых коммитов апстрима появилось ПОСЛЕ вчерашнего/сегодняшнего синка,
# по каждому форку, плюс unlock и расхождение локального main с origin/main.
set -u
S="/c/Projects/Strata-3060Ti"
E="$S/engine"
L="$S/llama.cpp"
U="$S/unlock"

echo "##### Страта (Niko1221/Strata) #####"
echo "  upstream/main tip            : $(git -C "$E" rev-parse --short upstream/main)  $(git -C "$E" log -1 --format='%cd' --date=iso upstream/main)"
echo "  новых апстрим-коммитов к HEAD: $(git -C "$E" rev-list --count HEAD..upstream/main)"
echo "  наши коммиты поверх базы     : $(git -C "$E" rev-list --count upstream/main..HEAD)"
echo "  локальный main против origin/main (наш форк):"
echo "    у них (нас нет): $(git -C "$E" rev-list --count HEAD..origin/main)   у нас (их нет): $(git -C "$E" rev-list --count origin/main..HEAD)"
echo "    их 5 коммитов:"
git -C "$E" log --format='      %h %cd %an %s' --date=iso HEAD..origin/main | sed 's/+0800/+0800/'
echo "  наши 14 непопаздвших в форк:"
git -C "$E" log --format='      %h %cd %s' --date=iso origin/main..HEAD | head -14

echo
echo "##### llama.cpp (ggml-org) #####"
echo "  origin/master tip            : $(git -C "$L" rev-parse --short origin/master)  $(git -C "$L" log -1 --format='%cd' --date=iso origin/master)"
echo "  база вчерашнего синка комплекта a8575a3ef ; новых поверх неё: $(git -C "$L" rev-list --count a8575a3ef..origin/master)"
echo "  новые коммиты списком:"
git -C "$L" log --format='      %h %cd %s' --date=iso a8575a3ef..origin/master
echo "  kit-all-sync tip             : $(git -C "$L" rev-parse --short kit-all-sync)  $(git -C "$L" log -1 --format='%cd' --date=iso kit-all-sync)"
echo "  merge-base kit-all-sync origin/master : $(git -C "$L" rev-parse --short "$(git -C "$L" merge-base kit-all-sync origin/master)")"
echo "  origin/master позже kit-all-sync      : $(git -C "$L" rev-list --count kit-all-sync..origin/master)"
echo "  пин ggml Страты 3cf03257f : есть ли в истории origin/master? $(git -C "$L" merge-base --is-ancestor 3cf03257f origin/master && echo ДА || echo НЕТ)"
echo "  наш ggml-пин 3cf03257f -> расстояние до tip: $(git -C "$L" rev-list --count 3cf03257f..origin/master)"
echo "  что трогали новые коммиты (файлы):"
git -C "$L" diff --stat a8575a3ef..origin/master | tail -25

echo
echo "##### llama-kit (worktree llama.cpp) #####"
echo "  HEAD: $(git -C "$S/llama-kit" rev-parse --short HEAD) ($(git -C "$S/llama-kit" rev-parse --abbrev-ref HEAD))"
echo "  gitdir: $(cat "$S/llama-kit/.git")"
echo "  рабочее дерево незакоммиченное: $(git -C "$S/llama-kit" status --porcelain | wc -l) записей"
echo "  носитель: ggml-cuda.dll ->"
ls -l --time-style=long-iso "$S/llama-kit"/build-kit*/bin/ggml-cuda.dll 2>/dev/null | sed 's/^/      /' || echo "      нет build-kit*/bin"

echo
echo "##### gpu-unlock (Zagitta/gpu-unlock) #####"
echo "  upstream/main tip : $(git -C "$U" rev-parse --short upstream/main)  $(git -C "$U" log -1 --format='%cd' --date=iso upstream/main)"
echo "  новых к HEAD      : $(git -C "$U" rev-list --count HEAD..upstream/main)"
echo "  наших поверх базы : $(git -C "$U" rev-list --count upstream/main..HEAD)"
echo "  новые коммиты:"
git -C "$U" log --format='      %h %cd %s' --date=iso HEAD..upstream/main | head -12
echo "  origin/main (наш форк) : $(git -C "$U" rev-parse --short origin/main) ; расход HEAD: $(git -C "$U" rev-list --count HEAD..origin/main)/$(git -C "$U" rev-list --count origin/main..HEAD)"
