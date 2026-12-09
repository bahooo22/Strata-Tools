"""Сверка числа файлов артефакта с числом названных путей в workflow (13.11).

Класс дефекта: ``upload-artifact`` печатает «With the provided path, there will be
N files uploaded» и молча предупреждает (``if-no-files-found: warn``), если отдельного
пути в дереве нет. В красном прогоне 43345549955 релизный job называл 9 путей и
загружала 7 - разрыв видно только если сверять числа, а не читать лог глазами.

Мера берёт из YAML все шаги ``actions/upload-artifact`` (имя артефакта и список
путей), а из живого лога прогона - последовательность N в порядке появления, и
требует точного совпадения по шагам.

    python kit418_artifact_count.py --selftest --workflow <путь к yml>
    python kit418_artifact_count.py --repo bahooo22/Strata --run 43359690516 \
        --workflow C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-build.yml
    python kit418_artifact_count.py --list --workflow <путь к yml>   # офлайн, без сети

``--selftest`` и ``--list`` работают на НАСТОЯЩИХ путях из YAML, поэтому ``--workflow``
обязателен: саботаж на выдуманном списке ничего не доказывает.

Коды возврата: 0 - все пары сошлись; 1 - есть разрыв; 2 - проверка не состоялась
(нет лога, нет шагов upload-artifact, путь с маской - по нему число файлов
не восстановить из YAML).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import zipfile

import yaml

UPLOADED = re.compile(r"there will be (\d+) files? uploaded", re.I)
MISSING = re.compile(r"no files were found", re.I)
MASK = re.compile(r"[*?\[\]]")


def norm(text: str) -> str:
    return re.sub(r"[^\w]+", "", (text or "").lower()).replace("_", "")


ENV_REF = re.compile(r"^\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}$")


def expand_paths(raw, job_env: dict, wf_env: dict) -> list[str]:
    """Список путей шага upload-artifact, раскрывая ``${{ env.NAME }}``.

    С 13.11 набор серверов живёт одним списком в ``env.ARTIFACT_FILES`` - им же кормится
    гейт наличия, и вторая копия списка была бы ровно тем дефектом, который гейт ловит.
    Без раскрытия мера увидела бы «путей 1» против девяти файлов в логе и сообщил бы о
    разрыве там, где его нет.
    """
    items = raw if isinstance(raw, list) else str(raw or "").splitlines()
    out: list[str] = []
    for item in items:
        item = item.strip()
        if not item:
            continue
        m = ENV_REF.match(item)
        if not m:
            out.append(item)
            continue
        value = ""
        for env in (job_env, wf_env):
            v = env.get(m.group(1))
            if isinstance(v, str) and v.strip():
                value = v
                break
        if not value:
            out.append(item)
            continue
        out.extend(p.strip() for p in value.splitlines() if p.strip())
    return out


def artifact_steps(wf_path: str) -> list[dict]:
    """Каждый шаг upload-artifact: job, имя шага, имя артефакта, названные пути."""
    with open(wf_path, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    wf_env = {str(k): v for k, v in (doc.get("env") or {}).items()}
    out = []
    for job_id, job in (doc.get("jobs") or {}).items():
        job_env = {str(k): v for k, v in (job.get("env") or {}).items()}
        for step in (job.get("steps") or []):
            uses = str(step.get("uses") or "")
            if "upload-artifact" not in uses:
                continue
            with_ = step.get("with") or {}
            paths = expand_paths(with_.get("path"), job_env, wf_env)
            out.append({
                "workflow": os.path.basename(wf_path),
                "job": str(job.get("name") or job_id),
                "artifact": str(with_.get("name") or "<без имени>"),
                "paths": paths,
            })
    return out


def job_log_files(root: str) -> dict[str, list[str]]:
    """Каталог распакованного лога -> {нормализованное имя job: файлы по порядку}.

    Архив Actions уложен двояко: в корне лежат сводные файлы job вида
    ``<индекс>_<job>.txt``, а под ними - каталоги ``<job>/<индекс>_<шаг>.txt``.
    Строка «there will be N files uploaded» в красном прогоне 43345549955
    обнаружилась только в сводном файле, поэтому мера читает сводный, а каталог
    шагов служит запасным вариантом: одна сводка на job, иначе числа теряются.
    """
    whole: dict[str, str] = {}
    steps: dict[str, list[tuple[int, str]]] = {}
    top = os.path.abspath(root)
    for dirpath, _dirs, names in os.walk(root):
        if os.path.abspath(dirpath) == top:
            for n in names:
                m = re.match(r"^(\d+)_(.+)\.txt$", n)
                if m:
                    whole.setdefault(norm(m.group(2)), os.path.join(dirpath, n))
            continue
        key = norm(re.sub(r"^\d+_", "", os.path.basename(dirpath)))
        for n in names:
            if not n.lower().endswith(".txt"):
                continue
            m = re.match(r"^(\d+)_", os.path.splitext(n)[0])
            steps.setdefault(key, []).append((int(m.group(1)) if m else 10 ** 6,
                                              os.path.join(dirpath, n)))
    out = {k: [v] for k, v in whole.items()}
    for k, v in steps.items():
        out.setdefault(k, [p for _i, p in sorted(v)])
    return {k: v for k, v in out.items() if v}


def observed(paths: list[str]) -> tuple[list[int], int]:
    """Числа N в порядке появления и счёт строк «нет файлов»."""
    nums: list[int] = []
    misses = 0
    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if MISSING.search(line):
                    misses += 1
                m = UPLOADED.search(line)
                if m:
                    nums.append(int(m.group(1)))
    return nums, misses


def match_job(files: dict[str, list[str]], job: str) -> str | None:
    key = norm(job)
    if key in files:
        return key
    cands = [k for k in files if k and (k in key or key in k)]
    return max(cands, key=len) if cands else None


def compare(steps: list[dict], nums: list[int], misses: int) -> tuple[bool, list[str]]:
    """Пошаговое сравнение: each реально отработавший шаг обязан дать своё число."""
    findings: list[str] = []
    if misses:
        findings.append("в логе %d строк(и) «нет файлов по пути» (warn-режим)" % misses)
    masked = [s for s in steps if any(MASK.search(p) for p in s["paths"])]
    if masked:
        return False, ["путь с маской в шаге(ах) %s - число файлов по нему нельзя сверять со списком"
                       % ", ".join(m["artifact"] for m in masked)]
    if not steps:
        return False, ["в workflow нет ни одного шага upload-artifact - сверять не с чем"]
    if len(nums) > len(steps):
        return False, [f"чисел N в логе {len(nums)}, а шагов upload-artifact {len(steps)} - сопоставление некорректно"]
    if len(nums) == len(steps):
        for step, n in zip(steps, nums):
            if n != len(step["paths"]):
                findings.append("артефакт %s: названо путей %d, загружено %d"
                                % (step["artifact"], len(step["paths"]), n))
        return (not findings), findings
    # часть шагов не отработала (if: при упавшем job) - порядок N сохраняем, но
    # требуем, чтобы каждое названное число встретилось среди observed
    rest = list(nums)
    for step in steps:
        want = len(step["paths"])
        if want in rest:
            rest.remove(want)
        else:
            findings.append("артефакт %s: названо путей %d, такого числа в логе нет (остаток %s)"
                            % (step["artifact"], want, rest))
    if rest:
        findings.append("в логе остались числа N без шага: %s" % rest)
    return (not findings), findings


def selftest(steps_all: list[dict]) -> int:
    """Саботаж: убрать названный путь из реального списка - мера обязана найти разрыв."""
    if not steps_all:
        print("ОТКАЗ: нет реальных шагов для саботажа - проверка не состоялась")
        return 2
    src = steps_all[0]
    if len(src["paths"]) < 2:
        print("ОТКАЗ: в первом шаге меньше двух путей - саботаж неработоспособен")
        return 2
    ok, real = compare([src], [len(src["paths"])], 0)
    print("контроль без саботажа: %s (%s)" % ("зелёный" if ok else "КРАСНЫЙ", "; ".join(real) or "находков 0"))
    sabotaged = dict(src)
    sabotaged["paths"] = src["paths"][:-1]
    ok2, mut = compare([sabotaged], [len(src["paths"])], 0)
    print("саботаж (один путь убран из списка): %s (%s)"
          % ("найдено" if not ok2 else "НЕ НАЙДЕНО - мера пуста", "; ".join(mut) or "находков 0"))
    ok3, miss = compare([src], [len(src["paths"]) - 1], 0)
    print("саботаж (загружено на один меньше): %s (%s)"
          % ("найдено" if not ok3 else "НЕ НАЙДЕНО - мера пуста", "; ".join(miss) or "находков 0"))
    ok4, warn = compare([src], [len(src["paths"])], 1)
    print("саботаж (строка «нет файлов по пути»): %s (%s)"
          % ("найдено" if not ok4 else "НЕ НАЙДЕНО - мера пуста", "; ".join(warn) or "находков 0"))
    return 0 if (ok and not ok2 and not ok3 and not ok4) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="bahooo22/Strata")
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--workflow", action="append", default=[])
    ap.add_argument("--logs", default="", help="каталог распакованного лога вместо скачивания")
    ap.add_argument("--list", action="store_true", help="только назвать списки путей из YAML")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    steps_all: list[dict] = []
    for wf in args.workflow:
        if not os.path.isfile(wf):
            print("ОТКАЗ: workflow не читается: %s" % wf)
            return 2
        steps_all.extend(artifact_steps(wf))
    if not steps_all:
        print("ОТКАЗ: ни одного шага upload-artifact - нужен --workflow <путь к yml>, "
              "проверка не состоялась")
        return 2

    if args.selftest:
        return selftest(steps_all)

    if args.list:
        for s in steps_all:
            print("%-18s %-42s %-44s путей %d"
                  % (s["workflow"], s["job"][:42], s["artifact"][:44], len(s["paths"])))
        return 0

    if not args.run:
        print("ОТКАЗ: нужен --run <id> (или --list / --selftest)")
        return 2

    root = args.logs
    if not root:
        import kit418_logs
        root = os.path.join(r"C:\tmp", "kit418", str(args.run))
        zpath = os.path.join(root, "logs.zip")
        if not os.path.isdir(root) or not os.path.isfile(zpath):
            os.makedirs(root, exist_ok=True)
            kit418_logs.download(args.run, args.repo, zpath)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(root)

    files = job_log_files(root)
    if not files:
        print("ОТКАЗ: в %s нет ни одного файла лога - прогон ещё не закончился или архив пуст" % root)
        return 2

    groups: dict[str, list[dict]] = {}
    for s in steps_all:
        groups.setdefault(s["job"], []).append(s)
    bad = 0
    checked = 0
    for job, steps in groups.items():
        key = match_job(files, job)
        if key is None:
            print("пропуск: job %r не найден среди %d job в логе прогона (workflow другого форка?)"
                  % (job[:40], len(files)))
            continue
        nums, misses = observed(files[key])
        ok, findings = compare(steps, nums, misses)
        print("[%-14s / %s] артефактов %d, названо путей %s; числа N в логе %s; «нет файлов»: %d -> %s"
              % (steps[0]["workflow"][:14], job[:40], len(steps),
                 [len(s["paths"]) for s in steps], nums, misses,
                 "сходится" if ok else "РАЗРЫВ"))
        for st in steps:
            checked += 1
        for f in findings:
            bad += 1
            print("   НАХОДКА: %s" % f)
    if checked == 0:
        print("ОТКАЗ: ни один job этого workflow не найден в логе - проверка не состоялась")
        return 2
    print("вердикт: проверено артефактов %d, находок %d" % (checked, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
