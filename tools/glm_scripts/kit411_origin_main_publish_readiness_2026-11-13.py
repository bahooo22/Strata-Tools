"""Собран ли прогон 12 из кода с обеими правками публикации: мерка по origin/main, не по дереву.

Причина: dispatch шёл с `ref: refs/heads/main`, то есть Actions собирает НЕ локальное дерево, а
коммит `origin/main`. Если локальное дерево убежало вперёд (правка есть, пуша нет), прогон краснеет
по той же причине, что прогон 11, и два часа сборки уйдут впустую. Поэтому всё меряется `git show`
по origin/main, а не чтением файла из дерева.

Две правки, без которых шаг «Публикация ассетом релиза» не проходит:
  1. `GH_REPO` в env этого шага - без него gh не находит репозиторий в $GITHUB_WORKSPACE;
  2. `fi` вместо `}` в условии `-z \"$KIT_TAG\"` - синтаксическая ошибка, из-за которой блок падает
     на самом раннем входе (замер 13.11:rc=2 на `bash -n`).

Код выхода: 0 - origin/main содержит обе правки и локальное дерево не отстаёт; 1 - хотя бы одной
правки нет (прогон 12 не опубликует ассет); 2 - мера не состоялась (репа или файл не читаются).
"""
import os
import re
import subprocess
import sys

REPO = r"C:\Projects\Strata-3060Ti\engine"
WF = ".github/workflows/kit-release.yml"
RUN11_SHA = "370c93fa"   # тег kit-2026-11-13: там GH_REPO отсутствует - известный контроль-минус


def git(*args):
    p = subprocess.run(["git", "-C", REPO] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def closing_token(text):
    """Чем закрыто первое `if [ -z "${KIT_TAG` - `fi` или `}`.

    Читает построчно и держит отступ строки условия: закрывает тот же или меньший отступ, иначе
    внутренние `exit 0`/`fi` вложенных условий дали бы неверный ответ.
    """
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if 'if [ -z "${KIT_TAG' in ln:
            indent = len(ln) - len(ln.lstrip())
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    continue
                ni = len(nxt) - len(nxt.lstrip())
                if ni > indent:
                    continue
                tok = nxt.strip()
                if tok in ("fi", "fi;"):
                    return "fi"
                if tok in ("}", "} ;", "} &&"):
                    return "}"
                return "прочее: %s" % tok[:12]
            return None
    return None


def main():
    if not os.path.isdir(os.path.join(REPO, ".git")):
        print("МЕРА НЕ СОСТОЯЛАСЬ: %s не является репозиторием" % REPO)
        return 2
    rc, head, err = git("rev-parse", "origin/main")
    if rc != 0:
        print("МЕРА НЕ СОСТОЯЛАСЬ: origin/main не читается: %s" % err)
        return 2
    rc, local, _ = git("rev-parse", "HEAD")
    print("origin/main = %s" % head)
    print("локальный HEAD = %s" % local)

    rc, blob, err = git("show", "%s:%s" % (head, WF))
    if rc != 0:
        print("МЕРА НЕ СОСТОЯЛАСЬ: %s в origin/main не читается: %s" % (WF, err))
        return 2
    print("файл workflow в origin/main: байт=%d строк=%d"
          % (len(blob.encode("utf-8", "replace")), blob.count("\n") + 1))

    # Шаг публикации: от имени до конца файла.
    m = re.search(r"- name: [^\n]*Публикация ассетом[^\n]*", blob)
    if not m:
        print("НАХОДКА: шаг публикации не найден в origin/main")
        return 2
    tail = blob[m.start():]
    print("блок шага публикации: строк=%d" % (tail.count("\n") + 1))

    checks = []
    has_gh_repo = "GH_REPO:" in tail
    checks.append(("GH_REPO в env шага публикации", has_gh_repo,
                   "строка %d" % (tail[:tail.find("GH_REPO:")].count("\n") + 1) if has_gh_repo else "нет ни одной"))

    # Закрытый условие блок: строка условия ищется как подстрока, затем построчно читается
    # первый закрывающий токен того же уровня отступа. Позиционная регулярка здесь невозможна:
    # в условии есть и `{`, и `}`, и `]`, и кавычки - прежняя версия меры не совпала с
    # `${KIT_TAG:-}` и выдала «не распарсено» вместо фактического `fi`.
    close = closing_token(tail)
    checks.append(("условие KIT_TAG закрыто `fi` (а не `}`)", close == "fi",
                   "закрыто: %s" % (close or "строка условия не найдена")))

    rc = 0
    for name, ok, detail in checks:
        print("%-55s %s  (%s)" % (name, "ЕСТЬ" if ok else "НЕТ", detail))
        if not ok:
            rc = 1

    # Самоконтроль меры: на посаженной фигурной скобке разбор обязан выдать `}`. Без этого
    # зелёный вердикт ничего не доказывает - неразличающий парсер так же «не находит» fi.
    mutant = re.sub(r"(\n\s*)fi(\n)", r"\1}\2", tail, count=1)
    m_close = closing_token(mutant)
    print("САМОКОНТРОЛЬ: после замены первого `fi` на `}` разбор даёт %s (ожидаем })" % m_close)
    if m_close != "}":
        print("НАХОДКА: мера не различает `fi` и фигурную скобку - её вердикт по этому признаку недействителен")
        rc = 2

    _, counts, _ = git("rev-list", "--left-right", "--count", "HEAD...origin/main")
    print("разница HEAD и origin/main (left=локально, right=на github): %s" % counts)
    ahead_behind = [int(x) for x in counts.split()] if counts else None
    if ahead_behind and ahead_behind[0]:
        print("НАХОДКА: локальное дерево впереди на %d коммитов - этих правок на github нет"
              % ahead_behind[0])
        rc = rc or 1

    # Контроль-минус: тот же grep по коммиту тега, где правки заведомо нет.
    rc2, old, _ = git("show", "%s:%s" % (RUN11_SHA, WF))
    if rc2 == 0:
        old_tail = old[re.search(r"- name: [^\n]*Публикация ассетом[^\n]*", old).start():]
        print("контроль по %s (коммит тега релиза): GH_REPO в шаге публикации = %s"
              % (RUN11_SHA, "ЕСТЬ" if "GH_REPO:" in old_tail else "НЕТ (ожидаемо)"))
    else:
        print("контроль по %s пропущен: коммит не читается локально" % RUN11_SHA)

    print("\nВЕРДИКТ: %s" % ("origin/main годен к публикации ассета шагом 16"
                             if rc == 0 else "ПУБЛИКАЦИЯ ШАГОМ 16 НЕ СОСТОИТСЯ - см. находки"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
