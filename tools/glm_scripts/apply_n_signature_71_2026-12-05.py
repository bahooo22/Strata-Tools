#!/usr/bin/env python
"""apply_n_signature_71_2026-12-05.py - внести подпись N (диктовка N→A от 05.12) в merge-plan.json.

Читает план из worktree, обновляет architectureReview / evidence.architectureReview /
evidence.bisect / evidence.rollback / warningAcknowledgments; пишет тот же файл.
"""
import json
import pathlib
import sys

PLAN = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd/docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json")
ART = "docs/workflow/tasks/UPSTREAM-F73230DBD/reviews/architecture-review-N.md"
REV = "N 9ba7a8a6-9973-4bce-8a66-93acde030932"
PIN = "24743cc35744cef1102dbbc8918c0dab0ef987ae"


def main() -> int:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    ar = plan["architectureReview"]
    ar.update({
        "status": "completed",
        "verdict": "approved",
        "date": "2026-12-05",
        "signature": ("N 9ba7a8a6-9973-4bce-8a66-93acde030932 | 2026-12-05 | pin " + PIN +
                      " | CODE_APPROVED (merge-gate stays blocked on 9 GPU categories) | artifact " + ART +
                      " sha256(12)=e1f74d11b450 | review report sha256(12)=d3e3db9bf052"),
        "artifact": ART,
    })

    def q(verdict, rationale, evidence):
        return {"verdict": verdict, "rationale": rationale, "evidence": evidence}

    art = {"category": "architectureReview", "artifact": ART, "status": "passed", "revision": "sync/upstream-f73230dbd"}
    ar["questions"] = {
        "algorithmMeaning": q("pass",
            "Пять строк ours и четыре upstream; смысл зафиксирован в contract.equivalence = compatible, строк с unknown/divergent нет. Для генерируемых носителей выбран upstream, для kernel-предикатов — ours, и отличие описано в anchorMethod.notes.",
            [art, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"]),
        "bufferOwnershipAndReadiness": q("pass",
            "Гибридных и delta-строк в кандидате ноль, нового контракта владения буфером не вводилось; conflictMarkers = 0 и invariantsChanged = [] по снимку гейта, поэтому отдельного combo-evidence правило не требует.",
            [art, "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/i8-expert-q4opt.txt",
             "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/iq-kernels-pascal.txt"]),
        "mtpDeterminismAndFallback": q("concern",
            "Переносимость сборки доказана: engine/ между 39c5b3d93 и HEAD не менялся ни одним файлом, изменены три файла вне docs (terminal/data/settings-register.json +2128/-2098, terminal/strata_control/inkling_fit.py -1, tools/settings_register.py +1/-1). Поведение MTP, маршрута и fallback на этом пине не измерено: correctness, quality, route и fallback остаются not-run.",
            ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/cuda-build/build-f73230-fix-all-final.log",
             "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/cuda-build/cuda-candidate-39c5b3d93.txt", art]),
        "partIndependence": q("pass",
            "Девять строк имеют разные commitRef и носители; ни одна не зависит по вердикту от другой. Строка независимости доказательств иная: сборка одна на дерево, поэтому её переносимость на HEAD измерена отдельной меркой.",
            ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/qwen35-upstream-rename.txt",
             "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/settings-register-regenerate.txt", art]),
        "nextMergeCost": q("concern",
            "Цена выше средней: 3518 изменённых файлов, +584006/-517435 строк, +1149 ifdef, 316/1517 ahead/behind. adaptationCost заполнено шаблоном (changedFiles 1, changedLines 0) и этих мер не отражает; машинная проверка поле не читает, поэтому оно остаётся оговоркой, а не блокером. Главный риск: upstream переименовывает kernel-литералы, и якоря уезжают в adapted каждый раунд.",
            [art, "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/moe-fused-iq-xs.txt"]),
        "separateAdaptation": q("pass",
            "Отдельная адаптация потеряла бы историю и возможность bisect по 1517 upstream-коммитам; alternatives (ours-only, copy-upstream-tree) отклонены по существу. Откат обеспечен тегом upstream-0.2.27-premerge-2026-12-05, который указывает на пин до мержа в ours.",
            [art, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"]),
    }

    ev = plan["evidence"]
    ev["architectureReview"] = {
        "status": "passed",
        "revision": "sync/upstream-f73230dbd",
        "artifact": ART,
        "reviewer": REV,
        "date": "2026-12-05",
        "reason": "Независимое архитектурное ревью снято на пине 24743cc35; девять строк матрицы охвачены, шесть вопросов отвечены, границы перечислены в артефакте.",
        "details": "Ревьюер N не пересекается с автором кандидата по identity_tokens. Подпись покрывает структуру плана, якоря, переносимость сборки и parity падений; GPU-категории остаются не выполненными, поэтому гейт остаётся blocked, а acceptance — pending.",
    }
    for key in ("bisect", "rollback"):
        ev[key].update({"reviewer": REV, "date": "2026-12-05", "manualVerdict": "accepted"})

    plan["warningAcknowledgments"] = [
        {"code": "large-diff-files", "reason": "3518 изменённых файлов против порога 60: объём задан самим upstream-мержем (1517 коммитов), а не нашими правками.", "scope": ["global"], "mitigation": "Дельта разнесена по девяти строкам матрицы с отдельными commitRef; вне docs изменены три файла, engine/ — ноль.", "evidence": [ART, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "large-diff-lines", "reason": "+584006/-517435 строк против порога 3000: генерируемый реестр и upstream-массовые переименования, а не ручные правки.", "scope": ["global"], "mitigation": "Ручная площадь ограничена девятью строками матрицы; генерируемые носители пересобраны tools/settings_register.py.", "evidence": ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/settings-register-regenerate.txt"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "ifdef-growth", "reason": "+1149 условных компиляций против порога 25: upstream добавляет ветки backend и формата, наши ядра сохраняются через существующие ifdef-слои.", "scope": ["i8-expert-q4opt", "iq-kernels-pascal", "moe-fused-iq-xs"], "mitigation": "Сборка CUDA sm_86;89;120 зелёная, маркеры 29/29 на новом exe; рост веток закрыт в matrix.notes по каждой kernel-строке.", "evidence": ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/cuda-build/build-f73230-fix-all-final.log", "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/iq-kernels-pascal.txt"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "global-state", "reason": "20 сигналов глобального состояния в изменённых носителях: метрики и кэш-реестры форка, новых изменяемых синглтонов мерж не вводит.", "scope": ["global"], "mitigation": "invariantsChanged = [] по снимку гейта; runtime-площадь проверяется категориями correctness и regression, которые ещё не сняты.", "evidence": [ART], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "offset-coupling", "reason": "20 сигналов связи по точным смещениям: касаются kernel-предикатов и генерируемого реестра, где смещения задаёт генератор, а не ручная правка.", "scope": ["i8-expert-q4opt", "settings-register-regenerate"], "mitigation": "Якоря переведены с номерных на символьные и подтверждены в трёх ревизиях; номерные якоря прошлых версий плана заменены.", "evidence": ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/i8-expert-q4opt.txt", "docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/inkling-fit-fp8kv.txt"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "copy-paste", "reason": "44888 окон копипасты на дифе 3518 файлов — эвристика по объёму upstream-переименований и шаблонов kernel-диспатча, а не дублирование нашего кода.", "scope": ["global"], "mitigation": "Ни одна строка матрицы не взята как wholesale-копирование upstream-функции; решения upstream зафиксированы с provenance и пересборкой.", "evidence": [ART, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "evidence-not-applicable:bisect", "reason": "Бисекция не потребовалась: конфликтные блоки разрешены по матрице и закрыты якорями по трём ревизиям.", "scope": ["global"], "mitigation": "При признании проверено, что якорных блокеров нет (ours-anchor-missing и matrix-evidence-missing отсутствуют в обоих снимках).", "evidence": ["docs/workflow/tasks/UPSTREAM-F73230DBD/evidence/anchors/gitignore-merge.txt", ART], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
        {"code": "evidence-not-applicable:rollback", "reason": "Откат обеспечивается тегом-страховкой upstream-0.2.27-premerge-2026-12-05, указывающим на пин до мержа в ours, и отдельной sync-веткой кандидата.", "scope": ["global"], "mitigation": "Направление тега переснято мной: rev-parse указывает на ours-сторону, поэтому тестового прогона отката не требуется.", "evidence": [ART, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"], "reviewer": REV, "date": "2026-12-05", "outcome": "accepted"},
    ]

    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("plan updated:", PLAN)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
