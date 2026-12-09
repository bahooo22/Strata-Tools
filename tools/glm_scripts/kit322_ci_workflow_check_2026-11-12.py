"""Мера готовности workflow-файлов автоматики комплекта (12.11).

Проверяет три вещи, каждая из которых иначе остаётся непроверенной до первого
живого прогона на раннере:

1. YAML читается, структура job'ов полная (runs-on, timeout-minutes, steps).
2. Каждый репозиторный путь, на который ссылается ``run:``/``with:``, реально
   существует в указанном рабочем дереве. Опечатка в имени CI-скрипта стоит
   вечера на раннере: шаг падает уже после загрузки CUDA-тулчейна.
3. В файле нет путей стенда (``[def]:\\``, ``c:\\users\\``) - в Actions они
   означают, что шаг написан для одного компьютера.
   Число файлов артефакта эта мера не сверяет - для этого есть
   kit418_artifact_count.py, она работает по живому логу прогона.

Вызов (оба дерева обязательны, иначе rc=2 - «проверка не состоялась»):
    python kit322_ci_workflow_check_2026-11-12.py \
        --workflow <путь к yml> [--workflow <путь к yml> ...] \
        --tree strata=<путь> [--tree llama=<путь> ...]

Коды возврата: 0 - все проверки зелёные; 1 - есть находки; 2 - проверка не
состоялась (нет workflow, дерево не читается, вход пуст).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # без парсера мера не имеет смысла
    print("ОТКАЗ: нет модуля yaml (pip install pyyaml) - проверка не состоялась", file=sys.stderr)
    raise SystemExit(2)

# токен пути до расширения: литеры, цифры, -_/. и обратные слеши (pwsh-стиль)
PATH_TOKEN = re.compile(r"[A-Za-z0-9_./\\-]+\.(?:ps1|py|sh|json|yml)\b")
STAND_PATH = re.compile(r"(?i)\b[def]:\\|c:\\users\\")
# ссылки с префиксом рабочего дерева: "strata/..." или "llama/..." в любом стиле слэшей
PREFIXED = re.compile(r"(?i)\b(strata|llama)/")
ARTIFACT_SUFFIX = re.compile(r"^[A-Za-z0-9._-]+$")


def fail(msg: str, findings: list[str]) -> None:
    findings.append(msg)


def check_yaml(wf: Path, findings: list[str]) -> dict:
    """Разбор YAML и проверка структуры job'ов. Возвращает загруженный документ."""
    try:
        doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError) as e:
        fail(f"{wf.name}: YAML не читается: {e}", findings)
        return {}
    if not isinstance(doc, dict):
        fail(f"{wf.name}: верхний уровень не является картой", findings)
        return doc or {}
    # YAML 1.1 превращает ключ "on" в логическое True - проверку надо вести по обоим именам
    trig = doc.get("on", doc.get(True))
    if not isinstance(doc.get("name"), str) or not doc.get("name"):
        fail(f"{wf.name}: нет заполненного name", findings)
    if not isinstance(trig, dict) or not trig:
        fail(f"{wf.name}: нет триггеров (on: push/workflow_dispatch) - проверка не состоялась", findings)
    if not isinstance(doc.get("jobs"), dict) or not doc["jobs"]:
        fail(f"{wf.name}: нет jobs", findings)
        return doc
    if not isinstance(doc.get("permissions"), dict):
        fail(f"{wf.name}: нет блока permissions (снаружи по умолчанию - широкие права)", findings)
    for jn, job in doc["jobs"].items():
        if not isinstance(job, dict):
            fail(f"{wf.name}: job '{jn}' не является картой", findings)
            continue
        if not job.get("runs-on"):
            fail(f"{wf.name}: job '{jn}' без runs-on", findings)
        if not isinstance(job.get("timeout-minutes"), int):
            fail(f"{wf.name}: job '{jn}': timeout-minutes не целое (бессрочный джоб жрёт минуты)", findings)
        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            fail(f"{wf.name}: job '{jn}' без steps", findings)
            continue
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                fail(f"{wf.name}: job '{jn}' step #{i} не является картой", findings)
                continue
            if not (st.get("name") or st.get("uses")):
                fail(f"{wf.name}: job '{jn}' step #{i} без name/uses - в логе не отличить", findings)
            if "run" in st and not st.get("shell") and not st.get("uses"):
                # без явного shell шаг берёт оболочку дефолтного раннера; на windows это pwsh
                fail(f"{wf.name}: job '{jn}' '{st.get('name', i)}': run без shell - оболочка зависит от образа", findings)
    return doc


def check_paths(wf: Path, trees: dict[str, Path], findings: list[str], notes: list[str]) -> int:
    """Существование каждого РЕПОЗИТОРНОГО входа, на который ссылается файл.

    Токены делятся на три класса, и путать их нельзя:
      - путь с префиксом рабочего дерева ("strata/packaging/...") - вход, проверяется;
      - выход прогона (меры, логи, zip) - его в репозитории нет по определению, поэтому
        он помечается, а не проверяется;
      - голое имя ("build_kit.ps1" в pwsh-строке через Join-Path) - тоже вход, ищется по
        известным подкаталогам во всех деревьях.
    """
    text = wf.read_text(encoding="utf-8")
    # where the outputs of a CI run live: measures sidecars, logs, archives
    outputs = re.compile(r"(?i)^(build-measure|elf-proof|markers-|runtime-deps|arch-probe|"
                         r"patch-markers-proof|gpu-infer-kit|kit-weights|build-.*\.log)")
    subdirs = ("packaging/kit/ci", ".github/workflows", "packaging/kit")
    checked = 0
    for raw in sorted(set(PATH_TOKEN.findall(text))):
        norm = raw.replace("\\", "/")
        if norm.endswith(wf.name):
            continue
        leaf = norm.rsplit("/", 1)[-1]
        # wildcard или «.partial.json» из прозы комментария - не путь репозитория: входом
        # считается только конкретное имя, иначе мера ругается на текст, а не на сборку
        if outputs.match(leaf) or norm.startswith("/") or leaf.startswith(".") or "*" in raw:
            notes.append(f"выход прогона или шаблон, в репо не проверяется: {raw}")
            continue
        low = norm.lower()
        hit = next((p for p in trees if low.startswith(p.lower() + "/")), None)
        if hit is not None:
            rel = norm[len(hit) + 1:]
            if rel:
                checked += 1
                if not (trees[hit] / rel).is_file():
                    fail(f"{wf.name}: путь {raw} -> {trees[hit] / rel} не найден в дереве '{hit}'",
                         findings)
            continue
        # голое имя: перебираем известные подкаталоги всех деревьев
        found = [t / sd / leaf for t in trees.values() for sd in subdirs
                 if (t / sd / leaf).is_file()]
        if not found:
            checked += 1
            fail(f"{wf.name}: вход '{leaf}' не найден ни в одном дереве "
                 f"(искали в {'; '.join(subdirs)})", findings)
        else:
            notes.append(f"'{leaf}' найден как {found[0].as_posix()}")
    return checked


def check_stand_paths(wf: Path, findings: list[str]) -> None:
    """Пути стенда в workflow = шаг, который на раннере не выполнится."""
    for n, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
        m = STAND_PATH.search(line)
        if m:
            fail(f"{wf.name}:{n}: путь стенда '{m.group(0)}' - в Actions не существует", findings)


def check_artifact_names(wf: Path, doc: dict, findings: list[str]) -> None:
    """Имена артефактов мер обязаны совпадать с тем, что пишет build_kit.ps1."""
    jobs = doc.get("jobs") or {}
    for jn, job in jobs.items():
        for st in (job or {}).get("steps") or []:
            if not isinstance(st, dict) or "upload-artifact" not in str(st.get("uses", "")):
                continue
            w = st.get("with") or {}
            p = w.get("path")
            if not isinstance(p, str) or not p:
                fail(f"{wf.name}: job '{jn}' upload-artifact без path", findings)
                continue
            for one in [x.strip() for x in p.replace("\\", "/").splitlines() if x.strip()]:
                base = one.rsplit("/", 1)[-1]
                if "${{" in base or base == "*":
                    continue
                if not ARTIFACT_SUFFIX.match(base):
                    fail(f"{wf.name}: job '{jn}' артефакт-путь с небезопасным именем '{base}'", findings)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--workflow", action="append", default=[], dest="workflows",
                    help="путь к .yml (повторяется)")
    ap.add_argument("--tree", action="append", default=[], dest="trees",
                    help="префикс=корень рабочего дерева, напр. strata=C:\\...\\engine")
    a = ap.parse_args()

    if not a.workflows:
        print("ОТКАЗ: ни одного --workflow: сравнивать не с чем", file=sys.stderr)
        return 2
    trees: dict[str, Path] = {}
    for t in a.trees:
        if "=" not in t:
            print(f"ОТКАЗ: --tree '{t}' не в формате префикс=путь", file=sys.stderr)
            return 2
        name, root = t.split("=", 1)
        p = Path(root)
        if not p.is_dir():
            print(f"ОТКАЗ: дерево {name} не найдено ({p}) - проверка не состоялась", file=sys.stderr)
            return 2
        trees[name] = p
    if not trees:
        print("ОТКАЗ: ни одного --tree: путям не с чем сверяться", file=sys.stderr)
        return 2

    findings: list[str] = []
    notes: list[str] = []
    total_lines = 0
    total_paths = 0
    for w in a.workflows:
        wf = Path(w)
        if not wf.is_file():
            print(f"ОТКАЗ: workflow {wf} не найден - проверка не состоялась", file=sys.stderr)
            return 2
        body = wf.read_text(encoding="utf-8")
        if not body.strip():
            print(f"ОТКАЗ: {wf} 0 строк - проверка не состоялась", file=sys.stderr)
            return 2
        total_lines += len(body.splitlines())
        if not body.endswith("\n"):
            fail(f"{wf.name}: нет финального перевода строки", findings)
        check_yaml(wf, findings)
        total_paths += check_paths(wf, trees, findings, notes)
        check_stand_paths(wf, findings)
        check_artifact_names(wf, check_yaml(wf, findings), findings)

    for f in findings:
        print("НАХОДКА: " + f, file=sys.stderr)
    for n in notes:
        print("ВНИМАНИЕ: " + n)
    print(f"вход: workflow {len(a.workflows)}, строк {total_lines}, путей проверено {total_paths}, "
          f"деревьев {len(trees)}, находок {len(findings)}")
    if findings:
        return 1
    print("WORKFLOW GATE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
