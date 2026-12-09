import io
import os
import shutil
import subprocess

REPO = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
GLM = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
MSG = REPO + "/.git/MSG_agents-five-workflows"
SHA = subprocess.run(["git", "rev-parse", "--short", "development"], cwd=REPO, capture_output=True, text=True).stdout.strip()
DAY = GLM + "2026-11-27_session/"
NOTE = DAY + "agents_five_workflows.md"

os.makedirs(DAY, exist_ok=True)
dst = DAY + "msg-" + SHA + ".txt"
if not os.path.exists(dst):
    shutil.copyfile(MSG, dst)
    print("artifact -> " + dst)
else:
    print("артефакт уже лежит: " + dst)

if os.path.exists(MSG):
    os.remove(MSG)
    print("MSG удалён")

NOTE_TEXT = """# AGENTS.md: пять релизных workflow (27.11, 00:23–00:25)

Правка точечно названа в сводке волны 3.7.1-beta2 как ожидающий слова пункт; пользователь разрешил
вливать в основную ветку, если она к ней относится. Проверено: `main` в репозитории нет
(`git branch -a --list "*main*"` пусто), дефолтная — `development`
(`git symbolic-ref refs/remotes/origin/HEAD` = `refs/remotes/origin/development`), и устаревшая строка
живёт именно в ней: `git show development:AGENTS.md | grep -n "release workflow"` даёт строку 54, а
последняя правка файла — `d215cb8055` (14.11), то есть это tip базы. Серия `upstream-sync-1126` файла
не трогает (`git diff --numstat development HEAD -- AGENTS.md` пусто), значит правка относится к
основной ветке, а не к PR.

## Мера «пять»

- `ls .github/workflows | grep -i release-fork` — пять файлов: `release-fork-windows.yml`,
  `release-fork-linux.yml`, `release-fork-macos.yml`, `release-fork-windows-all.yml`,
  `release-fork-all.yml`.
- `grep -oE "release-fork-[a-z-]+\\.yml" docs/fork-releases.md | sort -u` — те же пять имён, то есть
  документ был прав, а строка инструкции нет.

## Как коммитили

Рабочее дерево оставили на `upstream-sync-1126` (в нём лежит серия, `.git` общий с соседними
диалогами, `git worktree list` даёт одно дерево). Правка собрана plumbing'ом: `git show
development:AGENTS.md` в `E:/tmp`, одна замена слова, `git hash-object -w`, отдельный
`GIT_INDEX_FILE=E:/tmp/idx_agents` (индекс общего дерева не трогать), `read-tree development^{tree}`,
`update-index --cacheinfo`, `write-tree` = `e459ae63b0`, `commit-tree -p development -F
.git/MSG_agents-five-workflows` = `9ede33df00`, `update-ref` со старым значением как guard, затем
`git push origin development` = `d215cb8055..9ede33df00` (fast-forward).

## Что мерилось после

- `git show --numstat --format= 9ede33df00` — 1 путь, 1/1: цифры тела совпали.
- `git diff --numstat development_before e459ae63b0` — тот же один путь.
- Тело, прочитанное обратно `git show -s --format=%B`, отличается от файла только финишным переводом
  строки (5148 против 5149 байт); `leakcheck --prose` по нему — rc=0.
- Prettier Markdown не проверяет (`package.json:47`), шага `markdownlint` нет ни в одном workflow
  (`grep -rn markdownlint .github/workflows/*.yml` пусто), на хосте Node в PATH нет — поэтому
  `markdownlint` назван в теле непроверенным, а не зелёным.
- `AGENTS.md:5-10` (`sed -n '5,10p'`) показал вторую устаревшую строку той же болезни: `:8-9`
  перечисляют три каталога локализации (`en`, `ru`, `uk`), тогда как `ls app/locales/*.json` даёт 7.
  В тот же коммит не брал: это правка смысла инструкции, а не числа. Ожидает слова пользователя.

## Что запускает пуш

`ci.yml` слушает `push` на `development` (`ci.yml:4-5`), поэтому правка поднимает полный набор
(Lint, сборки Windows x64/arm64, E2E Smoke, CodeQL) и на основной ветке.
"""

if not os.path.exists(NOTE):
    with io.open(NOTE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(NOTE_TEXT)
    print("note -> " + NOTE)
else:
    print("заметка уже существует")

count = len([n for n in os.listdir(REPO + "/.git") if n.startswith("MSG_")])
print("чужих .git/MSG_* осталось: %d" % count)
print("porcelain: %d" % len(subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout.strip().splitlines()))
