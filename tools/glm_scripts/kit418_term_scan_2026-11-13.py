# -*- coding: utf-8 -*-
"""Мерка запрещённых выдуманных терминов в прозе и комментариях.

Пользователь запретил выдуманные слова: калька «нога» (и «leg» в EN-зеркалах) для
обозначения workflow/job/run недопустима нигде - в ответах, коде, документации, телах
коммитов. Нет русского названия - писать английским термином (workflow, job, run, push).

    python kit418_term_scan.py                      # прогон по поверхностям ниже
    python kit418_term_scan.py --selftest           # мерка обязана ловить посаженное
    python kit418_term_scan.py --file ПУТЬ ...      # только переданные файлы
    python kit418_term_scan.py --roots              # инвентарь поверхностей

Коды выхода: 0 - чисто, 1 - находки, 2 - проверка не состоялась (пустой или нечитаемый вход,
пустой глоб, неиспользованная льгота). «2» - это НЕ «находок нет».
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Словоупотребление, подпадающее под запрет: калька «нога» (и «leg» в EN-зеркалах) для
# обозначения workflow/job/run. Мера сплошная по слову, а не по контексту: в технической
# прозе этого корня быть не должно вовсе, поэтому любое «ног…» - находка.
# Граница слова снимает ложные тревоги на «немного» и «многократно» (корень внутри слова).
# `(?!т|оть)` снимает настоящие слова «ногти/ногтями/ногтевой» (после «ног» идёт «т») и
# «ноготь» (после «ног» идёт «оть»): одного `(?!т)` на «ноготь» не хватает - на этом мера 13.11
# и ложно сработала в теле коммита, где слово перечислялось как контроль ложной тревоги.
BANNED_RU = re.compile(r"\bног(?!т|оть)[а-яё]*\b", re.I)
# EN-зеркала: то же значение тем же выдуманным словом.
BANNED_EN = re.compile(r"\blegs?\b", re.I)

# Файлы-носители: где мерить обязательно. Пути абсолютные, вне одинарных кавычек.
SURFACES = [
    r"C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-build.yml",
    r"C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-release.yml",
    r"C:/Projects/Strata-3060Ti/engine/packaging/kit/README.ru.md",
    r"C:/Projects/Strata-3060Ti/engine/packaging/kit/README.en.md",
    r"C:/Projects/Strata-3060Ti/llama-kit/.github/workflows/kit-build-cuda.yml",
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit418_gate_probe_2026-11-13.py",
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit418_logs.py",
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit346_ci_artifact_accept_2026-11-13.py",
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_recheck_upstream_2026_11-12.sh",
]
# Документация, CI-скрипты и срезы диалогов мерятся глобами. Каждый глоб обязан что-то
# найти: пустой глоб - это «проверка не состоялась», а не «находок нет».
# Каталоги апстримов (engine/README*.md, llama-kit/docs, llama-kit/ci) не меряются: их тексты
# нам не принадлежат, а анатомическое «legs» в них - правильный английский, а не калька.
GLBS = [
    (r"C:/Projects/Strata-3060Ti/engine", "docs/**/*.md"),
    (r"C:/Projects/Strata-3060Ti/engine", "packaging/**/*.md"),
    (r"C:/Projects/Strata-3060Ti/engine", "packaging/**/*.ps1"),
    # Реестры и данные комплекта (JSON) мерятся отдельно: 13.11 калька жила в carrier_note
    # реестра маркеров, и ни один прежний глоб её не покрывал - мера докладывала «0 находок».
    (r"C:/Projects/Strata-3060Ti/engine", "packaging/**/*.json"),
    (r"C:/Projects/Strata-3060Ti/engine", ".github/workflows/*.yml"),
    (r"C:/Projects/Strata-3060Ti/llama-kit", ".github/workflows/*.yml"),
    (r"C:/Projects/Strata-3060Ti/llama-kit", "scripts/*.py"),
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "2026-11-1*_session/dialog-kit-*.md"),
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "2026-11-1*_session/plan-part*.md"),
    # Глоб обязан быть по ВСЕМ скриптам хранилища: прежний kit418_*.py оставлял дыру, и мера
    # докладывала «находок=0», хотя калька жила в скриптах с другим именем.
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "scripts/*.py"),
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "scripts/*.sh"),
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "scripts/*.ps1"),
    # Память - тоже поверхность: 13.11 калька жила в файлах памяти и ни одним прежним глобом
    # не мерилась, поэтому «мера зелёная» соседствовало с рабочими заметками про «compile-ноги».
    (r"C:/Users/eXample/.qoder/memory", "*.md"),
    (r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock/memory", "*.md"),
    # Витрина стенда (docs/ вне репозиториев): 13.11 вечером канон докладывал «находок=0» при
    # 16 живых вхождениях, потому что глобы `engine/docs/**` и `packaging/**` не накрывают
    # C:/Projects/Strata-3060Ti/docs - а именно там лежат archive/*_session, upstream, inbox,
    # measurements и тексты, которые пользователь читает глазами в локальном UI.
    (r"C:/Projects/Strata-3060Ti", "docs/**/*.md"),
    # data.js и manifest.js - производные витрины: их читают те же глаза, поэтому мерятся
    # отдельно, а не «источник чист - и ладно».
    (r"C:/Projects/Strata-3060Ti", "docs/*.js"),
    # Отчёты и замеры хранилища glm: прежние глобы брали только срезы диалогов (dialog-kit-*)
    # и планы (plan-part*), поэтому заметка вечернего CI-аудита и push-отчёт оставались слепыми.
    (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm", "*_session/*.md"),
]

# Слои, которые меряются ОТДЕЛЬНЫМ исключением, а не льготой по файлу. Льгота закрывает все
# находки файла, а дамп переписки их смешивает: в нём и реплика пользователя, и вырезки кода
# апстрима, и мои собственные прежние ответы. Поэтому слой снимается целиком и печатается
# числом снятых файлов - молчаливая слепота здесь и была бы худшим вариантом.
EXCLUDE_DIRS = [
    ("docs/inbox",
     "сырой дамп переписки: реплики пользователя и дословные вырезки апстрима, "
     "наша проза там не живёт"),
]

# Единственная льгота: файл апстрима llama.cpp, где «legs» - настоящие данные теста
# (описание групп мышц в JSON-схеме инструментного вызова). Правка апстримового текста
# создаёт конфликт при merge, поэтому файл выведен из меры целиком. Льгота обязана
# закрыть хотя бы одну находку: неиспользованная льгота = список устарел = прогон не состоялся.
EXEMPT_FILES = {
    "server-test-function-call.py": "данные теста апстрима llama.cpp (группы мышц), а не наша речь",
    # Файл-правило обязано называть запрещённое слово, иначе его нечем вычитать: та же логика,
    # что с docstring самой мерки. Льгота покрывает только этот файл памяти, а не каталог.
    "feedback-no-invented-terms.md": "сам запрет: правило обязано называть слово, которое отменяет",
    # Дословная реплика пользователя: там настоящий фразеологизм, а не моя калька, и чужой
    # текст правке не подлежит.
    "2026-11-04-дал-полный-доступ-48e787.md": "текст пользователя: фразеологизм, не калька",
}

# Латинские идентификаторы в обратных кавычках - данные, не речь: исключаем из меры.
CODE_SPAN = re.compile(r"`[^`]*`")


def scan_text(text: str) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for n, line in enumerate(text.splitlines(), 1):
        probe = CODE_SPAN.sub(" ", line)
        if BANNED_RU.search(probe) or BANNED_EN.search(probe):
            hits.append((n, line.strip()[:120]))
    return hits


def collect(paths: list[str]) -> tuple[list[Path], list[str]]:
    """Файлы под меру и список пустых глобов.

    Сама мерка из покрытия исключена: её docstring и посаженные контроли обязаны называть
    запрещённое слово, чтобы правило вообще было читаемым. Это данные меры, а не речь.
    """
    if paths:
        return [Path(p) for p in paths], []
    out = [Path(p) for p in SURFACES]
    empty: list[str] = []
    for root, pattern in GLBS:
        hits = [p for p in sorted(Path(root).glob(pattern)) if "term_scan" not in p.name]
        if not hits:
            empty.append("%s/%s" % (root, pattern))
        out += hits
    # Снятие слоя по каталогу - с печати числа снятых файлов и причиной: снятие, которого не
    # видно, отличается от льготного файла только способом ввести себя в заблуждение.
    for frag, reason in EXCLUDE_DIRS:
        kept, dropped = [], 0
        for p in out:
            if frag in "/" + p.as_posix():
                dropped += 1
            else:
                kept.append(p)
        out = kept
        print("СНЯТО СЛОЕМ %s: файлов=%d - %s" % (frag, dropped, reason))
    return out, empty


def selftest() -> int:
    bad = 0
    cases = [
        ("Тот же вызов стоит в первом job пуш-ноги.", True),
        ("llama-нога берёт CI-скрипты.", True),
        ("сверяются по байтам обоих ног.", True),
        ("The llama leg takes the scripts.", True),
        ("gate for both legs.", True),
        ("Прогон llama.cpp берёт CI-скрипты из форка Страты.", False),
        ("Компиляция обоих движков в одном дереве.", False),
        ("Отсутствие обязательного параметра - это отказ, а не предупреждение.", False),
        ("Страта - 751.6 с компилирования на ноуте.", False),
    ]
    for text, expected in cases:
        found = bool(BANNED_RU.search(text) or BANNED_EN.search(text))
        tag = "ok" if found == expected else "BAD"
        if found != expected:
            bad += 1
        print(f"selftest {tag}: ловля={found} ожидалось={expected} :: {text[:56]}")
    # Контроль ложной тревоги: прежнее средство (`ног[аиуе]` без границы слова) ловило
    # «немного» и «многократно». Ни один контроль не пропускается - пропуск и есть ложная зелень.
    # Принятый остаток: мера сплошная по корню, поэтому анатомическое «ноги» было бы ложной
    # тревогой. В измеряемых поверхностях этого слова нет вне кальки, а настоящие слова
    # «ноготь/ногти/ногтями» исключены регуляркой явно и проверяются здесь.
    for innocent in ("немного отличается", "многократно повторяется", "ногтями не достать",
                     "ноготь слоится", "под ногтем", "ногти"):
        if BANNED_RU.search(innocent):
            bad += 1
            print(f"selftest BAD: ложная тревога на {innocent}")
        else:
            print(f"selftest ok: чисто на {innocent}")
    print(f"SELFTEST {'OK' if bad == 0 else f'FAILED ({bad})'}")
    return 0 if bad == 0 else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--roots", action="store_true")
    ap.add_argument("--file", dest="files", nargs="*", default=[])
    ns, extra = ap.parse_known_args(argv)

    if ns.selftest:
        return selftest()
    files, empty_globs = collect(ns.files + extra)
    if ns.roots:
        for p in files:
            print(p)
        for g in empty_globs:
            print("ПУСТОЙ ГЛОБ: " + g)
        return 2 if empty_globs else 0

    total_lines = 0
    total_hits = 0
    unreadable = 0
    exempt_used = {}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            unreadable += 1
            print(f"НЕЧИТАЕМО: {path} ({exc.strerror}) - проверка не состоялась")
            continue
        total_lines += len(text.splitlines())
        hits = scan_text(text)
        reason = EXEMPT_FILES.get(path.name)
        if reason:
            if hits:
                exempt_used[path.name] = len(hits)
                print(f"ЛЬГОТА: {path.name}: закрыто находок={len(hits)} - {reason}")
            continue
        for n, line in hits:
            total_hits += 1
            print(f"{path}:{n}: {line}")
    print(f"файлов={len(files)} строк на входе={total_lines} находок={total_hits} пустых_глобов={len(empty_globs)}")
    for g in empty_globs:
        print("ПУСТОЙ ГЛОБ: " + g + " - поверхность не измерена")
    # Требование «льгота обязана сработать» имеет смысл только в режиме покрытий: там список
    # выводов сверяется с реальным деревом. При разовом прогоне по --file льготный файл может
    # просто не входить во вход - это не устаревший список, а другой вопрос, и валить прогон
    # ложным rc=2 (как случилось 13.11 на теле коммита) нельзя.
    coverage = not (ns.files or extra)
    stale = sorted(set(EXEMPT_FILES) - set(exempt_used)) if coverage else []
    for name in stale:
        print(f"ЛЬГОТА НЕ СРАБОТАЛА: {name} - список выводов устарел, его надо убрать")
    if total_lines == 0 or unreadable or empty_globs or stale:
        print("ВХОД ПУСТОЙ, НЕЧИТАЕМЫЙ, НЕДОКРЫТЫЙ ИЛИ ЛЬГОТА НЕ ИСПОЛЬЗОВАНА - "
              "проверка не состоялась, а не «находок нет»")
        return 2
    return 1 if total_hits else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
