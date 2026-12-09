#!/usr/bin/env python3
"""Прогон run-блоков .github/workflows/ci.yml в shell того же вида, что у GitHub Actions.

Actions исполняет каждый run: командой `bash -e -o pipefail -c '<блок>'`. Этот harness вытаскивает
блоки из самого файла (а не из копии), подставляет переменные окружения раннера и запускает их тем же
способом внутри контейнера стенда. `sudo ` вырезается: в образе root и так, а иначе шаг не измерить.
"""
import re
import subprocess
import sys

WORKFLOW = sys.argv[1] if len(sys.argv) > 1 else "/w/.github/workflows/ci.yml"
# Шаги, которые здесь невозможно честно исполнить, перечисляются аргументом через запятую.
SKIP_MARK = sys.argv[2] if len(sys.argv) > 2 else "System dependencies"
skips = [s for s in SKIP_MARK.split(",") if s]
text = open(WORKFLOW, encoding="utf-8").read()

# Два вида шага: однострочный `run: <команда>` и блок `run: |` с отступом в 10 пробелов.
# Между `- name:` и `run:` стоят не только комментарии: у gofmt и govulncheck в ci-verify.yml там
# лежит `continue-on-error: true`, и прежний шаблон такой шаг молча проглатывал - харнес рапортовал
# «исполнено зелёным N из M» с M меньше настоящего числа шагов. Теперь между ними разрешены и строки
# ключей, а пропущенный шаг перестаёт быть тихим: сверка ниже обязана дать ноль незакрытых имён.
step_re = re.compile(
    r"- name: ([^\n]+)\n((?:(?:[ \t]*#[^\n]*|[ \t]+[A-Za-z][A-Za-z0-9_-]*:.*)\n)*)"
    r"[ \t]+run: ((?:\|[^\n]*\n(?: {10}.*\n)*)|.*)")
pairs = step_re.findall(text)
blocks = [(n, b) for n, _, b in pairs]
captured = {n for n, _ in blocks}
# Требовать блок обязаны только шаги с `run:`: у `uses:`-шагов (goreleaser, upload-artifact) его нет,
# и первый вариант сверки поднимал на них ПАДАЮ, то есть мера была красной на здоровом файле.
# Файл режется на шаги по строке `- ` на отступе шага, и чанк с ключом run: обязан быть закрыт.
step_chunks = re.split(r"\n(?=      - )", text)
all_names = [m.group(1).strip() for c in step_chunks
             for m in [re.match(r"\s*- name: ([^\n]+)", c)] if m
             and re.search(r"^[ \t]+run:", c, re.M)]
lost = [n for n in all_names if n not in captured]
print("run-блоков в файле: %d из %d шагов с run:" % (len(blocks), len(all_names)))
if lost:
    print("ПАДАЮ: шаги с run:, оставшиеся без исполненного блока: %s" % ", ".join(lost))
    sys.exit(2)
if "--list" in sys.argv:
    # Только разбор, без исполнения: этим режимом мерка проверяет саму себя на полноте по всем
    # четырём workflow-файлам сразу, не поднимая контейнер.
    for n, mid, b in pairs:
        print("  %-42s run:%s%s" % (n, " блок" if b.startswith("|") else " строка",
                                    "  [continue-on-error]" if "continue-on-error: true" in mid else ""))
    sys.exit(0)

env = {
    "GITHUB_SHA": subprocess.run(["git", "-C", "/w", "rev-parse", "HEAD"],
                                 capture_output=True, text=True).stdout.strip(),
    "GITHUB_REF_NAME": "feature/i18n-fyne-bump",
    "GITHUB_OUTPUT": "/tmp/gh_output",
}
if not env["GITHUB_SHA"]:
    print("ПАДАЮ: /w не git-репозиторий - шаг штампа мерил бы пустой sha вместо sha коммита")
    sys.exit(2)
failed = 0
skipped = 0
for name, block, between in [(n, b, mid) for n, mid, b in pairs]:
    if block.startswith("|"):
        body = "\n".join(line[10:] for line in block.rstrip("\n").split("\n")[1:])
    else:
        body = block.strip()
    # Раннер гасит код выхода шага с `continue-on-error: true`; харнес обязан гасить так же, иначе
    # красный шаг там, где Actions показывает зелёный с пометкой, станет ложной находкой.
    coe = "continue-on-error: true" in between
    if any(s in name for s in skips):
        print("SKIP  %s (неотделимо от состояния окружения)" % name)
        skipped += 1
        continue
    body = body.replace("sudo ", "")
    r = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", body], cwd="/w",
                       capture_output=True, text=True, env={**dict(__import__("os").environ), **env})
    tail = (r.stdout + r.stderr).strip().splitlines()
    print("%-5s %s  rc=%d%s" % ("PASS" if r.returncode == 0 else "FAIL", name, r.returncode,
                                "  (continue-on-error)" if coe else ""))
    for line in tail[-3:]:
        print("        | %s" % line)
    if r.returncode != 0 and not coe:
        failed += 1
print("--- пропущено как неотделимое от раннера: %s; исполнено зелёным %d из %d ---"
      % (SKIP_MARK or "ничего", len(blocks) - failed - skipped, len(blocks) - skipped))
sys.exit(1 if failed else 0)
