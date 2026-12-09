#!/usr/bin/env bash
# Финальная сверка плана warm-haven-sparrow (Части 1, 3, 4) одним прогоном.
# Часть 2 (§2.5) меряется соседним gate25_summary_2026-11-11.sh — здесь только перекрёстные
# местки, которые её не касаются. Ничего не пишется в рабочее дерево: все команды read-only.
# Красная строка не скрывается: итог — сумма rc, пустой вход мерки считается провалом.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
export S P L SESS SESS31 KIT DIST ZIP CU PS MODEL
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
P='C:/Projects/Strata-3060Ti'
L='C:/Projects/Strata-3060Ti/llama.cpp'
# Носитель — каталог текущей съёмки: прежний писал в 2026-11-11_session и пересъём затирал бы
# утренний снимок мер, а не давал отдельный финальный след.
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session'
OUT="$SESS/audit-plan-2026-11-12-final.txt"
# Носители Части 3 привязаны к своему съёмочному дню (сняты 11.11) и лежат в каталоге того дня.
# Прежний вызов передавал $SESS: после переноса сводки в 12.11 местка «ревизия PR» краснела
# «нет файла», хотя ревизия и снимок на диске есть, — краснота выходила из пути носителя, а не из факта.
SESS31='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
KIT="$P/harness/kit"
# Носители комплекта по канону §4.4: дерево называется dist/gpu-infer-kit, а не по ветке сборки
# (gpu-infer-kit-kitall), архив несёт версию дня из started в build-measure. Прежние имена указывали
# на прогон, который упаковщик снёс при перепарковке, — местки читали бы чужой (или уже отсутствующий)
# архив вместо того, что реально ездит.
DIST="$P/dist/gpu-infer-kit"
# Имя архива не набирается руками: упаковщик и check_kit_zip собирают его из started слитой
# build-measure, и любой литерал даты здесь переживает ровно один пересъём. Прежняя строка
# `gpu-infer-kit-2026-11-12.zip` противоречила собственному комментанию выше: после ночной
# перепарковки в другой день местки «переносимость» и «вес» читали бы прежний архив и печатали
# зелёное по чужим байтам. Пустое значение здесь — это будущий красный «проверка не состоялась»,
# а не тихий ноль.
ZIP="$(python -X utf8 - "$P/dist/gpu-infer-kit-measures/build-measure.json" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
if not p.is_file():
    sys.exit(1)
started = str(json.loads(p.read_text(encoding="utf-8-sig")).get("started", ""))[:10]
if len(started) != 10:
    sys.exit(1)
print("C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-%s.zip" % started)
PY
)"
if [ -z "$ZIP" ]; then
    echo "ВНИМАНИЕ: имя архива не взято из меры - местки комплекта по нему станут красными"
fi
# Путь к cuobjdump берётся из самого гейта (прежний `F:/CUDA/CUDA13/bin` не существует), и отсутствие
# бинарника — это «проверка не состоялась», а не «архитектур нет»: без зонда красная строка врёт
# дважды — сначала про мерку, потом про бинарник.
CU='C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.3/bin/cuobjdump.exe'
# Системный PowerShell 5.1: комплект обещает работать именно на нём (pwsh 7 есть не везде),
# поэтому мерка «один клик» и мерка «битый вход» обязаны звать тот же интерпретатор, что и START.bat.
PS='C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
# Живая модель с диска D: нужна для честного «одного клика»: прежде мерка звала -DryRun на
# фиктивном пути D:\models\x.gguf, где комплект обязан отказать, — и всё равно печатала «OK»,
# потому что rc пайпа принадлежал следующему за grep echo, а не самому grep.
MODEL='D:/Strata/models/Qwen3.6-35B-A3B-UD-IQ3_S.gguf'
: > "$OUT"

FAILED=0
note() { printf '%s\n' "$1" | tee -a "$OUT"; }
# ONLY=подстрока — избирательный прогон: полная сводка стоит минут, а новую местку хочется
# проверить до общего пересъёма и не на полузаписанном дереве сборки. Пропуск не считается
# успехом: пропущенные строки печатаются как SKIP, а итог по ним не принимается.
pick() { [ -z "${ONLY:-}" ] || case "$1" in *"$ONLY"*) return 0 ;; *) return 1 ;; esac; }
short() {  # обрезка по СИМВОЛАМ: cut -c в этой оболочке режет байты и рвёт кириллицу пополам,
  # а битая последняя строка в сводке читается как сбой мерки; побайтово безопасно только head -c
  # по ascii, поэтому здесь awk с посимвольным substr и LC_ALL=C.utf8
  LC_ALL=C.utf8 gawk '{print substr($0, 1, 170)}'
}
run() {  # имя, затем команда: печатает rc и последние две строки вывода
  local name="$1"; shift
  pick "$name" || { printf '%-46s SKIP  не входит в ONLY\n' "$name" | tee -a "$OUT"; return; }
  local log="$SESS/audit-$(echo "$name" | tr ' /' '__').log"
  "$@" > "$log" 2>&1
  local rc=$?
  FAILED=$((FAILED + (rc == 0 ? 0 : 1)))
  printf '%-46s rc=%d  %s\n' "$name" "$rc" "$(tail -n 2 "$log" | tr '\n' ' ' | short)" | tee -a "$OUT"
}
gate() {  # имя, тело-скрипт, затем аргументы: внутри тела это $1, $2, ...
  local name="$1"; local body="$2"; shift 2
  pick "$name" || { printf '%-46s SKIP  не входит в ONLY\n' "$name" | tee -a "$OUT"; return; }
  # Арифметика/awk в одинарных кавычках внутри тела съедают её: тело обрывается, аргументы
  # уезжают и местка падает на `$1: unbound variable` посреди прогона (случилось с cubin-гейтом).
  # Префикс-проверка: сколько $N тело реально читает — столько и должно быть передано.
  local need; need=$(printf '%s' "$body" | grep -oE '\$[1-9]' | tr -d '$' | sort -nu | tail -1)
  need=${need:-0}
  if [ "$#" -lt "$need" ]; then
    FAILED=$((FAILED + 1))
    printf '%-46s FAIL  тело читает $1..$%s, передано %s аргументов — кавычка съела тело\n' \
      "$name" "$need" "$#" | tee -a "$OUT"
    return
  fi
  # Второй способ, которым кавычка съедает тело: python-вставка внутри `<<"PY"` не переносит
  # одинарных кавычек — res['class'] доходит до интерпретатора как res[class] и местка краснеет
  # SyntaxError'ом посреди прогона. Собираем вставку и проверяем её синтаксис ДО запуска.
  if printf '%s' "$body" | grep -q '<<"PY"'; then
    if ! printf '%s' "$body" | sed -n '/<<"PY"/,/^PY$/p' | sed '1d;$d' \
         | python -X utf8 -c 'import ast,sys; ast.parse(sys.stdin.read())' 2>/dev/null; then
      FAILED=$((FAILED + 1))
      printf '%-46s FAIL  python-вставка тела не компилируется — склейка с кавычкой оболочки\n' "$name" | tee -a "$OUT"
      return
    fi
  fi
  if bash -c "$body" audit-gate "$@" > "$SESS/audit-gate.log" 2>&1; then
    printf '%-46s OK    %s\n' "$name" "$(tail -n 1 "$SESS/audit-gate.log" | short)" | tee -a "$OUT"
  else
    FAILED=$((FAILED + 1))
    printf '%-46s FAIL  %s\n' "$name" "$(tail -n 2 "$SESS/audit-gate.log" | tr '\n' ' ' | short)" | tee -a "$OUT"
  fi
}

note "=== Часть 1: генератор таблиц и приложение по семействам свипов ==="
run "таблицы: саботаж-контроли"      python -X utf8 "$S/report_tables_2026-11-11.py" --selftest
run "таблицы: кросс-проверка с первичником" python -X utf8 "$S/report_tables_2026-11-11.py" --check
# Язык и состав блоков задаёт вызывающий: в docs/reports базовый файл — английский, отчёт по
# форку не перепечатывает оси другого форка. Оба факта живут в одной таблице publish_reports
# (--doc-blocks), а не в трёх догадках: без этого генератор краснел на 5 строках аудита,
# сверяя английские документы русскими блоками и требуя в отчёте по форку чужую ось.
verify_doc() {  # <ключ> <язык> <путь к документу>
  local key="$1" lang="$2" doc="$3"
  local only; only=$(python -X utf8 "$S/publish_reports_2026-11-11.py" --doc-blocks "$key") || return 2
  run "таблицы стоят: $3 [$lang]" python -X utf8 "$S/report_tables_2026-11-11.py" \
      --verify "$doc" --lang "$lang" --only "$only"
}
for root in "$P/docs/reports/2026-11-11" \
            "$P/engine/docs/research/" \
            "$L/bench-3060ti/"; do
  for key in full strata llama; do
    case "$key" in
      full) slug=full-measurement-report;; strata) slug=strata-fork-report;; llama) slug=llama-fork-report;;
    esac
    case "$root" in
      *docs/reports*) base="${root}-$slug";; *) base="${root}$slug";;
    esac
    verify_doc "$key" en "$base.md"
    verify_doc "$key" ru "$base.ru.md"
  done
done

note "--- Часть 1: графики ---"
run "12 графиков: саботаж + гейт по всем SVG" python -X utf8 "$S/make_report_charts_2026-11-11.py" --selftest
run "гейт XML по всем SVG диска"        python -X utf8 "$S/check_svg_gate_2026-11-11.py"
gate "19 SVG в docs/assets"            'n=$(ls "$1" | grep -c "\.svg$"); echo "svg=$n"; [ "$n" -eq 19 ]' "$P/docs/assets"
gate "все 19 SVG опубликованы в оба форка" '
  a=$(ls "$1"/engine/docs/assets/*.svg 2>/dev/null | wc -l)
  b=$(ls "$2"/bench-3060ti/assets/*.svg 2>/dev/null | wc -l)
  echo "engine=$a llama=$b"; [ "$a" -ge 19 ] && [ "$b" -ge 19 ]' "$P" "$L"

note "--- Часть 1: выжимка чисел (§2.7 MVP) ---"
run "extract_numbers: саботаж-контроли" python -X utf8 "$S/extract_numbers.py" --selftest
run "привязка клеток графиков к числам" python -X utf8 "$S/chart_sync_check_2026-11-11.py"

note "=== Часть 2 (перекрёстные местки; полная §2.5 — в gate25) ==="
# Прежняя строка звала меру без входа и получала rc=2 («проверка не состоялась»), что сводный
# аудит читал как красное. Мерка разрешает пути относительно папки документа, а границу «не
# выходи за дерево» для копий задаёт вызывающий: в витрине это docs/, в форках — корень репо,
# иначе каждый ../assets в bench-3060ti/ краснел как уход наружу.
run "ссылки витрины живы"            python -X utf8 "$S/check_doc_links_2026-11-11.py" \
    "$P"/docs/reports/*.md "$P"/docs/README.md "$P"/docs/README.en.md \
    "$P"/docs/upstream/2026-11-11-sync-audit.md "$P"/docs/upstream/2026-11-11-sync-audit.en.md
run "ссылки копии Strata живы"       python -X utf8 "$S/check_doc_links_2026-11-11.py" --root "$P/engine" \
    "$P"/engine/docs/research/*report*.md "$P"/engine/README.md
run "ссылки копии llama живы"        python -X utf8 "$S/check_doc_links_2026-11-11.py" --root "$L" \
    "$L"/bench-3060ti/*.md "$L"/README.md "$L"/LOCAL.ru.md "$L"/LOCAL.en.md

note "=== Часть 3: апстрим-синк, issues, ревизия PR ==="
gate "аудит-синк существует в двух языках" '
  for f in "$1"/docs/upstream/2026-11-11-sync-audit.md "$1"/docs/upstream/2026-11-11-sync-audit.en.md; do
    [ -s "$f" ] || { echo "нет $f"; exit 1; }
  done; echo "строк RU=$(wc -l < "$1/docs/upstream/2026-11-11-sync-audit.md"), EN=$(wc -l < "$1/docs/upstream/2026-11-11-sync-audit.en.md")"' "$P"
# У Страты два удалённых с веткой main, и аудирован апстрим, а не наш форк: прежний гейт брал
# origin/main (= bahooo22/Strata, наша же вершина с мержем) и искал этот хеш в документе, который
# запилил Niko1221/upstream/main. Расхождение печаталось справкой «переснять» при полностью
# актуальном аудите - то есть мера звала красить то, что не красное, и молчала, если аудит
# устареет по-настоящему. Теперь: база = upstream/main, и её отсутствие в документе = rc=1.
gate "Strata: апстрим не ушёл дальше аудита" '
  u=$(git -C "$1/engine" rev-parse --short upstream/main)
  n=$(git -C "$1/engine" rev-list --count main..upstream/main)
  d=$(git -C "$1/engine" log -1 --format=%cd --date=short upstream/main)
  echo "upstream/main=$u (коммит от $d), не покрыт нашим main на $n комм."
  grep -q "$u" "$1/docs/upstream/2026-11-11-sync-audit.md" \
    || { echo "в аудите нет базы $u — аудит устарел, переснять"; exit 1; }
  [ "$n" -eq 0 ]' "$P"
# Две разные мерки вместо одной прежней «апстрим не ушёл дальше аудита»:
# (а) документ §3.1 покрывает текущий кончик origin/master и сам называет своё покрытие числом;
# (б) ветка комплекта kit-all обязана содержать актуальный origin/master (§4.2).
# Раньше здесь стояло только (б) с названием про аудит, и зелёный аудит с красным kit-all
# читались как одно и то же.
gate "llama: аудит покрывает текущий апстрим (§3.1)" '
  doc="$2/docs/upstream/2026-11-11-sync-audit.md"
  # Конец покрытия апстрима лежит в таблице «Резюме»: строка `| llama.cpp, kit-all | слияние |
  # вершина до | влито | принесено | ... |`, то есть 4-я колонка — влитый апстрим-коммит. Прежний
  # разбор искал строку, начинающуюся с "|" и содержащую "llama.cpp (", — такой формы в документе
  # нет (это подзаголовок корпуса, он не с pipes), и местка краснела «мерка не снята» на целом,
  # реально написанном аудите. Колонки снимает python, а не awk: тело гейта в одинарных кавычках,
  # любая одинарная кавычка внутри него обрывала бы тело.
  pair=$(python -X utf8 - "$doc" <<"PY"
import pathlib, sys
rows = [l for l in pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
        if l.startswith("|") and "llama.cpp" in l and "kit-all" in l]
if not rows:
    print("ПУСТО ПУСТО")
    sys.exit(0)
cells = []
for c in rows[0].split("|"):
    # Снимать разметку по кругу: база записана как **`aa75ff323`**, и последовательность
    # strip("`") -> strip("*") оставляла обратную кавычку внутри, а git краснел на
    # "Not a valid object name aa75ff323`" - ложная краснота про чужое дерево.
    c = c.strip()
    while c and (c[0] in "`*" or c[-1] in "`*"):
        c = c.strip("`").strip("*").strip()
    cells.append(c)
print(f"{cells[4]} {cells[5]}")
PY
)
  base=${pair%% *} brought=${pair##* }
  [ "$base" != "ПУСТО" ] || { echo "[FAIL] в $doc нет строки llama.cpp/kit-all с влитым апстримом — мерка не снята"; exit 2; }
  git -C "$1" merge-base --is-ancestor "$base" origin/master \
    || { echo "влитый $base не предок origin/master — документ описывает другое дерево"; exit 1; }
  tip=$(git -C "$1" rev-parse --short origin/master)
  ahead=$(git -C "$1" rev-list --count "$base..origin/master")
  echo "покрытие §3.1: до $base (принесено $brought комм.), origin/master=$tip, не покрыто $ahead"
  [ "$ahead" -eq 0 ] || { echo "апстрим ушёл на $ahead комм. после $base — аудит и kit-all отстают"; exit 1; }
  grep -q "$tip" "$doc" || { echo "в аудите нет кончика $tip — переснять"; exit 1; }' "$L" "$P"
gate "llama: носитель комплекта содержит апстрим и назван в мере сборки (§4.2)" '
  # Предмет — не имя ветки, а то дерево, из которого упаковщик берёт ggml-cuda.dll и
  # llama-server-impl.dll: это kit-all-sync в worktree llama-kit. Прежняя мерка смотрела на kit-all
  # и краснела (или зелена) про ветку, к комплекту не имеющую отношения.
  br=kit-all-sync
  head=$(git -C "$1" rev-parse --short "$br")
  plus=$(git -C "$1" rev-list --count "$br..origin/master")
  own=$(git -C "$1" rev-list --count "origin/master..$br")
  orphan=$(git -C "$1" rev-list --count kit-all "^$br")
  echo "носитель=$br@$head, origin/master=$(git -C "$1" rev-parse --short origin/master), вне носителя: $plus комм.; наших сверху: $own; не покрыто из kit-all: $orphan"
  [ "$plus" -eq 0 ] || { echo "апстрим ушёл дальше носителя — комплект собран не с последнего коммита"; exit 1; }
  [ "$orphan" -eq 0 ] || { echo "в kit-all остались коммиты, которых нет в носителе — перенос неполон"; exit 1; }
  # Мера сборки обязана называть коммит-носитель: иначе время сборки, размеры и cuobjdump
  # описывают «какую-то» вершину, а не ту, что лежит в архиве.
  python -X utf8 - "$DIST/build-measure.json" "$br" "$head" <<"PY"
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
if not p.is_file():
    print("   ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет %s — мера сборки не снята" % p)
    sys.exit(2)
e = (json.loads(p.read_text(encoding="utf-8-sig")).get("engines") or {}).get("llama") or {}
got_c, got_b = str(e.get("commit")), str(e.get("branch"))
print("   мера сборки: commit=%s branch=%s (ждём %s на %s)" % (got_c, got_b, sys.argv[3], sys.argv[2]))
if got_c != sys.argv[3] or got_b != sys.argv[2]:
    print("   ПРОВАЛ: мера не приписана носителю — приёмка комплекта не доказуема")
    sys.exit(1)
PY
  [ $? -eq 0 ] || exit 1' "$L"
gate "ревизия PR снята и записана" '
  f="$1/pr-revision-2026-11-11.md"; j="$1/pr-status-now.json"
  [ -s "$f" ] || { echo "нет $f"; exit 1; }
  [ -s "$j" ] || { echo "нет $j"; exit 1; }
  # Снимок лежит под ключом rows[] с номером в поле pr, а не в верхнеуровневом number:
  # прежний grep -o "\"number\"" ловил 0 и печатал «нет ни одной записи PR» на полном файле.
  # Разбор — json, а не grep: значение поля может содержать то же слово.
  python -X utf8 - "$j" "$f" <<"PY"
import json, pathlib, sys
snap = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
rows = snap.get("rows")
if not isinstance(rows, list) or not rows:
    print(f"[FAIL] в {sys.argv[1]} нет ни одной строки в rows — проверка не состоялась")
    sys.exit(1)
repos = sorted({r["repo"] for r in rows})
nums = [r["pr"] for r in rows]
if len(nums) != len(set(nums)):
    print("[FAIL] один и тот же PR снят дважды — снимок не revisions, а обрывки")
    sys.exit(1)
if len(repos) < 2:
    print(f"[FAIL] в снимке только {repos}: ревизия обязана покрывать оба апстрима")
    sys.exit(1)
body = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
# Каждое число из живого снимка обязано упоминаться в письменной ревизии, иначе ревизия
# описывает прежнее состояние, а не снятое.
missing = [str(n) for n in nums if str(n) not in body]
joined = ", ".join(repos)
print(f"записей PR={len(rows)} по {len(repos)} репо ({joined}), "
      f"ревизия={pathlib.Path(sys.argv[2]).stat().st_size} байт, не упомянутых номеров={len(missing)}")
if missing:
    print(f"[FAIL] в pr-revision нет строки по PR {missing} — ревизия отстала от снимка")
    sys.exit(1)
PY' "$SESS31"

note "=== Часть 4: меры готовности комплекта ==="
# Одна мера вместо inline-цикла: та же patch-id-сверка, но с двумя вещами, которых в цикле не было.
# Покрытие строк для каждого "+" коммита (переупакованный мержем diff остаётся непокрытым по
# patch-id, хотя содержимое в дереве лежит - раньше такой коммит краснил гейт ложно) и негативный
# контроль gdn-step0: без него зелёный читался бы и на пустом входе, и на мере, которая не
# различает покрытие.
run "точка истины kit-all полна (patch-id + контроль)" \
  python -X utf8 "$S/coverage_kitall_patchid_2026-11-11.py" --repo "$P/engine" --target kit-all
gate "GDN: вливание условлено планом §4.1 — требует записанного вердикта" '
  br=gdn-step0
  plus=$(git -C "$1/engine" cherry kit-all "$br" | grep -c "^+" || true)
  echo "коммитов $br вне kit-all: $plus"
  if [ "$plus" -gt 0 ]; then
    # Не влито — законно только с явным вердиктом в docs (go → влить, no-go → записать причину).
    # Искать вердикт по всему docs/research нельзя: grep -l по слову «gdn» первым выдаёт
    # сегментный файл с ругательным именем, где GDN упомянут мельком. Вердикт обязан жить
    # в паре rejected-levers и быть привязан к имени набора, иначе мера подтверждается
    # любым упоминанием, а краснеть будет только про пустоту.
    for f in "$1/docs/research/rejected-levers.ru.md" "$1/docs/research/rejected-levers.md"; do
      [ -s "$f" ] || { echo "нет $f — вердикт не записан, проверка не состоялась"; exit 2; }
      grep -q "$br" "$f" || { echo "в $f нет строки с $br — вердикт не привязан к набору"; exit 1; }
      grep -qiE "no-go|rejected|отклон" "$f" || { echo "в $f нет слова вердикта"; exit 1; }
    done
    echo "вердикт no-go по $br записан в пару rejected-levers (RU+EN)"
  else
    echo "набор уже покрыт kit-all — вердикт не блокирующий"
  fi' "$P"
gate "в docs нет сегментных имён вида …-13-23md-0NNN (§2.5: мусорных имён 0)" '
  # Инвариант §2.5 дословно: имя, собранное из хвоста экспорта (`…-13-23md-0403.md`), не должно
  # встречаться. Имена из темы пользовательского консоля (в том числе резкие) — другое: их
  # придумал не парсер, а сам разговор, и план их не запрещает, поэтому они только печатаются
  # справкой, а не красным.
  bad=$(find "$1/docs" -type f -name "*.md" \
        -regextype posix-extended -regex ".*md-[0-9]{3,4}\.md" | wc -l)
  tail=$(find "$1/docs" -type f -name "*.md" \
        -regextype posix-extended -regex ".*-[0-9]{2}-[0-9]{2}md.*" | wc -l)
  topics=$(grep -rIl "<!-- inbox:" "$1/docs" --include="*.md" 2>/dev/null | wc -l)
  echo "имён с хвостом -0NNN.md: $bad; имён с хвостом экспорта: $tail; документов автоматики всего: $topics"
  [ "$bad" -eq 0 ] && [ "$tail" -eq 0 ]' "$P"
run "zip открывается, пути корректны"   python -X utf8 "$S/check_kit_zip_2026-11-11.py"
run "recommend: правила против замеров" python -X utf8 "$KIT/recommend.py" --selftest
run "detect: саботаж и классы железа"   python -X utf8 "$KIT/detect.py" --selftest
run "classify: пороги класса машины"    python -X utf8 "$KIT/classify.py" --selftest
gate "cubin нужных архитектур в бинарниках с CUDA-кодом" '
  [ -x "$1" ] || { echo "[FAIL] нет cuobjdump по пути $1 — проверка не состоялась, а не «архитектур нет»"; exit 2; }
  # Черновые коды: у Strata ядра сидят в самом exe, у llama — в ggml-cuda.dll (llama-server.exe
  # fatbinary не содержит, и требовать от него sm_* значило бы красеть на пустой мерке).
  # Для Blackwell годится и sm_120, и sm_120a: второй — ускоренный вариант того же 120-го.
  for f in strata.exe strata-q36.exe ggml-cuda.dll; do
    [ -f "$2/bin/$f" ] || { echo "[FAIL] нет бинарника $2/bin/$f — проверка не состоялась"; exit 2; }
    elf=$("$1" --list-elf "$2/bin/$f" 2>/dev/null | grep -oE "sm_[0-9]+[a-z]*" | sort -u | paste -sd" " -)
    [ -n "$elf" ] || { echo "[FAIL] $1 по $f не вернул ни одного sm_* — мерка не снята"; exit 2; }
    echo "  $f: cubin =$elf"
    for a in 86 89 120; do
      case " $elf " in
        *" sm_$a "*|*" sm_${a}a "*) ;;
        *) echo "нет cubin для sm_$a (ни sm_$a, ни sm_${a}a) в $f"; exit 1;;
      esac
    done
  done
  ptx=0
  for f in strata.exe strata-q36.exe ggml-cuda.dll; do
    n=$("$1" --list-ptx "$2/bin/$f" 2>/dev/null | grep -c "compute_")
    ptx=$((ptx + n))
  done
  echo "записей PTX во всех трёх: $ptx (0 значит, что карта вне sm_86/89/120 ядер не запустит — это факт для README)"
  echo "sm_86/89/120 покрыты cubin-ами во всех носителях CUDA-кода"' "$CU" "$DIST"
gate "переносимость: в распакованном архиве нет путей стенда (§4.5)" '
  # Предмет меры — то, что уезжает пользователю, а не рабочее дерево: kit/run/ комплект пишет
  # сам при первом запуске на ЛЮБОЙ машине (там оказывается путь модели этой машины), а
  # build-лог и .partial.json — локальные носители съёмки, которых в манифесте упаковки нет.
  # Греп по дереву поэтому краснел и на чужой машине, и на нашей, и молчал про настоящий риск.
  tmp="$SESS/portability-extract"; rm -rf "$tmp" 2>/dev/null; mkdir -p "$tmp"
  /c/Windows/System32/tar.exe -xf "$1" -C "$tmp" || { echo "[FAIL] архив не распаковался — проверка не состоялась"; exit 2; }
  n=$(find "$tmp" -type f | wc -l)
  [ "$n" -gt 0 ] || { echo "[FAIL] распаковано 0 файлов — проверка не состоялась"; exit 2; }
  # -a (--text) ПЕРЕБИВАЕТ -I: с ним grep читал DLL и EXE как текст, и 155 «упоминаний» дали
  # именно бинарники (пути сборки CUDA-библиотек поставщика). Без -a тот же вход даёт 0.
  hits=$(grep -rIoE -e "D:[\\/]" -e "F:[\\/]" -e "C:[\\/]Users" "$tmp" 2>/dev/null | wc -l)
  texts=$(find "$tmp" -type f ! \( -name "*.dll" -o -name "*.exe" -o -name "*.pyc" -o -name "*.gguf" \) | wc -l)
  echo "распаковано файлов: $n; текстовых просмотрено: $texts; упоминаний путей стенда: $hits"
  [ "$texts" -gt 0 ] || { echo "[FAIL] текстовых файлов в архиве нет — проверка не состоялась"; exit 2; }
  [ "$hits" -eq 0 ]' "$ZIP"
gate "дерево комплекта не содержит локального мусора вне манифеста" '
  # Отдельная местка про то, что в дереве не должно быть никогда: сборочные логи, partial-носители
  # одно-движковой съёмки и локальный run/ state. Прежняя «переносимость» считала их утечкой
  # путей и краснела по делу, но по неправильному предмету: в zip они не едут.
  logs=$(find "$1" -maxdepth 2 -type f \( -name "*.log" -o -name "*.partial.json" \) | wc -l)
  run=$(find "$1/kit/run" -maxdepth 1 -type f 2>/dev/null | wc -l)
  echo "логов: $logs; partial-носителей: $(find "$1" -maxdepth 2 -name "*.partial.json" | wc -l); файлов в kit/run: $run"
  extra=$(find "$1" -maxdepth 2 -type f \( -name "*.log" -o -name "*.partial.json" \) -printf "%f\n" | paste -sd" " -)
  [ -n "$extra" ] && echo "вне манифеста: $extra"
  [ "$logs" -eq 0 ] && [ "$run" -eq 0 ]' "$DIST"
gate "переносимость исходников комплекта" '
  # Та же мера, что и для дерева dist: прежний вызов ловил только `D:\\` в двойном эскейпе
  # и с -a читал бинарники; исходники kits живут в harness/kit и обязаны быть чисты и в
  # слэшевом, и в обратном виде пути.
  hits=$(grep -rIoE -e "D:[\\/]" -e "F:[\\/]" -e "C:[\\/]Users" "$1" --exclude-dir=run 2>/dev/null | wc -l)
  files=$(find "$1" -type f -not -path "*/run/*" | wc -l)
  echo "упоминаний путей стенда в harness/kit: $hits (файлов просмотрено: $files)"
  [ "$files" -gt 0 ] || { echo "[FAIL] каталог $1 пуст — проверка не состоялась"; exit 2; }
  [ "$hits" -eq 0 ]' "$KIT"
run "утечки в файлах комплекта"         python -X utf8 'E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py' --prose "$KIT/README.ru.md" "$KIT/README.en.md" "$KIT/detect.py" "$KIT/classify.py" "$KIT/recommend.py" "$KIT/gguf_meta.py" "$KIT/models.json" "$KIT/START.bat" "$KIT/start.ps1" "$P/docs/reports/2026-11-11-portable-kit.md"
gate "вес комплекта опубликован" '
  # Отсутствие архива обязано читаться отдельной строкой: `wc -c < ""` даёт пустое z, и проверка
  # «вес больше 100 МБ» падает с «integer expression expected» - красный без причины, который
  # легко спутать с «комплект лёгкий».
  a="'"$ZIP"'"
  [ -n "$a" ] && [ -f "$a" ] || { echo "[FAIL] нет архива по имени из меры: «$a» — проверка не состоялась"; exit 2; }
  z=$(wc -c < "$a"); d=$(du -sk "$1" | cut -f1)
  echo "zip=$z байт, дерево=${d} КиБ"
  grep -q "$(( z / 1048576 ))" "$P/docs/reports/2026-11-11-portable-kit.md" || echo "справка: размер в отчёте округлён иначе"
  [ "$z" -gt 100000000 ]' "$DIST"
gate "один клик: строка запуска с живой модели равна подбору (§4.5)" '
  [ -f "$3" ] || { echo "[FAIL] нет модели $3 — проверка не состоялась, а не «строка напечатана»"; exit 2; }
  out="$SESS/one-click.log"
  "$1" -NoProfile -ExecutionPolicy Bypass -File "$2/start.ps1" -Gguf "$3" -DryRun > "$out" 2>&1
  rc=$?
  if grep -qa CategoryInfo "$out"; then
    echo "[FAIL] в выводе PowerShell-шум CategoryInfo: stderr Python считается ошибкой, прогон обрывается"; exit 1
  fi
  line=$(grep -ao -- "--max-context [0-9]*" "$out" | grep -o "[0-9]*" | head -1)
  [ -n "$line" ] || { echo "[FAIL] rc=$rc, а в выводе нет --max-context — строка запуска не напечатана"; tail -n 4 "$out"; exit 1; }
  case "$rc" in
    0|1) ;;
    *) echo "[FAIL] rc=$rc на живой модели: комплект должен подобрать окно, а не отказать"; exit 1;;
  esac
  want=$(python -X utf8 - "$2/run/recommend.json" <<"PY"
import json, pathlib, sys
rec = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
print(rec["window"])
PY
) || { echo "[FAIL] не читается run/recommend.json — с чем сравнивать строку?"; exit 2; }
  echo "напечатано --max-context $line, подобрано $want, rc=$rc"
  [ "$line" = "$want" ] || { echo "окно в напечатанной строке не равно подобранному — показана не та строка, что стартует"; exit 1; }
  echo "строка запуска совпала с подбором"' "$PS" "$KIT" "$MODEL"
gate "битый вход: три отказа rc=2 с названной причиной (§4.5)" '
  tmp="$SESS/broken-input"; mkdir -p "$tmp"
  printf "not a gguf file at all\n" > "$tmp/broken.gguf"
  printf "{\"cpu\": {\"cores\": 4}}\n" > "$tmp/nocuda.json"
  bad=0
  for c in "нет-файла|-Gguf C:/no-such-dir/z.gguf" \
           "gguf-без-мета|-Gguf $tmp/broken.gguf" \
           "без-cuda|-Gguf $tmp/broken.gguf -FakeConfig $tmp/nocuda.json"; do
    name=${c%%|*}; args=${c#*|}
    log="$tmp/$name.log"
    "$1" -NoProfile -ExecutionPolicy Bypass -File "$2/start.ps1" $args -DryRun > "$log" 2>&1
    rc=$?
    why=$(grep -aE "\[FAIL\]|ОТКАЗ" "$log" | head -1 | cut -c1-110)
    printf "  %-14s rc=%s  %s\n" "$name" "$rc" "$why"
    [ "$rc" -eq 2 ] || { echo "$name: rc=$rc вместо 2 — молчаливый успех на битом входе"; bad=$((bad + 1)); }
    [ -n "$why" ] || { echo "$name: отказ есть, причины в выводе нет"; bad=$((bad + 1)); }
  done
  [ "$bad" -eq 0 ] || { echo "нарушений порога: $bad из 3"; exit 1; }
  echo "все три битых входа отвергнуты с причиной"' "$PS" "$KIT"
gate "детект на фейках: пять классов сквозным прогоном detect -> classify (§4.5)" '
  python -X utf8 - "$1" "$SESS/fake-classes" <<"PY"
import json, pathlib, subprocess, sys
kit, tmp = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
tmp.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(kit))
import classify
if not classify.FAKES:
    print("[FAIL] в classify.py нет списка FAKES — проверять нечем, мерка не снята")
    sys.exit(2)
bad = 0
for name, want, cfg in classify.FAKES:
    src = tmp / (name + ".json")
    src.write_text(json.dumps(cfg), encoding="utf-8")
    det = tmp / (name + "-detect.json")
    d = subprocess.run([sys.executable, "-X", "utf8", str(kit / "detect.py"),
                        "--fake-config", str(src), "--out", str(det)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if d.returncode not in (0, 1) or not det.exists():
        print(f"  {name}: detect rc={d.returncode}, файла нет - проверка не состоялась")
        bad += 1
        continue
    c = subprocess.run([sys.executable, "-X", "utf8", str(kit / "classify.py"), "--config", str(det)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    body = c.stdout[c.stdout.find("{"):] if "{" in c.stdout else ""
    if not body:
        print(f"  {name}: classify не вернул JSON (rc={c.returncode}) - класс не снят")
        bad += 1
        continue
    res = json.loads(body)
    got = res.get("class")
    warns = len(res.get("warnings", []))
    if got is None:
        print(f"  {name}: classify не вернул поля class - мерка не снята")
        bad += 1
        continue
    note = ""
    if name.startswith("weak"):
        note = ", предупреждений=" + str(warns)
        if warns == 0:
            print(f"  {name}: у слабой машины нет предупреждений - порог не выполнен")
            bad += 1
    print(f"  {name}: класс={got} (ожидался {want}) через detect --fake-config{note}")
    if got != want:
        bad += 1
print(f"классов сверено: {len(classify.FAKES)}, нарушений: {bad}")
if bad:
    sys.exit(1)
PY
' "$KIT"
gate "копии комплекта в оба форка равны точке истины и лежат в истории (§4.6)" '
  names=$(ls "$1" | grep -v -E "^(run|__pycache__)$")
  total=$(printf "%s\n" $names | wc -l)
  pairs=0; bad=""
  for f in $names; do
    for dest in "$2/engine/packaging/kit/$f" "$3/bench-3060ti/kit/$f"; do
      [ -f "$dest" ] || { echo "нет копии $f: $dest"; exit 1; }
      a=$(tr -d "\r" < "$1/$f" | md5sum | cut -c1-12)
      b=$(tr -d "\r" < "$dest" | md5sum | cut -c1-12)
      [ "$a" = "$b" ] || bad="$bad $f"
      pairs=$((pairs + 1))
    done
  done
  eh=$(git -C "$2/engine" log --oneline -- packaging/kit | wc -l)
  lh=$(git -C "$3" log --oneline -- bench-3060ti/kit | wc -l)
  dirty=$(git -C "$2/harness" status --porcelain -- kit | wc -l)
  echo "исходников: $total, свёрнено пар: $pairs, расхождений: $(printf "%s" "$bad" | wc -w), коммитов с копией Strata=$eh llama=$lh, незакоммиченного в harness/kit: $dirty"
  [ "$pairs" -eq "$((total * 2))" ] || { echo "сверка не состоялась: пар $pairs вместо $((total * 2))"; exit 2; }
  [ -z "${bad# }" ] || { echo "копии отстают от точки истины по:$bad"; exit 1; }
  [ "$eh" -gt 0 ] && [ "$lh" -gt 0 ] || { echo "копии нет в истории одного из форков — опубликована только рабочим деревом"; exit 1; }
  [ "$dirty" -eq 0 ] || { echo "точка истины harness/kit не закоммичена ($dirty строк) — копия в форки ушла из рабочего дерева"; exit 1; }
  echo "копии совпадают с точкой истины и закоммичены в оба форка"' "$KIT" "$P" "$L"

note ""
if [ -n "${ONLY:-}" ]; then
  # Выборочный прогон не имеет права читаться как «всё зелёное»: без этой строки итог
  # «красных = 0» на одном гейте выглядит как принятая сводка.
  note "ИТОГ: прогон выборочный (ONLY=$ONLY), красных строк = $FAILED — это НЕ полная сводка"
else
  note "ИТОГ: красных строк = $FAILED (0 — все местки зелёные)"
fi
exit $FAILED
