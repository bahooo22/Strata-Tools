# -*- coding: utf-8 -*-
"""Приёмка гейта полноты артефакта в двух сборках по push (класс «названные пути ≠ загруженные файлы»).

Мера честная: тело шага берётся из настоящего YAML и исполняется pwsh'ем дословно, поэтому
прогон падает ровно на том тексте, который уйдёт в Actions, - а не на его пересказе.

Почему вообще нужен отдельный гейт: первичник actions/upload-artifact
(src/upload/upload-artifact.ts:31) включает if-no-files-found только на ПУСТОЕ множество,
а поиск (src/shared/search.ts:82-91) - один глоб по всем путям. Красный прогон 43345549955
утащил llama-артефакт из 4 бинарников вместо 9 именно так: множество непустое.

Контроли:
  1. полный набор                     -> rc=0 и «N файлов на месте»
  2. саботаж: один файл исчез         -> rc=1 и это имя в строке
  3. саботаж: опечатка в имени каталога-> rc=1 (не «ноль находок», а названный файл)
  4. саботаж: пустой ARTIFACT_FILES   -> rc=2, «проверка не состоялась»
  5. контроль ложной тревоги          -> rc=0 на полном наборе без единого удаления
  6. один источник истины             -> path: у upload-шага = ${{ env.ARTIFACT_FILES }},
     а шагам мер возвратили warn (не error)

Запуск: python kit418_gate_probe_2026-11-13.py
Коды возврата: 0 - все контроли прошли, 1 - есть провалившиеся, 2 - мера не состоялась.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

STAND = Path("C:/Projects/Strata-3060Ti")
BUILDS = [
    ("strata", STAND / "engine/.github/workflows/kit-build.yml",
     "Бинарники серверов", "Меры и логи прогона"),
    ("llama", STAND / "llama-kit/.github/workflows/kit-build-cuda.yml",
     "Бинарники llama.cpp", "Меры и логи прогона"),
]
GATE_NAME = "набор артефакт"  # подстрока имени гейт-шага
PWSH = "pwsh"


def die(msg: str) -> int:
    print("МЕРА НЕ СОСТОЯЛАСЬ: " + msg)
    return 2


def steps(doc: dict) -> list[dict]:
    out = []
    for job in (doc.get("jobs") or {}).values():
        out.extend(job.get("steps") or [])
    return out


def find(steps_: list[dict], needle: str, build: str) -> dict:
    hits = [s for s in steps_ if needle in (s.get("name") or "")]
    if len(hits) != 1:
        raise SystemExit(die("%s: шагов с «%s» найдено %d, ожидался 1" % (build, needle, len(hits))))
    return hits[0]


def parse_list(value: str) -> list[str]:
    return [ln for ln in value.replace("\r\n", "\n").split("\n") if ln.strip()]


def run_gate(body: str, ws: Path, artifact_files: str) -> tuple[int, str]:
    script = ws.parent / "gate.ps1"
    script.write_text(body, encoding="utf-8")
    env = dict(os.environ)
    env["GITHUB_WORKSPACE"] = str(ws)
    env["ARTIFACT_FILES"] = artifact_files
    # Без этой преамбулы pwsh пишет перенаправленный stdout в OEM-кодировке консоли, и
    # русская строка меры читается как mojibake: rc правильный, а контроль по тексту красный.
    cmd = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
           "& '%s'; exit $LASTEXITCODE" % str(script).replace("'", "''"))
    proc = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-Command", cmd],
                          capture_output=True, text=True, env=env, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def build_tree(ws: Path, files: list[str]) -> None:
    for rel in files:
        p = ws / rel.replace("\\", "/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"MZ")


def main() -> int:
    if not shutil_ok():
        return die("нет pwsh - мера не может исполнить тело шага")
    fails = []
    checks = 0
    for build, path, bin_step, measure_step in BUILDS:
        if not path.is_file():
            return die("нет файла %s" % path)
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        st = steps(doc)
        try:
            gate = find(st, GATE_NAME, build)
        except SystemExit as exc:
            return int(exc.code) if isinstance(exc.code, int) else die(str(exc))
        body = gate.get("run")
        if not body:
            return die("%s: у гейт-шага пустой run" % build)

        env_list = doc.get("env", {}).get("ARTIFACT_FILES")
        if not env_list:
            return die("%s: env.ARTIFACT_FILES пуст в YAML - набор не назван" % build)
        files = parse_list(env_list)
        n = len(files)

        # контроль 6: один источник истины + судьба if-no-files-found
        upload = find(st, bin_step, build)["with"]
        checks += 1
        if upload.get("path") != "${{ env.ARTIFACT_FILES }}":
            fails.append("%s: upload path не берёт env.ARTIFACT_FILES: %r" % (build, upload.get("path")))
        checks += 1
        if upload.get("if-no-files-found") != "error":
            fails.append("%s: на бинарном шаге if-no-files-found не error: %r"
                         % (build, upload.get("if-no-files-found")))
        checks += 1
        meas = find(st, measure_step, build)["with"]
        if meas.get("if-no-files-found") != "warn":
            fails.append("%s: шаг мер лишён warn (пустой лог - симптом, а не причина): %r"
                         % (build, meas.get("if-no-files-found")))

        with tempfile.TemporaryDirectory(prefix="kit418-gate-") as td:
            root = Path(td)
            ws = root / "ws"
            ws.mkdir()
            build_tree(ws, files)

            rc, log = run_gate(body, ws, env_list)
            checks += 1
            if rc != 0 or ("%d файлов на месте" % n) not in log:
                fails.append("%s: полный набор -> rc=%d, ожидалась строка «%d файлов на месте»: %s"
                             % (build, rc, n, log.strip()[:200]))
            else:
                print("%s: полный набор (%d файлов) -> rc=0 пойман" % (build, n))

            one = files[-1].replace("\\", "/")
            (ws / one).unlink()
            rc, log = run_gate(body, ws, env_list)
            checks += 1
            if rc != 1 or Path(one).name not in log:
                fails.append("%s: саботаж «исчез 1 из %d» -> rc=%d, имя файла в логе: %s"
                             % (build, n, rc, Path(one).name in log))
            else:
                print("%s: саботаж 1 из %d -> rc=1 с названным файлом" % (build, n))
            (ws / one).write_bytes(b"MZ")

            typo = env_list.replace(files[0].split("\\")[1], files[0].split("\\")[1] + "-zz")
            rc, log = run_gate(body, ws, typo)
            checks += 1
            if rc != 1:
                fails.append("%s: саботаж «опечатка в каталоге» -> rc=%d (ожидался 1): %s"
                             % (build, rc, log.strip()[:200]))
            else:
                print("%s: саботаж опечатки в пути -> rc=1" % build)

            rc, log = run_gate(body, ws, "\n\n")
            checks += 1
            if rc != 2:
                fails.append("%s: саботаж «пустой список» -> rc=%d (ожидался 2 = не состоялось)"
                             % (build, rc))
            else:
                print("%s: пустой ARTIFACT_FILES -> rc=2 «мерять нечего»" % build)

            rc, log = run_gate(body, ws, env_list)
            checks += 1
            if rc != 0:
                fails.append("%s: контроль ложной тревоги -> rc=%d после отмены саботажей" % (build, rc))
            else:
                print("%s: контроль ложной тревоги -> rc=0" % build)

    print("проверок %d, провалов %d" % (checks, len(fails)))
    for f in fails:
        print("ПРОВАЛ: " + f)
    if fails:
        print("verdict: КРАСНО")
        return 1
    print("verdict: ЗЕЛЁНО")
    return 0


def shutil_ok() -> bool:
    from shutil import which
    return which(PWSH) is not None


if __name__ == "__main__":
    sys.exit(main())
