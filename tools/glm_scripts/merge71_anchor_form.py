# Перевод пяти строк матрицы UPSTREAM-F73230DBD в форму, которую резолвят гейт и JSON Schema.
# Режимы: --check (разбор + предпросмотр, режим по умолчанию), --apply (запись плана и носителей),
# --gate (пересъёмка гейта после записи). Идемпотентно: повторный --check после --apply не находит правок.
#
# Основания (сняты read-only `git grep -F` по refs плана с `:(exclude)docs`, 05.12):
#   i8-expert-q4opt   ours-якорь `i8_d_type t == 23` не подстрока: реальная строка ours:62
#                     `i8_d_type(int t) { return t == 20 || ... t == 23; }   // 23: IQ4_XS down (0216-accel P2)`;
#                     якорь = декларация без комментария (ведущее `//` ломает anchor_exists через path_in_ref),
#                     1 вхождение в ours (62) и в кандидате (65), 0 в upstream.
#                     upstream-якорь STRATA_Q4_OPT живёт на строке 62, а не 66.
#   iq-kernels-pascal ours-литерал `cc_major_of(major) == 7` отсутствует в кандидате (upstream переименовал
#                     в `cc_of(major, minor) == 70`); общий хвост той же строки `sm > 0, (size_t) sm,
#                     (size_t) res` даёт по одному вхождению на ours 6669 / upstream 6890 / candidate 6675.
#                     Поля candidateAnchor и anchorLocations.candidate схемой не описаны
#                     (matrixItem additionalProperties=false) -> удалены, форма перенесена в compatibility.candidate.
#   moe-fused-iq-xs   upstream-якорь `native_w11_kernel<T_Q5_K>` не существует ни в upstream, ни в ours
#                     (подстрока ловилась только в docs, т. е. в самом плане); взят реальный предикат
#                     sw_gu256 upstream:211. ours-якорь `T_IQ4_XS` слишком общий (31 вхождение) и
#                     anchorLocations.ours.line 4024 указывает не на него -> `default: launch<T_IQ4_XS, true>`
#                     (ours 4096, upstream 3982, candidate 4113).
#   inkling-fit-fp8kv ours-якорь `resident_parallel(table)` не подстрока нигде, а номер строки 896
#                     превышал длину ours-файла (710 строк). ours-вызов является префиксом кандидатного,
#                     поэтому `resident_parallel(build, vram_gib, ... dspark=dspark` резолвится и в ours (710),
#                     и в кандидате (895) - candidateAnchor не требуется.
#   check-yml-removed форк удалил .github/workflows/check.yml (11cbea3a8), поэтому ours-строка в этом файле
#                     не существует физически, а sentinel `removed-by-fork` был выдумкой. Якорь переведён на
#                     живой ours CI-файл kit-build.yml:2 (байт-в-байт равен кандидату, sha256 ab1d86de...),
#                     upstream-якорь исправлен на фактический `shard: "1/4"` (check.yml:121, с кавычками),
#                     anchorStatus -> preserved (состояние ours через мерж не изменилось).
import argparse, json, pathlib, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
TASK = "docs/workflow/tasks/UPSTREAM-F73230DBD"
PLAN = REPO / TASK / "merge-plan.json"
ANCHORS = REPO / TASK / "evidence/anchors"
INDENT, ENSURE_ASCII = 1, False
OURS = "5cf895ea93090869262658fada95486d72ddad2f"
UP = "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND = "sync/upstream-f73230dbd"
REFS = [OURS, UP, CAND]

I8_ANCHOR = ("i8_d_type(int t) { return t == 20 || t == 42 || t == 6 || t == 8 || t == 7 || "
             "t == 13 || t == 14 || t == 23; }")
PASCAL_ANCHOR = "sm > 0, (size_t) sm, (size_t) res"
MOE_OURS = "default: launch<T_IQ4_XS, true>"
MOE_UP = "(t == T_Q5_K || t == T_Q6_K) && D_ROWS_K % 256 == 0"
INK_OURS = ("resident_parallel(build, vram_gib, ram_gib, ctx, cap=int(table), "
            "backend=backend, desktop=desktop, sm=sm, dspark=dspark")
INK_UP = "sm=sm, dspark=dspark, fp8_kv=fp8_kv"
YML_OURS = "# Portable-комплект, автоматика: сборка серверов Страты по требованию."
YML_UP = 'shard: "1/4"'

ROWS = {
    "i8-expert-q4opt": {
        "oursAnchor": I8_ANCHOR,
        "upstreamAnchor": "STRATA_Q4_OPT",
        "anchorStatus": "adapted",
        "locations": {
            "ours": {"ref": OURS, "path": "engine/src/kernels/cuda/i8_expert.cuh", "line": 62, "symbol": I8_ANCHOR},
            "upstream": {"ref": UP, "path": "engine/src/kernels/cuda/i8_expert.cuh", "line": 62, "symbol": "STRATA_Q4_OPT"},
        },
        "compatibility": {"ours": [I8_ANCHOR, "i8_d_type(int t)"], "upstream": ["STRATA_Q4_OPT"]},
        "method": "symbol-search",
        "command": ["git", "grep", "-n", "-F", I8_ANCHOR, OURS, "--", "engine/src/kernels/cuda/i8_expert.cuh"],
        "notes": "Grep по ours даёт строку 62 целиком, якорь = её декларация без хвостового комментария: "
                 "подстроки `i8_d_type t == 23` в файле нет (между именем функции и `t == 23` стоит "
                 "`(int t) { return t == 20 || t == 42 || t == 6 || t == 8 || t == 7 || t == 13 || t == 14 || `). "
                 "Якорь уникален: 1 вхождение в ours (строка 62), 0 в upstream (его ветка down не держит t == 23), "
                 "1 в кандидате (строка 65 - наша #else-ветка, #ifdef STRATA_Q4_OPT над ней на строке 62). "
                 "Якорь = её декларация без хвостового комментария. Проверено: "
                 "merge_gate/gitops.py в anchor_exists сначала вызывает path_in_ref (git ls-tree -z --full-tree "
                 "<ref> -- <якорь>), а git отказывает по пути, начинающемуся с `//` («is outside repository»), и "
                 "git отказывает по пути, начинающемуся с `//` («is outside repository»), и `check` падает в "
                 "result=invalid rc=2 вместо списка блокеров. Это дефект носителя якоря, а не плана: проверено "
                 "зондом ls-tree по всем девяти якорям матрицы - rc=0 у всех, кроме варианта с `//`.",
        "reason": "Гибрид: upstream Q4_OPT-ветка плюс наши типы 20 (gu) и 23 (down) в обеих ветках.",
    },
    "iq-kernels-pascal": {
        "oursAnchor": PASCAL_ANCHOR,
        "upstreamAnchor": "pascal && major == 6 && minor == 1",
        "anchorStatus": "adapted",
        "locations": {
            "ours": {"ref": OURS, "path": "engine/src/kernels/cuda/iq_kernels.cu", "line": 6669, "symbol": PASCAL_ANCHOR},
            "upstream": {"ref": UP, "path": "engine/src/kernels/cuda/iq_kernels.cu", "line": 6890, "symbol": PASCAL_ANCHOR},
        },
        "compatibility": {"ours": ["cc_major_of(major) == 7", PASCAL_ANCHOR],
                          "upstream": ["pascal && major == 6 && minor == 1", PASCAL_ANCHOR],
                          "candidate": ["volta && strata::cc_of(major, minor) == 70", "pascal && major == 6 && minor == 1"]},
        "method": "symbol-search",
        "command": ["git", "grep", "-n", "-F", PASCAL_ANCHOR, OURS, "--", "engine/src/kernels/cuda/iq_kernels.cu"],
        "notes": "Наш литерал `cc_major_of(major) == 7` в кандидате переименован upstream'ом в "
                 "`volta && strata::cc_of(major, minor) == 70`, поэтому как oursAnchor он не резолвится в кандидате. "
                 "Якорь - общий хвост того же утверждения `per[dev] = {...}`, по одному вхождению на всех трёх "
                 "ревизиях (ours 6669, upstream 6890, кандидат 6675); адаптированная форма описана в "
                 "compatibility.candidate и в носителе, а не в отдельном якорном поле: merge-plan.schema.json "
                 "запрещает дополнительные поля строки матрицы (additionalProperties=false), а гейт читает "
                 "candidateAnchor из gitops.py - расхождение передано ревьюеру N отдельным пунктом.",
        "reason": "Трёхстороннее слияние: конфликтная строка per[dev] принята в upstream-виде (volta + pascal, "
                  "4 поля), наше sm_70-условие входит в терминал volta; якорь - общий хвост строки, живущий "
                  "во всех трёх ревизиях.",
    },
    "moe-fused-iq-xs": {
        "oursAnchor": MOE_OURS,
        "upstreamAnchor": MOE_UP,
        "anchorStatus": "adapted",
        "locations": {
            "ours": {"ref": OURS, "path": "engine/src/prefill/moe_fused_iq.cu", "line": 4096, "symbol": MOE_OURS},
            "upstream": {"ref": UP, "path": "engine/src/prefill/moe_fused_iq.cu", "line": 211, "symbol": MOE_UP},
        },
        "compatibility": {"ours": [MOE_OURS, "T_IQ4_XS"], "upstream": [MOE_UP, "T_IQ4_NL"]},
        "method": "symbol-search",
        "command": ["git", "grep", "-n", "-F", MOE_OURS, OURS, "--", "engine/src/prefill/moe_fused_iq.cu"],
        "notes": "Прежний upstream-якорь `native_w11_kernel<T_Q5_K>` не существует ни в upstream, ни в ours: "
                 "2 «вхождения» в кандидате были в docs (текст самого плана), т. е. гейт находил якорь в нашей же "
                 "заявке. Взят фактический предикат upstream из sw_gu256 (строка 211: down-ветка Q5_K/Q6_K при "
                 "D_ROWS_K % 256 == 0, иначе IQ4_NL). ours-якорь был `T_IQ4_XS` - слишком общий (31 вхождение в "
                 "ours), а anchorLocations.ours.line 4024 указывал на std::copy, а не на ветку IQ4_XS; теперь это "
                 "строка 4096 (`default: launch<T_IQ4_XS, true>`), по два вхождения на реф (ww- и ws-блоки).",
        "reason": "Обе ветки независимы по d_type: наша IQ4_XS-ветка (default) сохранена, upstream constexpr-блок "
                  "Q5_K/Q6_K при D_ROWS_K % 256 == 0 принят как есть, fallback IQ4_NL жив.",
    },
    "inkling-fit-fp8kv": {
        "oursAnchor": INK_OURS,
        "upstreamAnchor": INK_UP,
        "anchorStatus": "adapted",
        "locations": {
            "ours": {"ref": OURS, "path": "terminal/strata_control/inkling_fit.py", "line": 710, "symbol": INK_OURS},
            "upstream": {"ref": UP, "path": "terminal/strata_control/inkling_fit.py", "line": 895, "symbol": INK_UP},
        },
        "compatibility": {"ours": [INK_OURS], "upstream": [INK_UP, "def resident_parallel(build: str"]},
        "method": "symbol-search",
        "command": ["git", "grep", "-n", "-F", INK_OURS, OURS, "--", "terminal/strata_control/inkling_fit.py"],
        "notes": "Прежний ours-якорь `resident_parallel(table)` не встречался нигде, а указанный номер строки 896 "
                 "больше ours-файла (710 строк; 896 - длина upstream-версии). ours-вызов является точным префиксом "
                 "кандидатного, поэтому один и тот же якорь резолвится в ours (710) и в кандидате (895) и "
                 "candidateAnchor не нужен; upstreamAnchor - фактический конец строки 895.",
        "reason": "Однострочная дельта upstream: в candidate вз upstream-вызов resident_parallel с fp8_kv; "
                  "наш вызов без нового аргумента был старой копией и сохранён только как ours-сторона якоря.",
    },
    "check-yml-removed": {
        "oursAnchor": YML_OURS,
        "upstreamAnchor": YML_UP,
        "anchorStatus": "preserved",
        "locations": {
            "ours": {"ref": OURS, "path": ".github/workflows/kit-build.yml", "line": 2, "symbol": YML_OURS},
            "upstream": {"ref": UP, "path": ".github/workflows/check.yml", "line": 121, "symbol": YML_UP},
        },
        "compatibility": {"ours": [YML_OURS], "upstream": [YML_UP, "py-tests"]},
        "method": "source-review",
        "command": ["git", "ls-tree", "--name-only", "-r", OURS, ".github/workflows"],
        "notes": "Удалённый форком файл не может дать ours-строку: в ours нет ни .github/workflows/check.yml, "
                 "ни текста `removed-by-fork` (прежний якорь был вымышленным маркером). Якорь переведён на живой "
                 "CI-файл форка kit-build.yml:2 - он байт-в-байт равен кандидатной версии (sha256 "
                 "ab1d86defefec8ef64eea5d059c205f23237f6131b8e3a33efce2a617e93c027 на ours и candidate), т. е. "
                 "состояние ours через мерж не изменилось: отсюда anchorStatus=preserved. Отсутствие check.yml "
                 "доказано ls-tree: ours и candidate - 3 файла (intel-runner, kit-build, kit-release), upstream - "
                 "13; upstream-якорь исправлен на фактический `shard: \"1/4\"` (с кавычками, check.yml:121).",
        "reason": "Удаление осознано (11cbea3a8): форк не использует upstream-пайплайн check.yml, его CI живёт в "
                  "kit-build/kit-release; upstream-шардинг py-tests к форку неприменим.",
    },
}

EVIDENCE = {
    "i8-expert-q4opt": """
Съёмка read-only, 05.12 (дерево кандидата не менялось); вхождения считаны с `:(exclude)docs`, чтобы текст
самого плана не подделывал попадание:
  git grep -n -F "%(i8)s" 5cf895ea9 -- engine/src/kernels/cuda/i8_expert.cuh
    -> 1 вхождение, строка 62 (полная строка ours: декларация + комментарии `// 23: IQ4_XS down (0216-accel P2)`
       и `// (13, 14: Q5_K / Q6_K down of UD-Q4_K_XL; ...)`)
  git grep -n -F "%(i8)s" f73230dbd -- engine/src/kernels/cuda/i8_expert.cuh
    -> 0 вхождений: upstream-ветки down держат `t == 12 || t == 20 || ...` (без 23) и `... || t == 14; }` без 23
  git grep -n -F "%(i8)s" sync/upstream-f73230dbd -- engine/src/kernels/cuda/i8_expert.cuh
    -> 1 вхождение, строка 65 (#else-ветка; над ней строка 62 = `#ifdef STRATA_Q4_OPT`, строка 63 = upstream-форма)
  git grep -n -F "STRATA_Q4_OPT" f73230dbd -- engine/src/kernels/cuda/i8_expert.cuh
    -> строки 62 и 1192 (в плане было указано 66)
Прежний якорь:
  git grep -n -F "i8_d_type t == 23" 5cf895ea9 -- engine/src/kernels/cuda/i8_expert.cuh -> 0 вхождений,
    т. е. ours-anchor-missing:i8-expert-q4opt был честной сработкой: подстроки в файле нет.
Форма якоря выбрана без ведущего `//`, потому что anchor_exists сначала прогоняет path_in_ref
(git ls-tree -z --full-tree <ref> -- <якорь>), а git отказывает строке, начинающейся с `//`
(«is outside repository»): план с таким якорем даёт result=invalid rc=2 вместо разбора блокеров.
""",
    "iq-kernels-pascal": """
Съёмка read-only, 05.12 (дерево кандидата не менялось):
  git grep -n -F "%(pascal)s" 5cf895ea9 -- engine/src/kernels/cuda/iq_kernels.cu
    -> 1 вхождение, строка 6669: `per[dev] = {strata::cc_major_of(major) == 7 && strata::cc_minor_of(minor) == 0
       && sm > 0, (size_t) sm, (size_t) res};`
  git grep -n -F "%(pascal)s" f73230dbd -- engine/src/kernels/cuda/iq_kernels.cu
    -> 1 вхождение, строка 6890: `per[dev] = {volta && strata::cc_of(major, minor) == 70 && sm > 0,
       (size_t) sm, (size_t) res, pascal && major == 6 && minor == 1};`
  git grep -n -F "%(pascal)s" sync/upstream-f73230dbd -- engine/src/kernels/cuda/iq_kernels.cu
    -> 1 вхождение, строка 6675 (upstream-форма + наш порядок полей сохранён)
Почему не прежний литерал: `cc_major_of(major) == 7` существует только в ours - upstream переименовал
хелпер в `cc_of(major, minor) == 70`, и гейт по этой причине давал ours-anchor-not-in-candidate.
Форма правки: candidateAnchor и anchorLocations.candidate из строки убраны, потому что
merge-plan.schema.json объявляет matrixItem с additionalProperties=false и не перечисляет эти поля,
а `upstream_merge.py check` грузит план именно со схемой (merge_gate/plan.py:539). Проверка гейтом
`check` (cli.py) схемы не делает - отсюда расхождение двух точек входа, оно передано ревьюеру N.
""",
    "moe-fused-iq-xs": """
Съёмка read-only, 05.12 (дерево кандидата не менялось):
  git grep -n -F "native_w11_kernel<T_Q5_K>" f73230dbd -- ':(exclude)docs' -> 0 вхождений
  git grep -n -F "native_w11_kernel<T_Q5_K>" sync/upstream-f73230dbd -> 2 вхождения, оба в docs (текст плана)
  git grep -n -F "%(moeup)s" f73230dbd -- engine/src/prefill/moe_fused_iq.cu
    -> строки 211 и 3118 (211 - предикат sw_gu256: down Q5_K/Q6_K только при D_ROWS_K % 256 == 0)
  git grep -n -F "%(moeours)s" 5cf895ea9 -- engine/src/prefill/moe_fused_iq.cu -> строки 4096 и 4156
  git grep -n -F "%(moeours)s" sync/upstream-f73230dbd -- engine/src/prefill/moe_fused_iq.cu -> строки 4113 и 4173
Вывод: upstreamAnchor ссылался на несуществующий шаблонный инстанс и «находился» только в наших же docs;
кроме того anchorLocations.ours.line 4024 указывал на `std::copy`, а не на IQ4_XS-ветку.
""",
    "inkling-fit-fp8kv": """
Съёмка read-only, 05.12 (дерево кандидата не менялось):
  git show 5cf895ea9:terminal/strata_control/inkling_fit.py | wc -l -> 710 строк
  git show f73230dbd:terminal/strata_control/inkling_fit.py | wc -l -> 896 строк (кандидат - те же 896)
  git grep -n -F "resident_parallel(table)" 5cf895ea9 -> 0 вхождений (якорь был выдуман)
  git grep -n -F "%(inkours)s" 5cf895ea9 -- terminal/strata_control/inkling_fit.py -> 1 вхождение, строка 710
  git grep -n -F "%(inkours)s" sync/upstream-f73230dbd -- terminal/strata_control/inkling_fit.py
    -> 1 вхождение, строка 895: ours-вызов является префиксом кандидатного (upstream добавил `, fp8_kv=fp8_kv`),
       поэтому один якорь резолвится в ours и в кандидате без отдельного candidateAnchor
  git grep -n -F "%(inkup)s" f73230dbd -- terminal/strata_control/inkling_fit.py -> 1 вхождение, строка 895
""",
    "check-yml-removed": """
Съёмка read-only, 05.12 (дерево кандидата не менялось):
  git ls-tree --name-only -r 5cf895ea9 .github/workflows
    -> intel-runner.yml, kit-build.yml, kit-release.yml (check.yml удалён форком, коммит 11cbea3a8)
  git ls-tree --name-only -r f73230dbd .github/workflows -> 13 файлов, включая check.yml
  git ls-tree --name-only -r sync/upstream-f73230dbd .github/workflows -> те же 3 файла (удаление сохранено)
  git grep -n -F "%(ymlup)s" f73230dbd -- .github/workflows/check.yml -> 1 вхождение, строка 121
     (в плане было `shard: 1/4` без кавычек - такой подстроки в файле нет)
  git show 5cf895ea9:.github/workflows/kit-build.yml | sha256sum -> ab1d86defefec8ef64eea5d059c205f23237f6131b8e3a33efce2a617e93c027
  git show sync/upstream-f73230dbd:.github/workflows/kit-build.yml | sha256sum -> то же значение
  git grep -n -F "%(ymlours)s" 5cf895ea9 -- .github/workflows/kit-build.yml -> 1 вхождение, строка 2
Вывод: sentinel `removed-by-fork` не являлся строкой ни одного файла; отсутствие check.yml в ours -
факт дерева, а не строки, поэтому oursAnchor переведён на живой CI-файл форка, а anchorStatus - в preserved.
""",
}


def fill(text, values):
    for key, val in values.items():
        if not isinstance(val, str):
            continue
        text = text.replace("%(" + key + ")s", val)
    if "%(" in text:
        raise SystemExit("ОТКАЗ: в шаблоне носителя остался незаполненный плейсхолдер")
    return text


def render(row_id, values):
    text = fill(EVIDENCE[row_id], values)
    return "id: %s\ndecision: %s\n" % (row_id, values["decision"]) + "".join(
        "%s: %s %s:%s (%s)\n" % (side, values["locations"][side]["ref"], values["locations"][side]["path"],
                                 values["locations"][side]["line"], values[side + "Anchor"])
        for side in ("ours", "upstream")) + "reason: %s\n" % values["reason"] + text


def load():
    raw = PLAN.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    redumped = (json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8")
    return raw, data, redumped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--gate", action="store_true")
    a = ap.parse_args()

    raw, data, redumped = load()
    print("исходник: %d Б | CR %d" % (len(raw), raw.count(b"\r")))
    if redumped != raw:
        print("ОТКАЗ: round-trip json.dump(indent=1, ensure_ascii=False) не воспроизводит план побайтово")
        return 2
    print("round-trip побайтово равен исходнику: True")

    by_id = {m["id"]: m for m in data["matrix"]}
    print("строк матрицы: %d" % len(by_id))
    touched = []
    for row_id, fx in ROWS.items():
        m = by_id[row_id]
        m["oursAnchor"], m["upstreamAnchor"], m["anchorStatus"] = fx["oursAnchor"], fx["upstreamAnchor"], fx["anchorStatus"]
        m["anchorLocations"] = {"ours": fx["locations"]["ours"], "upstream": fx["locations"]["upstream"]}
        m.pop("candidateAnchor", None)
        m["anchorMethod"] = {"method": fx["method"], "command": fx["command"], "checkedRefs": REFS, "notes": fx["notes"]}
        m["compatibility"].update(fx["compatibility"])
        m["reason"] = fx["reason"]
        touched.append(row_id)
    print("обновлено строк: %d -> %s" % (len(touched), ", ".join(sorted(touched))))

    if not a.apply:
        print("--check: план и носители не изменены")
        return 0

    PLAN.write_bytes((json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8"))
    print("план записан: %d -> %d Б | CR %d" % (len(raw), PLAN.stat().st_size, PLAN.read_bytes().count(b"\r")))
    subst = {"i8": I8_ANCHOR, "pascal": PASCAL_ANCHOR, "moeup": MOE_UP, "moeours": MOE_OURS,
             "inkours": INK_OURS, "inkup": INK_UP, "ymlup": YML_UP, "ymlours": YML_OURS}
    for row_id, fx in ROWS.items():
        body = render(row_id, {"decision": by_id[row_id]["decision"], "locations": fx["locations"],
                               "reason": fx["reason"], "oursAnchor": fx["oursAnchor"],
                               "upstreamAnchor": fx["upstreamAnchor"], **subst})
        path = ANCHORS / (row_id + ".txt")
        path.write_text(body, encoding="utf-8", newline="\n")
        print("носитель: %s %d Б | CR %d" % (path.name, len(body.encode("utf-8")), body.count("\r")))

    sys.path.insert(0, str(REPO / "tools"))
    from upstream_merge.merge_gate import GateError
    from upstream_merge.merge_gate.plan import validate_plan
    from upstream_merge.merge_gate.schema import validate_schema
    fresh = json.loads(PLAN.read_text(encoding="utf-8"))
    schema_path = REPO / "tools/upstream_merge/merge-plan.schema.json"
    for label, fn in (("validate_schema", lambda: validate_schema(fresh, json.loads(schema_path.read_text(encoding="utf-8")))),
                      ("validate_plan", lambda: validate_plan(fresh))):
        try:
            fn(); print("%s: OK" % label)
        except GateError as exc:
            print("%s: FAIL %s" % (label, str(exc)[:900]))

    if not a.gate:
        return 0
    g = subprocess.run([sys.executable, "-X", "utf8", "-m", "tools.upstream_merge.merge_gate.cli", "check",
                        "--repo", ".", "--plan", TASK + "/merge-plan.json", "--format", "json"],
                       cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
    pathlib.Path("C:/Projects/Strata-3060Ti/tmp/nmerge71/gate-A-anchor-form.json").write_text(g.stdout, encoding="utf-8")
    rep = json.loads(g.stdout)
    b = [x for x in rep.get("blockers", []) if isinstance(x, str)]
    import collections
    print("гейт rc=%d | result %s | блокеров %d" % (g.returncode, rep.get("result"), len(b)))
    for k, v in collections.Counter(x.split(":")[0] for x in b).most_common():
        print("   ", k, v)
    print("anchor-блокеры:", [x for x in b if "anchor" in x] or "нет")
    return 0


raise SystemExit(main())
