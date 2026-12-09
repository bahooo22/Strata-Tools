# -*- coding: utf-8 -*-
"""Статический аудит kit-workflow'ов перед двухчасовым прогоном в Actions.

Ловит класс дефектов, который не виден ни в одной самопроверке скриптов: шаблон или
ссылка, которые живой Actions разорвёт на середине долгого job'а. Мерка обязана уметь
падать, поэтому --selftest подаёт ей синтетический workflow с зарытыми поломками и
контроль ложной тревоги на заведомо здоровом файле.

Запуск:
    python kit_ci_static_audit.py            # по трём реальным файлам
    python kit_ci_static_audit.py --selftest # саботаж-контроль
Коды возврата: 0 чисто, 1 находки, 2 проверка не состоялась.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

STAND = Path("C:/Projects/Strata-3060Ti")
REPO_TREES = {
    "bahooo22/Strata": STAND / "engine",
    "bahooo22/llama.cpp": STAND / "llama-kit",
}
TARGETS = [
    ("Strata kit-build", "bahooo22/Strata", STAND / "engine/.github/workflows/kit-build.yml"),
    ("Strata kit-release", "bahooo22/Strata", STAND / "engine/.github/workflows/kit-release.yml"),
    ("llama kit-build-cuda", "bahooo22/llama.cpp",
     STAND / "llama-kit/.github/workflows/kit-build-cuda.yml"),
]

# Проверяем существование только у исходников и скриптов: выходов сборки (build*) в
# дереве до прогона нет по определению, а ссылки на github/hf-URL к файлам отношения не имеют.
PATH_RE = re.compile(r"[A-Za-z0-9_.\-/\\]+(?:packaging|\.github|cmake|CMakeLists)[A-Za-z0-9_.\-/\\]*")
KNOWN_HEADS = ("packaging", ".github", "cmake", "CMakeLists.txt", "src", "include")
STAND_PATH_RE = re.compile(r"[A-Za-z]:[\\/](?:Projects|eXample|tmp)[\\/]|[/][cmp]/(?:Projects|eXample)")
def is_build_output(segs: list[str]) -> bool:
    """Выход сборки: каталог build* где-то кроме последнего сегмента.

    Сверка именно по сегментам-каталогам, а не по подстроке: имя файла build_kit.ps1
    начинается с build, но сборочным выходом не является, и прежний фильтр по подстроке
    молча пропускал такую проверку.
    """
    return any(s.startswith("build") for s in segs[:-1])
FLOATING_REF_RE = re.compile(r"uses:\s*(\S+)@(main|master|latest)\b")
ENV_REF_RE = re.compile(r"\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def normalize(p: str) -> str:
    return p.replace("\\", "/").strip("/ ")


def collect_env(doc: dict, job: dict, step: dict) -> dict:
    env = {}
    for layer in (doc.get("env"), job.get("env"), step.get("env")):
        if isinstance(layer, dict):
            env.update(layer)
    return env


def resolve_expr(value, env: dict):
    """Подставляет ${{ env.X }} в значениях with: - репозиторий кросс-чекаута задаётся именно так."""
    if not isinstance(value, str):
        return value
    out = value
    for _ in range(3):
        m = ENV_REF_RE.search(out)
        if not m:
            break
        repl = env.get(m.group(1))
        if repl is None:
            break
        out = out[: m.start()] + str(repl) + out[m.end():]
    return out


def checkouts_of(doc: dict) -> dict:
    """path каталога чекаута -> (repository, ref). Дефолтный checkout - корень workspace."""
    out = {".": (None, None)}
    for job in (doc.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            uses = step.get("uses") or ""
            if not uses.startswith("actions/checkout"):
                continue
            env = collect_env(doc, job, step)
            with_ = step.get("with") or {}
            path = normalize(str(resolve_expr(with_.get("path", "."), env)))
            repo = resolve_expr(with_.get("repository"), env)
            ref = resolve_expr(with_.get("ref"), env)
            out[path] = (repo, ref)
    return out


def path_findings(rel_token: str, dir_trees: dict, own_repo: str) -> list[str]:
    """Куда именно указывает путь из run-блока и живёт ли он там.

    Строгая привязка: сегмент, совпадающий с каталогом чекаута, обязывает файл быть в
    дереве этого репозитория. Без такого сегмента ищем по известной вершине (packaging,
    .github, cmake) в любом доступном дереве - так префикс вида $env:GITHUB_WORKSPACE/llama
    не даёт ложной находки, а отсутствующий скрипт всё равно находится.
    """
    segs = [s for s in normalize(rel_token).split("/") if s]
    for i, s in enumerate(segs):
        if s in dir_trees and i + 1 < len(segs):
            tree, _croot, repo_id, _ref = dir_trees[s]
            inner = segs[i + 1:]
            if is_build_output(inner):
                return []
            if not (tree / "/".join(inner)).exists():
                return [f"путь {rel_token} нет в {repo_id} (чекаут в '{s}/')"]
            return []
    for i, s in enumerate(segs):
        if s in KNOWN_HEADS:
            inner = segs[i:]
            if is_build_output(inner):
                return []
            trees = [t for (t, _p, _r, _f) in dir_trees.values()]
            if own_repo in REPO_TREES:
                trees.append(REPO_TREES[own_repo])
            if any((t / "/".join(inner)).exists() for t in trees):
                return []
            return [f"файл {'/'.join(inner)} не найден ни в одном чекауте прогона"]
    return []


def audit(name: str, own_repo: str, doc: dict, text: str) -> tuple[list[str], list[str]]:
    bad: list[str] = []
    warn: list[str] = []
    jobs = doc.get("jobs") or {}
    co = checkouts_of(doc)
    # каталог -> дерево, к которому он относится (свой репозиторий или кросс-чекаут)
    dir_trees = {}
    for path, (repo, ref) in co.items():
        repo_id = repo or own_repo
        tree = REPO_TREES.get(str(repo_id))
        if tree is None:
            warn.append(f"{name}: чекаут {path or '.'} из {repo_id} локально не сверяется")
            continue
        dir_trees[path] = (tree, path, str(repo_id), ref)

    for jname, job in jobs.items():
        if "timeout-minutes" not in job:
            bad.append(f"{name}/{jname}: нет timeout-minutes")
        runs = []
        for idx, st in enumerate(job.get("steps") or []):
            sname = st.get("name") or f"шаг {idx}"
            run = st.get("run") or ""
            runs.append(run)
            env = collect_env(doc, job, st)
            if re.search(r"(^|[\s;&|(])gh\s", run) and "GH_TOKEN" not in env:
                bad.append(f"{name}/{jname}/{sname}: вызывает gh без GH_TOKEN в env")
            for m in PATH_RE.finditer(run):
                for f in path_findings(m.group(0), dir_trees, own_repo):
                    bad.append(f"{name}/{jname}/{sname}: {f}")
            uses = st.get("uses") or ""
            if uses and "@" not in uses:
                bad.append(f"{name}/{jname}/{sname}: uses без версии: {uses}")
        joined = "\n".join(runs)
        if "gh release upload" in joined:
            perms = job.get("permissions") or doc.get("permissions") or {}
            if perms.get("contents") != "write":
                bad.append(f"{name}/{jname}: публикует ассет без permissions contents:write")

    for m in FLOATING_REF_RE.finditer(text):
        bad.append(f"{name}: плавающий реф у {m.group(1)}@{m.group(2)} - сборка не воспроизводима")
    for n, line in enumerate(text.splitlines(), 1):
        if STAND_PATH_RE.search(line):
            bad.append(f"{name}:{n}: путь стенда в workflow - Actions его не увидит")
    for path, (_repo, ref) in co.items():
        if _repo and str(ref) in ("main", "master"):
            warn.append(f"{name}: кросс-чекаут {path} берёт плавающий ref={ref} "
                        "(один источник истины CI-скриптов, воспроизводимость не закреплена)")
    return bad, warn


SABOTAGE = """
name: Fake
on: push
permissions:
  contents: read
env:
  FOO: bar
jobs:
  broken:
    runs-on: windows-2022
    steps:
      - name: Публикация без токена
        run: gh release upload v1 x.zip
      - name: Битый путь
        run: python strata/packaging/kit/ci/net_eschody_script.py
      - name: Путь мимо известного дерева
        run: pwsh -File strata\\packaging\\kit\\ci\\prostaya_dir
      - uses: actions/checkout
      - uses: actions/checkout@main
"""

WRONG_REPO = """
name: WrongRepo
on: push
permissions:
  contents: read
jobs:
  bad:
    runs-on: windows-2022
    timeout-minutes: 10
    env:
      REPO: bahooo22/llama.cpp
    steps:
      - uses: actions/checkout@v4
        with:
          repository: ${{ env.REPO }}
          path: strata
      - name: Путь из чужого репозитория
        run: python strata/packaging/kit/ci/build_kit.ps1
"""

HEALTHY = """
name: Good
on: push
permissions:
  contents: write
jobs:
  ok:
    runs-on: windows-2022
    timeout-minutes: 10
    env:
      REPO: bahooo22/Strata
    steps:
      - uses: actions/checkout@v4
        with: { path: strata }
      - name: Публикация
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: gh release upload v1 x.zip
      - name: Скрипт из чекаута существует
        run: python strata/.github/workflows
      - name: Выход сборки не проверяем
        run: python strata/build-kit/x.py
"""


def selftest() -> int:
    doc = yaml.safe_load(SABOTAGE)
    bad, _ = audit("Fake", "bahooo22/Strata", doc, SABOTAGE)
    want = {
        "gh без GH_TOKEN": any("GH_TOKEN" in b for b in bad),
        "битый путь в чекауте": any("net_eschody_script" in b for b in bad),
        "uses без версии": any("uses без версии" in b for b in bad),
        "плавающий реф uses": any("плавающий реф" in b for b in bad),
        "нет timeout-minutes": any("timeout-minutes" in b for b in bad),
    }
    for k, v in want.items():
        print(f"  саботаж «{k}»: {'пойман' if v else 'НЕ ПОЙМАН'}")
    # отдельный саботаж: путь с префиксом каталога, в дереве которого файла нет
    wrong_repo = yaml.safe_load(WRONG_REPO)
    wb, _w = audit("WrongRepo", "bahooo22/llama.cpp", wrong_repo, WRONG_REPO)
    want["строгая привязка к чекауту"] = any("чекаут в 'strata/'" in b for b in wb)
    print(f"  саботаж «строгая привязка к чекауту»: "
          f"{'пойман' if want['строгая привязка к чекауту'] else 'НЕ ПОЙМАН'}  {wb[:1]}")
    good_doc = yaml.safe_load(HEALTHY)
    gbad, _gw = audit("Good", "bahooo22/Strata", good_doc, HEALTHY)
    want["контроль ложной тревоги чист"] = not gbad
    print(f"  контроль ложной тревоги: {'чисто' if not gbad else gbad}")
    if not all(want.values()):
        print("selftest: ПРОВАЛ")
        return 1
    print(f"selftest: {sum(want.values())}/{len(want)} OK")
    return 0


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest()
    all_bad: list[str] = []
    all_warn: list[str] = []
    for name, repo_id, path in TARGETS:
        if not path.is_file():
            print(f"ОТКАЗ: нет файла {path} - проверка не состоялась", file=sys.stderr)
            return 2
        text = path.read_text(encoding="utf-8")
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as e:
            print(f"ОТКАЗ: {path.name} не парсится как YAML: {e}", file=sys.stderr)
            return 2
        jobs = doc.get("jobs") or {}
        n_steps = sum(len(j.get("steps") or []) for j in jobs.values())
        print(f"{name}: job'ов={len(jobs)} шагов={n_steps}")
        b, w = audit(name, repo_id, doc, text)
        all_bad += b
        all_warn += w
    if all_warn:
        print()
        for w in all_warn:
            print(f"  ПРЕДУПРЕЖДЕНИЕ: {w}")
    print()
    if all_bad:
        for b in all_bad:
            print(f"  НАХОДКА: {b}")
        print(f"verdict: BAD findings={len(all_bad)} warnings={len(all_warn)}")
        return 1
    print(f"verdict: ЧИСТО (находок нет, предупреждений {len(all_warn)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
