# -*- coding: utf-8 -*-
"""Синтаксис каждого bash-блока workflow проверяется до запуска прогона.

Зачем: шаг «Публикация ассетом релиза» в прогоне 43422717479 упал на `syntax error near
unexpected token '}'` - в скопии условие if/then закрыто фигурной скопкой вместо fi. Такой
дефект не виден ни одному YAML-парсеру и не ловился ни одной прежней меркой, а стоит он
полного цикла сборки: 112 минут и прогон, упавший последним шагом, когда архив уже собран.
GitHub разбирает блок только на раннере, поэтому проверка обязана запускаться локально:
`bash -n` по тексту каждого блока.

Подстановки `${{ ... }}` до разбора сворачиваются в один токен: для bash это не синтаксис,
а после подстановки на раннере блок разбирается ровно так же.

Три защиты от ложнокрасного и ложнозелёного verdict:
  - `bash` берётся только настоящий GNU bash: голый `bash` в PATH этого окна резолвится в
    WSL-заглушку, которая отвечает `execvpe(/bin/bash) failed` с rc=1 на ЗДОРОВОМ коде;
  - rc!=0 без слова syntax в stderr - это «проверка не состоялась» (rc=2), а не находка;
  - саботаж (тот же дефект if/`}`) обязан быть пойман, иначе мерка мертва.

Аргументом годится и путь на диске, и https://raw.githubusercontent.com/... - локальное
дерево форка llama.cpp отстаёт от GitHub, а исполняется там именно ревизия с GitHub.

Использование:
    python -X utf8 ci_bash_blocks_syntax.py <файл.yml или URL> [ещё ...]

Коды: 0 - все блоки читаются, 1 - найден битый блок, 2 - проверка не состоялась.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import yaml

SUBST = re.compile(r"\$\{\{.*?\}\}", re.S)
SYNTAX_MARK = re.compile(r"syntax error|unexpected token|unexpected end of file", re.I)
# Тот же класс дефекта, что уронил шаг 16: if/then, закрытый фигурной скопкой.
SABOTAGE = 'if [ -z "${X:-}" ]; then\n  echo "нет тега"\n  exit 1\n}\necho ok\n'


class NotMeasured(Exception):
    """Проверка не состоялась: вход битый, bash недоступен и т. п."""


def find_bash():
    """Полный путь к GNU bash или NotMeasured: WSL-заглушка не годится."""
    cands = []
    for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(root)
        if base:
            cands.append(os.path.join(base, "Git", "bin", "bash.exe"))
            cands.append(os.path.join(base, "Programs", "Git", "bin", "bash.exe"))
    which = shutil.which("bash")
    if which:
        cands.append(which)
    for c in cands:
        if not c or not os.path.isfile(c):
            continue
        try:
            p = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=30)
        except OSError:
            continue
        first = (p.stdout or "").splitlines()
        if p.returncode == 0 and first and "GNU bash" in first[0]:
            return c
    raise NotMeasured("GNU bash не найден (перепробовано: %s)" % ", ".join(cands) or "пусто")


BASH = None


def bash_check(text):
    """(rc, stderr+stdout) для `bash -n` по тексту блока во временном файле."""
    fd, path = tempfile.mkstemp(suffix=".sh")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        p = subprocess.run([BASH, "--norc", "-n", path], capture_output=True, text=True)
        return p.returncode, ((p.stderr or "") + (p.stdout or "")).strip()
    finally:
        os.unlink(path)


def load(path_or_url):
    if path_or_url.startswith("https://"):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": "ci-bash-blocks"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read().decode("utf-8", "replace")
        except Exception as exc:
            raise NotMeasured("%s: %r" % (path_or_url[:80], exc))
    else:
        try:
            raw = open(path_or_url, encoding="utf-8").read()
        except OSError as exc:
            raise NotMeasured("не читается %s (%s)" % (path_or_url, exc))
    if not raw.strip():
        raise NotMeasured("пустой вход %s" % path_or_url)
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise NotMeasured("yaml не разбирается: %s" % str(exc)[:200])
    items = []
    for job, spec in (doc.get("jobs") or {}).items():
        for st in spec.get("steps") or []:
            if st.get("run") is None:
                continue
            items.append((job, st.get("name") or "(без имени)",
                          str(st.get("shell") or ""), str(st["run"])))
    return raw, items


def main(argv):
    global BASH
    BASH = find_bash()
    print("bash: %s" % BASH)
    rc, err = bash_check(SUBST.sub("PLACEHOLDER", SABOTAGE))
    if rc == 0 or not SYNTAX_MARK.search(err):
        raise NotMeasured("саботаж (if, закрытый `}`) не пойман как синтаксис: rc=%d %s"
                          % (rc, err[:200]))
    print("саботаж пойман: rc=%d %s" % (rc, err.splitlines()[-1][:120]))

    total = 0
    bad = 0
    for path in argv:
        raw, items = load(path)
        runs = [x for x in items if x[2].lower() not in ("pwsh", "powershell")
                and not x[2].lower().startswith("pwsh")]
        print("%s: байт=%d шагов с run=%d из них bash=%d"
              % (os.path.basename(path), len(raw.encode("utf-8")), len(items), len(runs)))
        if not runs:
            raise NotMeasured("в %s нет bash-блоков - мерить нечего" % path)
        for (job, name, sh, text) in runs:
            total += 1
            r, e = bash_check(SUBST.sub("PLACEHOLDER", text))
            if r == 0:
                continue
            if not SYNTAX_MARK.search(e):
                raise NotMeasured("блок %r: rc=%d, но это не синтаксис: %s"
                                  % (name, r, e[:200]))
            bad += 1
            print("  ПРОВАЛ [%s] %s (shell=%r):" % (job, name, sh))
            for line in e.splitlines():
                print("      %s" % line)
    print("блоков проверено: %d, битых: %d" % (total, bad))
    if bad:
        print("ИТОГ: битые bash-блоки: %d" % bad)
        return 1
    print("ИТОГ: все bash-блоки читаются")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("нужен хотя бы один путь к workflow .yml - проверка не состоялась")
        raise SystemExit(2)
    try:
        raise SystemExit(main(sys.argv[1:]))
    except NotMeasured as exc:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % exc)
        raise SystemExit(2)
