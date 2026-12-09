import io
import sys

SESSION = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/"
MEMORY = "C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-github-desktop-bahooo/memory/"

TARGETS = [
    (SESSION + "pr-body-upstream-sync-1126.md", "+15 521/-5 997", "+15 522/-5 997", 2),
    (SESSION + "summary_wave-371b2.md", "15 521", "15 522", 2),
    (MEMORY + "project-merge-371-state.md", "15 521", "15 522", 2),
    (MEMORY + "MEMORY.md", "15 521", "15 522", 1),
]

SECTION = """
## Публикация и сверка агрегата (27.11, 00:15)

Ветка запушена в `origin`, создан PR #2 (`bahooo22/github_desktop`, база `development`, не draft):
`https://github.com/bahooo22/github_desktop/pull/2`. Ответ API: `commits=162`, `changed_files=190`,
`additions=15522`, `deletions=5997`, `mergeable_state=unstable`.

Находка внешней сверки: в теле PR стоял агрегат `+15 521/-5 997`. Он был снят на промежуточной
версии верхнего коммита — до последней правки `docs/fork-releases.md` — и после amend не переснят.
Пересъёмка на текущем tip даёт `+15 522/-5 997` и совпадает с API; родитель `5c3671f03e` даёт
`+15 449/-5 997`, а разница 73 строк равна площади document-only коммита (+87/-16 и +6/-4). Значит
цифра была устаревшей, а не расхождением методик счёта. Исправлено в теле PR (PATCH), здесь и в
памяти.

Правило, которое не сработало: «переснимать агрегат после каждой правки дневника» было записано, но
последний amend его пропустил. Мера: перед публикацией агрегат серии сверять с `additions` и
`deletions` ответа API на PR, а не только со своей последней съёмкой.
"""


def main():
    for path, old, new, expected in TARGETS:
        with io.open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        found = text.count(old)
        if found != expected:
            raise SystemExit("MISMATCH %s: '%s' найдено %d, ожидалось %d" % (path, old, found, expected))
        if text.count(new):
            raise SystemExit("УЖЕ ИСПРАВЛЕНО %s" % path)
        with io.open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text.replace(old, new))
        print("OK %s: %d -> %s" % (path.rsplit("/", 1)[-1], found, new))

    diary = SESSION + "summary_wave-371b2.md"
    with io.open(diary, encoding="utf-8", newline="") as handle:
        text = handle.read()
    if "Публикация и сверка агрегата" in text:
        print("раздел уже добавлен")
        return 0
    with io.open(diary, "a", encoding="utf-8", newline="") as handle:
        handle.write(SECTION.lstrip("\n"))
    print("OK appended section to summary_wave-371b2.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
