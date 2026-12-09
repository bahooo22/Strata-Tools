"""Аудит якорей план-файла #94: держится ли строка `файл:NN` на факте.

План ссылается на конкретные строки витрины (правило `inline`, `renderMd`, `chartController`,
`readHash`, `resolveRef`, `classify`, `RE_PRIVATE_PATH`, `human_text`). H правит по этим якорям,
поэтому перед PATCH обязана быть мерка: маркер найден ровно на заявленной строке, найден рядом
(указано на сколько съехал), либо отсутствует (якорь выдуманный или код уехал).

Читает рабочее дерево и отдельно печатает снимок git: `HEAD` и список файлов, помеченных как
изменённые, — правка по грязному дереву означает, что якорь меряется не по базе.

Запуск:
  python -X utf8 plan94_anchor_audit.py [--repo C:/Projects/Strata-3060Ti/docs]

Дисциплина маркера: маркер обязан быть дословной подстрокой той строки, на которую ссылается
план. Иначе мера выдаёт ложное «не найдено» на верном якоре (проверено 03.12: три таких пометки
снялись только чтением файла), а план ссылается на интервал или пару строк.
"""

import argparse
import os
import subprocess
import sys

# (файл, заявленная строка, маркер, что якорь доказывает)
ANCHORS = [
    ("parse_inbox.py", 191, "def human_text", "граница эпизода — существующий предикат"),
    ("parse_inbox.py", 269, "def iter_records", "стриминг корпуса переиспользуется"),
    ("parse_inbox.py", 314, "def parse_jsonl", "id не переиспользовать"),
    ("parse_inbox.py", 473, "topic.split", "форма отпечатка темы: здесь first-line + strip"),
    ("parse_inbox.py", 525, "public_text", "вторая точка той же формы"),
    ("parse_inbox.py", 90, "RE_PRIVATE_PATH", "нет: в этом файле регулки нет (проверка отрицания)"),
    ("log_to_md.py", 81, "def hard_redact", "первый шаг санации"),
    ("log_to_md.py", 350, "LADDER", "рез окна по границе цикла"),
    ("log_to_md.py", 406, "def sanitize", "каноническая санация"),
    ("inbox_autopilot.py", 54, "SEG_MAX_BYTES", "запас размера карточки"),
    ("inbox_autopilot.py", 65, "SEG_RATIO", "анти-дубль похожестью"),
    ("inbox_autopilot.py", 999, "thinking", "JSONL-thinking не пишется в документ"),
    ("inbox_autopilot.py", 1815, "mask_cases", "канарейка маскировки путей"),
    ("split_chat_export.py", 90, "RE_PRIVATE_PATH", "единственная регулка сокрытия путей"),
    ("split_chat_export.py", 103, "def scrub_paths", "единственный механизм замены пути"),
    ("split_chat_export.py", 370, "def has_public_leak", "приватный предикат"),
    ("build_manifest.py", 18, "сайдеккар", "сайдеккар вынесен из data.js"),
    ("build_manifest.py", 62, "SKIP_NAMES", "множество пропускаемых имён"),
    ("build_manifest.py", 61, "INLINE_MAX", "порог тела в бандле"),
    ("build_manifest.py", 76, "DATA_BUDGET", "бюджет каталога"),
    ("build_manifest.py", 713, "inline =", "правило, блокирующее тела авто-статей (W0)"),
    ("build_manifest.py", 821, "def check_budget", "сосед нового --privacy"),
    ("build_manifest.py", 872, "check-budget", "CLI знает только два гейта"),
    ("manifest.js", 8, "STRATA_SECTIONS", "секции витрины (нужна process)"),
    ("manifest.js", 35, "STRATA_TOPICS", "устаревший словарь тегов (снимается в W3)"),
    ("projects.js", 93, "function classify", "порог score >= 4"),
    ("projects.js", 151, "project:", "проектные метки как теги"),
    ("app.js", 66, "chartController", "единственный контроллер графика"),
    ("app.js", 168, "function resolveRef", "пропуск только https|mailto"),
    ("app.js", 255, "mermaid", "рендер mermaid-фейса уже живёт в читалке"),
    ("app.js", 268, "#{1,6}", "заголовок рендерится без id (нужен слаг)"),
    ("app.js", 118, "headings", "поле читается только в поиске"),
    ("app.js", 650, "append(body)", "точка встраивания тела статьи"),
    ("app.js", 1584, "state.tag", "каталожная ветка обнуляет фильтр по тегу"),
    ("app.js", 1555, "function readHash", "маршруты витрины"),
    ("charts.js", 755, "destroy", "монтирование per-host уже есть"),
]


def probe(path, lineno, marker):
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    except OSError as exc:
        return "нет файла", str(exc), None
    lo = max(0, lineno - 1)
    if lo < len(lines) and marker.lower() in lines[lo].lower():
        return "точно", lines[lo].strip()[:70], 0
    span = range(max(0, lineno - 26), min(len(lines), lineno + 25))
    for i in span:
        if marker.lower() in lines[i].lower():
            return "рядом", lines[i].strip()[:70], (i + 1) - lineno
    return "не найден", "", None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=r"C:/Projects/Strata-3060Ti/docs")
    a = ap.parse_args()
    try:
        head = subprocess.run(["git", "-C", a.repo, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True).stdout.strip() or "вне git"
        dirty = subprocess.run(["git", "-C", a.repo, "status", "--porcelain"],
                               capture_output=True, text=True).stdout.splitlines()
    except OSError as exc:
        head, dirty = f"git недоступен: {exc.__class__.__name__}", []
    print(f"репозиторий: {a.repo} | HEAD {head} | изменённых файлов в дереве {len(dirty)}")
    exact = near = missing = wrong = 0
    for rel, lineno, marker, claim in ANCHORS:
        state, text, drift = probe(os.path.join(a.repo, rel), lineno, marker)
        want_absent = claim.startswith("нет:")
        if want_absent:
            good = state == "не найден"
            wrong += not good
            verdict = "OK (отрицание подтверждено)" if good else "РАСХОЖДЕНИЕ (маркер всё-таки найден)"
            print(f"{verdict:20} {rel}:{lineno} маркер `{marker}` | {claim}")
            continue
        if state == "точно":
            exact += 1
        elif state == "рядом":
            near += 1
        else:
            missing += 1
        tag = {"точно": "OK ", "рядом": "СЪЕХАЛ", "не найден": "НЕТ "}
        print(f"{tag[state]:8} {rel}:{lineno} маркер `{marker}` | сдвиг {drift} | "
              f"{claim} | {text[:56]}")
    print(f"\nитог: точно на строке {exact} | рядом {near} | не найдено {missing} | "
          f"отрицательных расхождений {wrong} | проверяемых якорей {len(ANCHORS) - 1} "
          f"+ 1 отрицательный")
    if dirty:
        print("грязные файлы (якоря меряются не по базе):")
        for line in dirty[:12]:
            print("   ", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
