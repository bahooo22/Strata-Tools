import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
BODY_PATH = (
    "E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
    "2026-11-26_session/pr-body-upstream-sync-1126.md"
)
API = "https://api.github.com/repos/bahooo22/github_desktop/pulls/2"


def read_token():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(
        ["git", "credential", "fill"],
        cwd=REPO_DIR,
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )
    if proc.returncode != 0:
        raise SystemExit("git credential fill вернул rc=%d" % proc.returncode)
    for line in proc.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == "password":
            return value.strip()
    raise SystemExit("git credential fill не выдал поле password")


# Только те числа, которые не могут встретиться законно: сверка актуального агрегата
# делается ниже по живому замеру, а не по списку.
STALE_NUMBERS = ("15 521", "15 522", "15 669", "15 693", "15 714", "163 коммита",
                 "165 коммитов", "166 коммитов", "163 commits", "165 commits", "166 commits")
SERIES_COMMITS = ("de855740b7", "f758723821", "78184e8d87", "3652b3c79a",
                  "6020058b93")


def git(*args):
    proc = subprocess.run(
        ["git"] + list(args), cwd=REPO_DIR, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise SystemExit("git %s вернул rc=%d" % (" ".join(args), proc.returncode))
    return proc.stdout


def live_aggregates():
    # Агрегат обязан считаться от merge-base, а не от живого `development`: база ушла
    # вперёд на коммиты `AGENTS.md`, и `git diff development HEAD` записал бы их обратный
    # патч как «серия удаляет 4 строки в 193-м файле».
    merge_base = git("merge-base", "development", "HEAD").strip()
    commits = int(git("rev-list", "--count", "development..HEAD").strip())
    files = adds = dels = 0
    for line in git("diff", "--numstat", merge_base, "HEAD").splitlines():
        fields = line.split("\t")
        if len(fields) == 3 and fields[0].isdigit():
            files += 1
            adds += int(fields[0])
            dels += int(fields[1])
    return commits, files, adds, dels


def stale_checks(body):
    commits, files, adds, dels = live_aggregates()
    ru = "%d коммитов, %d файла, `+%s/-%s`" % (
        commits, files, format(adds, ",").replace(",", " "), format(dels, ",").replace(",", " "))
    en = "%d commits, %d files, `+%s/-%s`" % (
        commits, files, format(adds, ",").replace(",", " "), format(dels, ",").replace(",", " "))
    problems = [name for name in STALE_NUMBERS if name in body]
    if body.count(ru) != 1:
        problems.append("RU-агрегат не равен замеру: " + ru)
    if body.count(en) != 1:
        problems.append("EN-агрегат не равен замеру: " + en)
    for short in SERIES_COMMITS:
        if short not in body:
            problems.append("нет упоминания коммита " + short)
    dirty = git("status", "--porcelain").strip()
    if dirty:
        problems.append("дерево грязное: " + str(len(dirty.splitlines())) + " строк")
    return commits, files, adds, dels, problems


def main():
    send = "--send" in sys.argv
    with open(BODY_PATH, encoding="utf-8") as handle:
        body = handle.read()
    commits, files, adds, dels, problems = stale_checks(body)
    print("body_bytes=%d live=%d/%d/+%d/-%d stale=%d mode=%s" % (
        len(body.encode()), commits, files, adds, dels, len(problems),
        "send" if send else "dry"))
    for problem in problems:
        print("  ПРОБЛЕМА:", problem)
    if not send:
        return 0
    if problems:
        raise SystemExit("в теле есть устаревшие или непроверенные позиции")
    token = read_token()
    request = urllib.request.Request(
        API,
        data=json.dumps({"body": body}).encode("utf-8"),
        method="PATCH",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "BaHooo-fork-pr",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            updated = json.load(response)
    except urllib.error.HTTPError as error:
        print("HTTP %d" % error.code)
        print(error.read().decode("utf-8", "replace")[:2000])
        return 1
    print("PR #%s updated_at=%s body_len=%d" % (updated["number"], updated["updated_at"], len(updated["body"])))
    print("additions=%s deletions=%s commits=%s files=%s state=%s" % (
        updated["additions"], updated["deletions"], updated["commits"],
        updated["changed_files"], updated["state"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
