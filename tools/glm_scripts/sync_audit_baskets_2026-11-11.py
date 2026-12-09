#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Разносит коммиты вечернего синка по трём корзинам и печатает таблицы для аудита (§3.1).

Зачем скрипт, а не список «на глаз». План требует, чтобы у каждого коммита были корзина и якорь
`файл:строка`, а ревизия уже попадала в ложнокрасное ровно на арифметике: в уме 46 своих коммитов
делятся на 10/9/27 и сходятся, а в тексте расходятся на один. Здесь вход - файл меры
sync_audit_anchors_2026-11-11.py, то есть номер строки не переписывается руками вовсе, а проверка
двусторонняя: хеша вне диапазона в словаре быть не может, непокрытого коммита быть не может, и
сумма трёх корзин обязана равняться числу своих коммитов в диапазоне.

Мержи в корзинах не участвуют: их дельта - те же самые свои коммиты, уже посчитанные выше, и
вторая запись того же diff удвоила бы покрытие.

Запуск: python -X utf8 sync_audit_baskets_2026-11-11.py [--lang ru|en]
Коды: 0 разнесено и сверено, 1 сумма корзин не сошлась, 2 вход меры отсутствует/пуст или словарь
содержит хеш вне диапазона, либо кому-то из корзин 1-2 не хватает пояснения.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

SESS = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
SESS3 = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session")
# Мера llama переснята 12.11 по новому носителю: прежний файл 11.11 остаётся свидетельством
# дневного диапазона и не перезаписывается.
SRC = {"strata": SESS / "anchors-strata.txt", "llama": SESS3 / "anchors-llama.txt"}
LABEL = {
    "ru": {"strata": "Страта (upstream/main -> main)",
           "llama": "llama.cpp (origin/master -> kit-all-sync)"},
    "en": {"strata": "Strata (upstream/main -> main)",
           "llama": "llama.cpp (origin/master -> kit-all-sync)"},
}
# Диапазоны, снятые мерой sync_audit_anchors_2026-11-11.py: шапка таблицы обязана называть их,
# иначе цифра «коммитов 64» висяет без ссылки на то, относительно чего она мерилась.
RANGE = {"strata": "f1ba0511..c1ff07f1", "llama": "3d94ffe4..7bcbc04fb"}
WORD = {
    "ru": {"commits": "коммитов", "merges": "мержей", "own": "своих", "basket": "корзина",
           "sum": "сумма", "match": "СХОДИТСЯ", "diff": "РАСХОЖДЕНИЕ"},
    "en": {"commits": "commits", "merges": "merges", "own": "own", "basket": "basket",
           "sum": "sum", "match": "SUMS MATCH", "diff": "SUM MISMATCH"},
}
HEAD_RE = re.compile(r"коммитов=(\d+) \(мержей (\d+)\)")

# Корзина 1 - трогает наш код или профиль: 8 ГБ VRAM, 4 ядра, MoE с CPU-экспертами,
# окна 64k-160k, KV-кванты, FA, MTP, super-chunk.
B1 = {
    "strata": ["e008709d", "8c71c492", "7ee50cc8", "711a7e93", "feaa928f", "92f7e819",
               "794092c4", "9e8502b7", "ebe1fcc9", "1fea75a4"],
    "llama": ["9d7b2d739", "2e325dcd5", "ccd360f06",
              "17701e48d", "3e86ce2c2", "15759e0ca", "ac931b5bc", "cb44fdb18"],
}
# Корзина 2 - касается стенда (сборка, запуск, harness, вывод, который мы парсим), но не профиля.
B2 = {
    "strata": ["b7713cf4", "de57c839", "be9d5f50", "5d87c4d8", "bbf97633", "ca9c53c1",
               "40334701", "c28474dc", "27108a4f", "2b9df3fe"],
    "llama": ["03d6c824e", "7f24aacde", "71a6a114b", "b8abe41a5",
              "494d0f47b", "40f4f4ac9", "459ab1cdd", "cd4ed902e", "664f031f4", "2cbe0ec42"],
}

# Пояснения к корзинам 1 и 2: (что меняет, что делаем). Хеш и якорь берутся из меры, не отсюда.
GLOSS = {
    "ru": {
        "e008709d": ("кэш экспертов: отказ вопроса о свободной памяти печатается ошибком, "
                     "а не подменяется «0 free» (#5708, частично)",
                     "ровно та ловушка, на которой 04.11 мы приняли сток-запуск за регрессию; "
                     "при следующем синке сверить, что harness не парсит «0» как диагноз"),
        "8c71c492": ("вытесненный припаркованный разговор возвращает свою RAM системе (#5697)",
                     "31,87 ГиБ - наш дефицит; проверить, снимает ли это причину pinned OOM из сетки"),
        "7ee50cc8": ("разделение: каждая стадия оплачивает prompt-кредит своей картой (#5722)",
                     "наш super-chunk берёт те же слоты; сверить, что N=4 не считается по прежней "
                     "общей карточке"),
        "711a7e93": ("stall-отчёт спрашивает compute-поток prompt-пути, завершена ли работа",
                     "наш дамп GGML_CUDA_GRAPH_NODES/H2D делает то же с другой стороны - не дублировать"),
        "feaa928f": ("STRATA_RESIDENT_PIN распространяется и на автоматический копий в RAM; строка "
                     "про clamp больше не называет флаг",
                     "наш A/B пиннинга (37/41 против всех) дал no-go; перепроверить, не открылся ли "
                     "рычаг через автоматический копий"),
        "92f7e819": ("CPU-паритетные тесты в сборке на старом CPU пропускают только проверку bit-equality",
                    "наш гейт паритета квантов (§4.1, §4.3) на 4 ядрах именно такой - взять формулировку "
                    "апстрима, а не свою"),
        "794092c4": ("q36: окно, которое карта не держит, называется до отказа выделения памяти (#5715)",
                     "наши fit_max_tokens и лесенка окон - тот же вопрос с той же стороны; сверить "
                     "сообщение и таймаут старта"),
        "9e8502b7": ("Qwen3.6: рекомендует контекст, который влезает в карту, и говорит это до старта "
                     "(#5715)",
                     "наши профили окон заданы вручную; сверить, не предлагает ли апстрим другое число"),
        "ebe1fcc9": ("Qwen3.6: одна величина памяти разговора на токен и фиксированной доли карты "
                     "(#5715)",
                     "расчёт окна у нас опирается на те же константы - пересчитать 128k/160k после синка"),
        "1fea75a4": ("приложение: оценка контекста Qwen3.6 из собственных чисел каталога (#5715)",
                     "витрина и recommend берут то же значение - сверить с нашей сеткой окон"),
        "b7713cf4": ("папка сборки, у которой сменился CUDA toolkit, сбрасывает кэшированные пути "
                     "CUDA (#5717)",
                     "дефект перенесённого build-кэша, который мы ловили по CMAKE_HOME_DIRECTORY; "
                     "проверить на F:\\CUDA\\cuda-13.3"),
        "de57c839": ("calibrate собирает аргументы движка тем же кодом, что и сервер (#5720)",
                     "наши профили harness/config/*.json калибруются отдельно - сверить одну точку"),
        "be9d5f50": ("--model-path не падает на недоступной для записи папке и не пишет рядом с "
                     "чужими моделями",
                     "наши модели лежат на SSD D: вне дерева - проверить после синка"),
        "5d87c4d8": ("Windows: дочерний процесс попадает в kill-on-close job до своего запуска",
                     "наш serve-харнес бросает детей при таймауте 60 с - переносим их в job"),
        "bbf97633": ("STOP запроса, который закончился раньше, не бросает исключение ни в каком "
                     "состоянии трубы движка",
                     "наш harness останавливает serve по таймауту - проверить teardown на ускоренном "
                     "ответе"),
        "ca9c53c1": ("формулировки: строки prompt-пути в stall-отчёте и ошибка возобновления на "
                     "Windows приведены к утверждённому виду",
                     "эти строки парсит наш harness - сверить шаблоны до следующего замера"),
        "40334701": ("формулировки: строка свободной памяти и строки автоматического RAM-копия",
                     "то же: разбор вывода зависит от буквальной формы"),
        "c28474dc": ("автоматический RAM-копий: две строки в формулировке владельца от утра 11.11",
                     "наш пиннинг-замер читает эти строки - сверить после синка"),
        "27108a4f": ("docs: STRATA_RESIDENT_PIN=0 покрывает и автоматический RAM-копий",
                     "в README форка у нас своя таблица рычагов - дополнить ссылкой"),
        "2b9df3fe": ("печатный список --gpu значит одно во всех домах; строка help говорит, кто "
                     "выбирает Main",
                     "у нас одна карта и gpu_order мог остаться от стенда - проверить старт профиля"),
        "9d7b2d739": ("CUDA: FlashAttention-mma для размеров головы 40 и 72 (#30285)",
                       "наша плитка FA 4x32 измерена на своих размерах голов; проверить, попадает ли "
                       "UD-IQ3_S/HauhauCS в новые инстансы"),
        "2e325dcd5": ("backend: CUDA-графы пересобираются, когда изменились размеры кластера ядра "
                       "(#31284)",
                       "наш decode-граф и GGML_CUDA_GRAPH_NODES - перепроверить после синка"),
        "ccd360f06": ("llama: убраны не-слитые GDN и узлы графа, зависящие от ubatch (#32078)",
                       "наши свипы -ub и super-chunk строят графы по узлам; сверить счётчик узлов "
                       "из A5"),
        "03d6c824e": ("тесты: только публичный ggml-API",
                       "в комплектовой конфигурации тесты не строятся (LLAMA_BUILD_TESTS=OFF) - "
                       "приемочный прогон тестов отдельной задачей"),
        "7f24aacde": ("CPU: накопление V во flash-attention в F32 (#29810)",
                       "наш CPU-паритет и CPU-часть сетки - переснять, чтобы не принять новый "
                       "результат за регрессию"),
        "71a6a114b": ("quantize: путь к imatrix больше не утекает в метаданные GGUF",
                       "гигиена поставки комплекта: в GGUF рядом с моделью не должно быть нашего пути"),
        "b8abe41a5": ("vendor: cpp-httplib обновлён до 0.66.0",
                       "httplib едет в комплекте - проверить, что список зависимостей комплекта "
                       "не изменился по имени"),
        "17701e48d": ("состояние графов и concurrent stream вынесено из common.cuh в graph.cuh",
                      "сделано вечером 11.11: графовое состояние взято у апстрима, от наших "
                      "h2d-hooks в common.cuh остались 9 строк полей upload-потока в struct "
                      "ggml_backend_cuda_context (up_stream, up_events[], up_wait_event) - "
                      "ручного переноса не потребовалось"),
        "3e86ce2c2": ("переиспользование backend-планировщика при совместимых sched_params",
                      "проверить совместимость с нашим GGML_SCHED_COPIES (n_copies) на 96k и 128k"),
        "15759e0ca": ("пропуск проверки совместимости графа, когда граф переиспользуется",
                      "наш super-chunk пересобирает графы на чанке; сверить, что пропуск не прячет "
                      "реальную несовместимость"),
        "ac931b5bc": ("VMM-пул: резерв вдвое меньше и повтор при отказе cuMemAddressReserve",
                      "профиль 8 ГБ: меньше отказов выделения на длинном окне - переснять "
                      "VRAM-аудит сетки"),
        "494d0f47b": ("тесты точности и гейтинг точности src1 у MUL_MAT",
                      "в комплектовой конфигурации тесты не строятся - прогон тестов точности "
                      "отдельной задачей после синка"),
        "40f4f4ac9": ("все цепочки сэмплинга помечены выходами графа, чтобы убрать алиасинг узлов",
                      "наши SHA-повторы temp=0 (детерминизм #4059) - переснять: алиасинг мог "
                      "влиять на совпадение токенов"),
        "459ab1cdd": ("MMVF для BF16-матриц с малым числом строк при малых батчах",
                      "BF16 - не наш квант, но это ветка выбора ядра на decode; переснять tg-числа, "
                      "чтобы не принять сдвиг за регрессию"),
        "cd4ed902e": ("из mmvq.cu убраны неиспользуемые идентификаторы и параметры type_src0",
                      "MMVQ - наше decode-ядро на 8 ГБ (crossover 9-32); сверить, что разметка "
                      "вызовов не изменила выбор пути"),
        "cb44fdb18": ("граф: результаты переиспользуются между резервами планировщика, max_nodes "
                      "спрятан за set_max_nodes (#32089)",
                      "наш счётчик узлов decode-графа (A5) и свипы -ub: резерв больше не "
                      "пересоздаёт арены - переснять узлы и SHA temp=0, чтобы сдвиг арены не "
                      "принять за регрессию"),
        "664f031f4": ("ci: тестовые модели переехали в ggml-org-dev (#32096)",
                      "это единственный путь, где мы пересеклись с апстримом (наш хвост "
                      "tests/CMakeLists.txt с test-cuda-upload-stream): сверить, что тест остался "
                      "в сборке и download-models тянет модели из нового пространства"),
        "2cbe0ec42": ("server: починен --cors-origins и добавлена защита от DNS rebinding (#32098)",
                      "первичник README: дефолт --cors-origins = * и guard пропускает запрос целиком; "
                      "проверка Host включается при ограниченных origins, и её обходят localhost и "
                      "127.0.0.0/8 - наш стенд именно на них, а webui по имени машины придётся "
                      "перепроверить, если в профиле появится --cors-origins"),
    },
    "en": {
        "e008709d": ("expert cache: a failed free-memory query is printed with its error instead of "
                     "being passed off as \"0 free\" (#5708, part)",
                     "the very trap that made us read a stock run as a regression on 04.11; at the next "
                     "sync check that the harness no longer parses \"0\" as a diagnosis"),
        "8c71c492": ("an evicted parked conversation gives its RAM back to the system (#5697)",
                     "31.87 GiB is our shortage; check whether this removes the pinned-OOM cause in the grid"),
        "7ee50cc8": ("split: each stage prices its prompt loan on its own card (#5722)",
                     "our super-chunk takes the same slots; check that N=4 is not priced by the old shared card"),
        "711a7e93": ("the stall report asks the prompt path's compute stream whether its work is done",
                     "our GGML_CUDA_GRAPH_NODES/H2D dump does the same from the other side - do not duplicate"),
        "feaa928f": ("STRATA_RESIDENT_PIN also covers the automatic RAM copy; the clamp line names no flag",
                     "our pinning A/B (37/41 vs all) was no-go; re-check whether the automatic copy opens the lever"),
        "92f7e819": ("CPU parity tests in an older-CPU build skip only their bit-equality check",
                     "our quant parity gate (§4.1, §4.3) on 4 cores is exactly this - take the upstream wording"),
        "794092c4": ("q36: a context the card cannot hold is named before the allocation fails (#5715)",
                     "our fit_max_tokens and window ladder ask the same question; compare the message and the "
                     "start timeout"),
        "9e8502b7": ("Qwen3.6: recommends a context that fits the card and says it before the start (#5715)",
                     "our window profiles are hand-set; check that upstream does not propose a different figure"),
        "ebe1fcc9": ("Qwen3.6: one figure for conversation memory per token and the card's fixed share (#5715)",
                     "our window arithmetic uses the same constants; recompute 128k/160k after the sync"),
        "1fea75a4": ("app: Qwen3.6 context estimate from the catalog's own figures (#5715)",
                     "the showcase and recommend read the same value; compare with our grid of windows"),
        "b7713cf4": ("a build folder whose CUDA toolkit changed drops the cached CUDA paths (#5717)",
                     "the moved build-cache defect we caught via CMAKE_HOME_DIRECTORY; check against "
                     "F:\\CUDA\\cuda-13.3"),
        "de57c839": ("calibrate builds engine arguments with the engine program, as the server does (#5720)",
                     "our harness/config/*.json profiles are calibrated separately - reconcile the one source"),
        "be9d5f50": ("--model-path no longer fails on a folder Strata cannot write to, and writes nothing beside "
                     "the person's model files",
                     "our models live on SSD D: outside the tree - verify after the sync"),
        "5d87c4d8": ("Windows: a child is in the kill-on-close job before it runs, so what it starts at once is too",
                     "our serve harness drops children at the 60 s timeout - move them into the job"),
        "bbf97633": ("STOP of a request that ends early never raises, whatever state the engine's pipe is in",
                     "our harness stops serve on timeout - check the teardown on a fast answer"),
        "ca9c53c1": ("wording: the stall report's prompt lines and the Windows resume error in the approved wording",
                     "our harness parses these lines - align the templates before the next measurement"),
        "40334701": ("wording: the free-memory line and the automatic RAM copy's lines",
                     "same: the output parsing depends on the literal form"),
        "c28474dc": ("automatic RAM copy: two lines in the owner's wording of 11-11 morning",
                     "our pinning measurement reads these lines - verify after the sync"),
        "27108a4f": ("docs: STRATA_RESIDENT_PIN=0 also covers the automatic RAM copy",
                     "our fork README keeps its own lever table - add the reference"),
        "2b9df3fe": ("a typed --gpu list means the same in every home; the help line says who picks Main",
                     "we have one card and a gpu_order could survive from the stand - check the profile start"),
        "9d7b2d739": ("CUDA: FlashAttention-mma for head sizes 40 and 72 (#30285)",
                      "our FA 4x32 tile was measured on our own head sizes; check whether UD-IQ3_S/HauhauCS "
                      "land in the new instances"),
        "2e325dcd5": ("backend: CUDA graphs are re-instantiated when a kernel's cluster dims change (#31284)",
                      "our decode graph and GGML_CUDA_GRAPH_NODES - re-check after the sync"),
        "ccd360f06": ("llama: non-fused GDN and ubatch-dependent graph nodes removed (#32078)",
                      "our -ub sweeps and super-chunk build graphs per node; re-check the node counter from A5"),
        "03d6c824e": ("tests: use only the public ggml API",
                      "the kit configuration does not build tests (LLAMA_BUILD_TESTS=OFF) - an acceptance test "
                      "run stays a separate task"),
        "7f24aacde": ("CPU: accumulate flash-attention V in F32 (#29810)",
                      "our CPU parity and the CPU part of the grid - re-measure so a new result is not read as "
                      "a regression"),
        "71a6a114b": ("quantize: the imatrix path no longer leaks into GGUF metadata",
                      "kit delivery hygiene: our path must not sit inside a shipped GGUF"),
        "b8abe41a5": ("vendor: cpp-httplib updated to 0.66.0",
                      "httplib ships in the kit - check the kit dependency register did not change by name"),
        "17701e48d": ("graph and concurrent-stream state moved out of common.cuh into graph.cuh",
                      "done on the evening of 11.11: the graph state is taken from upstream, and of our "
                      "h2d-hooks in common.cuh only 9 upload-stream fields of struct "
                      "ggml_backend_cuda_context survive (up_stream, up_events[], up_wait_event) - no "
                      "manual porting was needed"),
        "3e86ce2c2": ("the backend scheduler is reused when sched_params are compatible",
                      "check compatibility with our GGML_SCHED_COPIES (n_copies) at 96k and 128k"),
        "15759e0ca": ("the graph compatibility check is skipped when the graph is reused",
                      "our super-chunk re-creates graphs per chunk; check the skip does not hide a real "
                      "incompatibility"),
        "ac931b5bc": ("VMM pool: reservation halved, with a retry when cuMemAddressReserve fails",
                      "the 8 GB profile: fewer allocation failures on a long window - re-shoot the "
                      "VRAM audit of the grid"),
        "494d0f47b": ("precision tests and gating of MUL_MAT src1 precision",
                      "the kit configuration does not build tests - an accuracy test run stays a "
                      "separate task after the sync"),
        "40f4f4ac9": ("every sampling chain is marked as a graph output to remove aliasing",
                      "our SHA repeats at temp=0 (determinism #4059) - re-shoot: the aliasing could have "
                      "affected token equality"),
        "459ab1cdd": ("MMVF used for BF16 matrices of few rows at small batch sizes",
                      "BF16 is not our quant, but this is a decode kernel-selection branch - re-shoot the "
                      "tg figures so a shift is not read as a regression"),
        "cd4ed902e": ("unused ids and type_src0 parameters removed from mmvq.cu",
                      "MMVQ is our 8 GB decode kernel (the 9-32 crossover); check the call cleanup did not "
                      "change which path is chosen"),
        "cb44fdb18": ("graph: result instances are reused across scheduler reserves, max_nodes moved "
                      "behind set_max_nodes (#32089)",
                      "our decode-graph node counter (A5) and the -ub sweeps: the reserve no longer "
                      "recreates arenas - re-shoot the node counts and the temp=0 SHA so an arena shift "
                      "is not read as a regression"),
        "664f031f4": ("ci: test models moved to ggml-org-dev (#32096)",
                      "this is the one path where we intersect upstream (our test-cuda-upload-stream tail "
                      "in tests/CMakeLists.txt): check the target still builds and download-models pulls "
                      "from the new namespace"),
        "2cbe0ec42": ("server: --cors-origins handling fixed and a DNS rebinding guard added (#32098)",
                     "the primary README says the default --cors-origins is * and the guard then passes "
                     "everything; the Host check only bites with restricted origins, and localhost and "
                     "127.0.0.0/8 pass it - our rig runs on exactly those, a webui opened by machine name "
                     "needs a re-check if a profile ever sets --cors-origins"),
    },
}


def parse(path: pathlib.Path) -> tuple[list[tuple[str, str, str]], int, int]:
    """([(хеш, subject, якорь)], всего коммитов, мержей из шапки меры) либо None - вход не годится."""
    if not path.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет входа меры %s - сначала прогнать "
              "sync_audit_anchors_2026-11-11.py" % path)
        return None
    n = merges = -1
    rows = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        m = HEAD_RE.search(ln)
        if m:
            n, merges = int(m.group(1)), int(m.group(2))
            continue
        if "|" in ln:
            parts = [p.strip() for p in ln.strip().split("|", 2)]
            if len(parts) == 3:
                rows.append((parts[0], parts[1], parts[2]))
    if not rows or n < 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s - нет шапки меры или строк коммитов" % path)
        return None
    return rows, n, merges


def emit(repo: str, lang: str) -> tuple[int, int]:
    """(код отказа, сумма проблем по арифметике)."""
    got = parse(SRC[repo])
    if got is None:
        return 2, 0
    rows, n, merges = got
    own = [r for r in rows if "мерж апстрима" not in r[2]]
    by = {h: (s, a) for h, s, a in own}
    if len(by) != len(own):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ %s: в мере дубликаты хешей (%d строк, %d уникальных)"
              % (repo, len(own), len(by)))
        return 2, 0
    if len(own) + merges != n:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ %s: своих %d + мержей %d не равны коммитам диапазона %d"
              % (repo, len(own), merges, n))
        return 2, 0
    b1, b2 = B1[repo], B2[repo]
    classified = b1 + b2
    if len(set(classified)) != len(classified):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ %s: один хеш стоит в двух корзинах" % repo)
        return 2, 0
    extra = [h for h in classified if h not in by]
    if extra:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ %s: в словаре корзин есть хеши вне диапазона: %s"
              % (repo, ", ".join(extra)))
        return 2, 0
    rest = [h for h in by if h not in set(classified)]
    nogloss = [h for h in classified if h not in GLOSS[lang]]
    if nogloss:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ %s: нет пояснения для %s" % (repo, ", ".join(nogloss)))
        return 2, 0
    bad = 0
    w = WORD[lang]
    total = len(b1) + len(b2) + len(rest)
    print("### %s [%s]: %s %d, %s %d, %s %d | %s 1 = %d, %s 2 = %d, "
          "%s 3 = %d, %s %d %s"
          % (LABEL[lang][repo], RANGE[repo], w["commits"], n, w["merges"], merges,
             w["own"], len(own), w["basket"], len(b1), w["basket"], len(b2), w["basket"],
             len(rest), w["sum"], total, w["match"] if total == len(own) else w["diff"]))
    if total != len(own):
        bad = 1
    g = GLOSS[lang]
    head = ("| коммит | что меняет | якорь | что делаем |" if lang == "ru"
            else "| commit | what it changes | anchor | what we do |")
    for bucket in (b1, b2):
        print(head)
        print("|---|---|---|---|")
        for h in bucket:
            subj, anchor = by[h]
            what, action = g[h]
            print("| `%s` | %s | `%s` | %s |" % (h, what, anchor, action))
        print()
    if lang == "ru":
        print("| коммит | subject апстрима |")
    else:
        print("| commit | upstream subject |")
    print("|---|---|")
    for h in rest:
        print("| `%s` | %s |" % (h, by[h][0]))
    print()
    return 0, bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="ru", choices=["ru", "en"])
    a = ap.parse_args()
    rc = 0
    bad = 0
    for repo in ("strata", "llama"):
        r, b = emit(repo, a.lang)
        rc = max(rc, r)
        bad += b
    if rc:
        return 2
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
