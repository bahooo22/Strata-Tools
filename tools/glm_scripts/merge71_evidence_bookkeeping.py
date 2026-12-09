# Внесение `revision` и `details` в секцию `evidence` merge-плана UPSTREAM-F73230DBD.
# Режимы: --check (только разбор и предпросмотр), --apply (запись), --gate (пересъёмка гейта после записи).
# Идемпотентно: поле, уже присутствующее в категории, не перезаписывается.
# Форматирование файла сохраняется: проверка побайтового равенства json.dump исходнику обязательна
# перед любой записью, иначе скрипт отказывается писать.
import argparse, json, pathlib, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
PLAN = REPO / "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"
INDENT, ENSURE_ASCII = 1, False  # план сериализован с indent=1: round-trip обязан воспроизводить его побайтово

DETAILS = {
    "build": "Сборка на этом пине не переснималась: инкрементальный прогон rc=0 после 39c5b3d93 "
             "(strata.exe 198 202 880 Б, strata-q36.exe 110 091 776 Б, CUDA 13.3, MSVC 14.51, "
             "sm_86;89;120), журнал лежит вне репозитория в G:/tmp/build-f73230. Статус будет "
             "переведён в passed отдельным коммитом вместе с перенесённым носителем и argv-командой съёма.",
    "tests": "Полный pytest terminal/tests запущен на коде этого пина в 12:29Z с флагом -s и "
             "TEMP/TMP на томе C: (носитель tmp/nmerge71/pytest-75213cdf2.out); между тестируемым "
             "пином 75213cdf2 и этим кода не менялось - различие только в плане. Числа падений и "
             "контроль на ours 5cf895ea9 будут внесены после окончания прогона.",
    "correctness": "Не выполнялось: прогоны корректности на этом пине не снимались - по порядку хозяина "
                   "GPU-замеры идут после остановки сеансов и закрытия dmaster.",
    "quality": "Не выполнялось: качество (coder, general) на этом пине не измерялось; окно эталонов "
               "2026-11-22 остаётся снятым на более старом бинарнике.",
    "route": "Не выполнялось: сверка фактических режимов маршрутов требует живых прогонов на GPU, на "
             "этом пине их нет; заявленные в конфликтах режимы подтверждены только чтением кода.",
    "fallback": "Не выполнялось: откатные пути (MMVQ, GRP, volta-ветка) на этом пине не проверялись "
                "прогоном; по коду ветки восстановлены, это статическая находка, а не замер.",
    "backends": "Не выполнялось: собран только CUDA (sm_86;89;120); HIP, SYCL и Metal на этом хосте не "
                "строились, поэтому покрытие бэкендов не полное.",
    "architectureReview": "Не выполнено: раздел заполняет ревьюер N; запись от A была бы подделкой "
                          "вердикта, поэтому статус остаётся not-run с этой же ревизией.",
    "benchmarksResources": "Не выполнялось: бенчмарки prefill/decode и профиль ресурсов на этом пине не "
                           "снимались.",
    "implementationCombinations": "Не выполнялось: матрица реализаций (upstream-only, ours-only, hybrid, "
                                  "delta) на этом пине не прогонялась.",
    "targetCoverage": "Не мерилось отдельной меркой: покрытие целей апстрима (qwen4, iq_pack, moe) "
                      "подтверждено только разбором конфликтных строк матрицы и diff по qwen35.",
    "regression": "Не выполнялось: регрессия скорости на этом пине не измерялась; контроль падений "
                  "тестов планируется отдельным прогоном на ours 5cf895ea9, чтобы не смешивать два "
                  "тяжёлых замера в одном окне.",
    "bisect": "Не применимо: конфликтные блоки разрешены по матрице и закрыты якорями по трём ревизиям, "
              "бисектирование не потребовалось. Признание остаётся за ревьюером N.",
    "rollback": "Не применимо: откат на ours не готовится - ветка-страховка "
                "upstream-0.2.27-premerge-2026-12-05 указывает на пин до мержа, а кандидат лежит в "
                "отдельной ветке sync/upstream-f73230dbd. Признание остаётся за ревьюером N.",
}


def load():
    raw = PLAN.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    redumped = (json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8")
    return raw, data, redumped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="только разбор и предпросмотр (режим по умолчанию)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--repin", action="store_true",
                    help="перевести существующие revision в форму candidateRef (хеш устаревает каждым коммитом плана)")
    a = ap.parse_args()

    raw, data, redumped = load()
    print("исходник: %d Б | CR %d" % (len(raw), raw.count(b"\r")))
    if redumped != raw:
        print("ОТКАЗ: json.dump(indent=2, ensure_ascii=False) не воспроизводит файл побайтово "
              "(различается %d-й байт) - правка через round-trip невозможна" %
              next(i for i in range(min(len(raw), len(redumped))) if raw[i] != redumped[i]))
        return 2
    print("round-trip побайтово равен исходнику: True")

    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    cand = data["candidateRef"]
    print("revision (HEAD):", head, "| candidateRef:", cand)
    ev = data["evidence"]
    added_rev, added_det, repinned, skip = [], [], [], []
    for cat in sorted(ev):
        # Форма значения revision обязана быть именем рефа, а не хешем: candidate = resolve(candidateRef),
        # а план лежит в этом же дереве, поэтому любой хеш устаревает коммитом, который его записал.
        # Требуется равенство revision == candidate, и достигается оно только рефом (fixture selftest:51).
        if "revision" not in ev[cat] or (a.repin and ev[cat]["revision"] != cand):
            old = ev[cat].get("revision")
            ev[cat]["revision"] = cand
            (repinned if old else added_rev).append(cat)
        else:
            skip.append(cat + ".revision")
        if "details" not in ev[cat]:
            if cat not in DETAILS:
                print("ОТКАЗ: нет текста details для категории %s" % cat)
                return 2
            ev[cat]["details"] = DETAILS[cat]
            added_det.append(cat)
        else:
            skip.append(cat + ".details")
    print("категорий %d | revision добавлено %d | переведено в реф %d | details добавлено %d | пропущено %s"
          % (len(ev), len(added_rev), len(repinned), len(added_det), skip or "нет"))

    if not a.apply:
        print("--check: файл не изменён")
        return 0
    PLAN.write_bytes((json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8"))
    new = PLAN.read_bytes()
    print("записано: %d -> %d Б | CR %d | категорий с revision %d | с details %d"
          % (len(raw), len(new), new.count(b"\r"),
             sum(1 for c in ev if "revision" in ev[c]), sum(1 for c in ev if "details" in ev[c])))
    if not a.gate:
        return 0
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "tools.upstream_merge.merge_gate.cli",
                        "check", "--repo", ".", "--plan",
                        "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json", "--format", "json"],
                       cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
    pathlib.Path("C:/Projects/Strata-3060Ti/tmp/nmerge71/gate-A-bookkeeping.json").write_text(r.stdout, encoding="utf-8")
    rep = json.loads(r.stdout)
    b = [x for x in rep.get("blockers", []) if isinstance(x, str)]
    import collections
    print("гейт rc=%d | result %s | блокеров %d" % (r.returncode, rep.get("result"), len(b)))
    for k, v in collections.Counter(x.split(":")[0] for x in b).most_common():
        print("   ", k, v)
    return 0


raise SystemExit(main())
