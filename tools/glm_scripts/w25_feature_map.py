#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W25 шаг 1 - карта фич main.

Источник: `git log --no-merges main` (только наши коммиты, subject начинается с "RU: ").
Группировка: волновой тег в subject (W13, W17, S1-KV, Q4-MONOMOE, NEMO-DECODE, ...); коммиты без тега
склеиваются в кластеры по ключевым словам subject, чтобы карта осталась картой фич, а не перечнем хешей.
Для каждой строки снимаются env-переменные и флаги, добавленные в диффах волн, и текст "зачем" из
docs/workflow/tasks/<TASK>/TASK_IDEA.md, если задача с таким номером волны есть.

Выход - docs/FEATURE-MAP.md.  Колонки "зачем/почему" скрипт заполняет кандидатами из TASK_IDEA и
заголовков коммитов; их правит человек (роль H), поэтому файл помечен как сгенерированный, но не
защит от ручных правок: повторный прогон пишет рядом FEATURE-MAP.auto.md, чтобы не затереть ручную вычитку.

Запуск:  python -X utf8 w25_feature_map.py <WORKTREE> [OUT.md]
"""
import pathlib
import re
import subprocess
import sys
import unicodedata
from collections import OrderedDict, Counter

RU_PREFIX = "RU: "
WAVE_RE = re.compile(
    r"^(?:RU:\s*)?((?:W|Q|S|P|R)\d{1,2}[0-9A-Za-z]*(?:-[A-Za-z0-9]+)*|W-[A-Z0-9-]+|NEMO-[A-Z]+|"
    r"UPSTREAM[A-Z0-9-]*|GRID-[A-Z0-9-]+|CLEANUP|CLEAN-?UP|START-HERE|CI|README|GH)",
    re.IGNORECASE,
)
ENV_RE = re.compile(r"\bSTRATA_[A-Z0-9_]{3,}\b")
# a CLI flag the parser really compares against an argument ("--kv-type"), not a recipe quoted in docs
FLAG_RE = re.compile(r'"(--[a-z][a-z0-9][a-z0-9-]{1,24})"')
CODE_PATH = re.compile(r"^(engine|src|include|metal|sycl|app|serve|terminal|client)/")
FN_WORDS = set("""и в на для из как что это не с по к от до же ли ещё еще все весь при без через после
до пока часть новый старые старый путь одна один тоже если то при этом самый сама""".split())
STOP = FN_WORDS | {w.lower() for w in
                   "the and for with from that this then into your our are was will not".split()}


def run_git(cwd, args):
    r = subprocess.run(["git", "-C", str(cwd), "-c", "core.quotepath=false", "-c", "i18n.logOutputEncoding=UTF-8"]
                       + args, capture_output=True)
    return r.stdout.decode("utf-8", "replace")


def split_commits(text):
    """git log --pretty=format:@@@%h|%ad|%s -> [(h, date, subject)]"""
    out = []
    for chunk in text.split("@@@")[1:]:
        head = chunk.split("\n", 1)[0]
        parts = head.split("|", 2)
        if len(parts) == 3:
            out.append(tuple(parts))
    return out


GREP = ["--grep=" + RU_PREFIX, "--fixed-strings"]


def names_by_commit(cwd, rng):
    text = run_git(cwd, ["log", "--no-merges", "--date=short", "--name-only"] + GREP
                   + ["--pretty=format:@@@%h", rng])
    cur, acc = None, OrderedDict()
    for line in text.splitlines():
        if line.startswith("@@@"):
            cur = line[3:].strip()
            acc[cur] = []
        elif line.strip() and cur:
            acc[cur].append(line.strip())
    return acc


def added_tokens(cwd, rng):
    """env/flags added on '+' lines of code files (docs excluded: they quote CLI recipes)"""
    text = run_git(cwd, ["log", "--no-merges", "--raw", "-U0", "--color=never"] + GREP
                   + ["--pretty=format:@@@%h", rng])
    cur, env, flg = None, {}, {}
    code = False
    for line in text.splitlines():
        if line.startswith("@@@"):
            cur = line[3:].strip()
            env[cur], flg[cur] = set(), set()
            code = False
            continue
        if not cur:
            continue
        if line.startswith(":"):                      # --raw file record
            code = bool(CODE_PATH.search(line.split("	")[-1].strip()))
            continue
        if not code or not line.startswith("+"):
            continue
        env[cur] |= set(ENV_RE.findall(line))
        flg[cur] |= set(FLAG_RE.findall(line))
    return env, flg


def wave_of(subject):
    m = WAVE_RE.match(subject)
    if m:
        return m.group(1).upper()
    return ""


def keywords(subject, k=3):
    body = subject[len(RU_PREFIX):] if subject.startswith(RU_PREFIX) else subject
    body = re.sub(r"\([^)]*\)", " ", body)
    words = [w for w in re.findall(r"[A-Za-zА-Яа-яЁё0-9_\-]{4,}", body)
             if w.lower() not in STOP]
    return " ".join(words[:k]).lower()


def task_hints(cwd):
    """wave -> (dir, why text) from docs/workflow/tasks/*/TASK_IDEA.md and IMPL_PLAN.md"""
    hints = {}
    for d in sorted(pathlib.Path(cwd).glob("docs/workflow/tasks/*")):
        if not d.is_dir():
            continue
        why = ""
        for name in ("TASK_IDEA.md", "IMPL_PLAN.md"):
            f = d / name
            if f.exists():
                txt = f.read_text(encoding="utf-8", errors="replace")
                body = re.sub(r"^#.*$", "", txt, flags=re.M)
                sentences = [s.strip() for s in re.split(r"(?<=[.!])\s+", body) if len(s.strip()) > 40]
                if sentences:
                    why = sentences[0][:260]
                    break
        hints[d.name] = why
    return hints


def main():
    if len(sys.argv) < 2:
        print("usage: w25_feature_map.py <WORKTREE> [OUT.md]")
        return 2
    cwd = pathlib.Path(sys.argv[1]).resolve()
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else cwd / "docs" / "FEATURE-MAP.auto.md"
    log = run_git(cwd, ["log", "--no-merges", "--date=short", "--pretty=format:@@@%h|%ad|%s", "main"])
    commits = [c for c in split_commits(log) if c[2].startswith(RU_PREFIX)]
    rng = commits[-1][0] + "^.." + commits[0][0]
    names = names_by_commit(cwd, rng)
    add_env, add_flag = added_tokens(cwd, rng)
    hints = task_hints(cwd)
    dirs = sorted(hints)

    waves = OrderedDict()
    rest = []
    for h, date, subj in commits:
        w = wave_of(subj)
        if w:
            waves.setdefault(w, []).append((h, date, subj))
        else:
            rest.append((h, date, subj))

    def match_task(wave):
        key = wave.replace("_", "-")
        cand = [d for d in dirs if d.upper().startswith(key + "-") or d.upper() == key]
        if not cand and re.match(r"^W\d+$", key):
            cand = [d for d in dirs if d.upper().startswith(key)]
        return cand[0] if cand else ""

    lines = [
        "# FEATURE-MAP",
        "",
        "<!-- СГЕНЕРИРОВАНО glm/scripts/w25_feature_map.py; колонки «зачем» и «почему» правятся руками. -->",
        "<!-- Источник: git log --no-merges main (только коммиты с префиксом `RU: `),",
        f"     диапазон `{rng}` ({len(commits)} коммитов), реестр `docs/workflow/tasks/` ({len(dirs)} задач). -->",
        "",
        "## Волны с тегом в subject",
        "",
        "| волна | задача реестра | коммиты | что (первый заголовок) | зачем (кандидат из TASK_IDEA) | где включается |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for w, cs in waves.items():
        task = match_task(w)
        envs, flags = set(), set()
        for h, _, _ in cs:
            envs |= add_env.get(h, set())
            flags |= add_flag.get(h, set())
        top = sorted({p for h, _, _ in cs for p in names.get(h, []) if CODE_PATH.match(p)})[:6]
        what = cs[0][2][len(RU_PREFIX):][:150]
        why = (hints.get(task, "") or "")[:220].replace("|", "\\|").replace("\n", " ")
        sw = ", ".join(sorted(envs)[:8]) + (", " if envs and flags else "") + ", ".join(sorted(flags)[:8])
        lines.append("| **%s** | %s | %d (`%s`..`%s`) | %s | %s | %s |" % (
            w, task or "—", len(cs), cs[-1][0], cs[0][0],
            what.replace("|", "\\|"), why, (sw or "—")[:200]))
        lines.append("| | файлы | | %s | | |" % ", ".join("`%s`" % p for p in top))

    clus = OrderedDict()
    for h, date, subj in rest:
        clus.setdefault(keywords(subj), []).append((h, date, subj))
    big = sorted(clus.items(), key=lambda kv: -len(kv[1]))
    lines += ["", "## Правки без волнового тега (кластеры по первым значимым словам)", "",
              "| кластер | коммитов | пример коммита | трогает файлы |", "| --- | ---: | --- | --- |"]
    for key, cs in big[:40]:
        envs = set()
        for h, _, _ in cs:
            envs |= add_env.get(h, set())
        files = sorted({p for h, _, _ in cs for p in names.get(h, []) if CODE_PATH.match(p)})[:3]
        lines.append("| %s | %d | `%s` %s | %s |" % (
            key or "(пусто)", len(cs), cs[0][0], cs[0][2][len(RU_PREFIX):][:90].replace("|", "\\|"),
            ", ".join("`%s`" % f for f in files) + ("; " + ", ".join(sorted(envs)[:4]) if envs else "")))
    tail = sum(len(cs) for _, cs in big[40:])
    lines += ["", "Остальное без кластеризации: %d коммитов (40 крупных кластеров показаны)." % tail, ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("waves=%d untagged=%d clusters=%d out=%s lines=%d" % (
        len(waves), len(rest), len(clus), out, len(lines)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
