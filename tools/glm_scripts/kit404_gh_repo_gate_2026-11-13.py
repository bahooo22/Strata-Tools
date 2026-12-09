"""Каждый вызов gh в workflow обязан знать репозиторий: GH_REPO или флаг --repo.

Причина ровно одна и она измерена 13.11 на прогоне 43415264688: в $GITHUB_WORKSPACE нет git remote
(три checkout кладут дерево в подкаталоги), поэтому gh без GH_REPO падает с «gh: ... set the
GH_TOKEN environment variable»/«no repository» - и падает там, где REST по тому же пути отвечает 200.
Мерка обходит все workflow обоих форков и сверяет каждый run-блок с вызовом gh: окружение шага,
окружение работы и переменные уровня всего workflow, плюс явный флаг --repo/-R в самой строке.

Коды: 2 - файл не читается или не разбирается как YAML (проверка не состоялась);
1 - есть вызов gh без репозитория; 0 - все вызовы обеспечены.
"""
import os
import re
import sys

import yaml

FILES_DEFAULT = [
    r"C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-release.yml",
    r"C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-build.yml",
    r"C:/Projects/Strata-3060Ti/llama-kit/.github/workflows/kit-build-cuda.yml",
]
# Посадка для саботаж-контроля: KIT404_FILES="путь;путь" - мерка идёт по другому входу,
# иначе «зелёный» verdict нельзя отличить от «мерка смотрела не туда».
FILES = [p for p in (os.environ.get("KIT404_FILES") or "").split(";") if p.strip()] or FILES_DEFAULT
GH_CALL = re.compile(r"(^|[|;&(\s])gh\s+[a-z]")
REPO_FLAG = re.compile(r"(^|\s)(--repo|-R)(\s|=)")


def env_names(env):
    """Имена переменных окружения блока (env может быть списком выражений ${{ ... }})."""
    if not isinstance(env, dict):
        return set()
    return {str(k) for k in env}


def main():
    total_calls = 0
    findings = []
    for path in FILES:
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as e:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s не читается (%r)" % (path, e))
            return 2
        try:
            doc = yaml.safe_load(raw)
        except yaml.YAMLError as e:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s не разбирается (%r)" % (path, e))
            return 2
        wf_env = env_names(doc.get("env"))
        jobs = doc.get("jobs") or {}
        n_calls = 0
        for jname, job in jobs.items():
            j_env = wf_env | env_names(job.get("env"))
            for step in (job.get("steps") or []):
                run = step.get("run")
                if not isinstance(run, str) or not GH_CALL.search(run):
                    continue
                n_calls += 1
                s_env = j_env | env_names(step.get("env"))
                named = "GH_REPO" in s_env or bool(REPO_FLAG.search(run))
                head = (step.get("name") or "без имени")[:60]
                print("  [%s] работа=%s шаг=%s env(GH_REPO)=%s флаг --repo=%s"
                      % ("OK" if named else "НАХОДКА", jname, head,
                         "GH_REPO" in s_env, bool(REPO_FLAG.search(run))))
                if not named:
                    findings.append("%s :: %s :: %s" % (path, jname, head))
        total_calls += n_calls
        print("%s: байт=%d работ=%d вызовов gh=%d" % (path.split("/")[-1], len(raw.encode()),
                                                      len(jobs), n_calls))
    print("всего: файлов %d, вызовов gh %d, без репозитория %d"
          % (len(FILES), total_calls, len(findings)))
    if total_calls == 0:
        print("ОТКАЗ: ни одного вызова gh не найдено - мерка ничего не проверила")
        return 2
    if findings:
        for f in findings:
            print("ВНИМАНИЕ: gh без GH_REPO и без --repo: %s" % f)
        return 1
    print("ИТОГ: каждый вызов gh знает репозиторий")
    return 0


if __name__ == "__main__":
    sys.exit(main())
