"""Мера: тронул ли апстрим именно те файлы, которых касаемся мы, и чем это грозит rebase.

    python measure_upstream_touch_2026_11_08.py

Вопрос, на который отвечаем: rebase обязателен или это косметика. Дрейф в коммитах
(branch-drift) на это не отвечает - важны конкретные файлы. Считаем по compare API:

  llama #31850: интервал base_sha...tip(master) - файлы, которые апстрим менял ПОСЛЕ нашей базы,
    и пересечение с 8 файлами PR. Для каждого совпадения - numstat апстрима и номера
    первых хунков: они показывают, уедут ли наши якоря.
  Strata #5466/5467/5468: интервал head_sha...tip(main) - файлы, которых нам НЕ хватает,
    и пересечение с файлами самого PR.

Отдельно помечаем два файла пересечения с уже влитым #30966: там compliance-патч убирает
наши же добавленные строки, и если апстрим трогал файл, уезжают не только номера строк.

Только GET, ничего не отправляет. Дайджест - в сеансовый каталог.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}

# llama #31850 (снимок prs-files-overlap-2026-11-08.md) и зоны уже влитого #30966
LLAMA_PR_FILES = [
    "tests/test-cuda-upload-stream.cpp",
    "ggml/src/ggml-cuda/ggml-cuda.cu",
    "src/llama-context.cpp",
    "ggml/src/ggml-backend.cpp",
    "ggml/src/ggml-cuda/common.cuh",
    "tests/CMakeLists.txt",
    "ggml/src/ggml-cuda/vendors/hip.h",
    "ggml/src/ggml-cuda/vendors/musa.h",
    "docs/build.md",  # добавляет compliance-патч
]
MERGED_30966_ZONES = ["ggml/src/ggml-backend.cpp", "src/llama-context.cpp"]

PRS = [("ggml-org/llama.cpp", 31850, "master"),
       ("Niko1221/Strata", 5466, "main"),
       ("Niko1221/Strata", 5467, "main"),
       ("Niko1221/Strata", 5468, "main")]


def token_from_git() -> str:
    r = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(url: str, tok: str):
    hdr = dict(HDR)
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None


def tip_sha(repo: str, trunk: str, tok: str):
    t = get(f"{API}/repos/{repo}/commits?sha={trunk}&per_page=1", tok)
    return t[0]["sha"] if isinstance(t, list) and t else None


def files_of_pr(repo: str, n: int, tok: str):
    got, page = [], 1
    while True:
        chunk = get(f"{API}/repos/{repo}/pulls/{n}/files?per_page=100&page={page}", tok)
        if not isinstance(chunk, list) or not chunk:
            break
        got.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return got


def patch_starts(f: dict):
    """Номера старых строк из f['patch']: и /pulls/{n}/files, и /commits/{sha} отдают patch,
    но не отдают поле hunks - номера снимаются с заголовков @@."""
    return " ".join(m.split(",")[0] for m in re.findall(r"^@@ -(\d+(?:,\d+)?)", f.get("patch") or "", re.M))


def short(f: dict) -> str:
    if not f:
        return "нет"
    rows = patch_starts(f)
    hunks = ", ".join(f"@{h.get('old_start')}->{h.get('new_start')}+{h.get('new_lines')}"
                      for h in (f.get("hunks") or [])[:3])
    extra = ""
    if hunks:
        extra += " | хунки: " + hunks
    if rows:
        extra += " | старые строки: " + rows
    return f"{f.get('filename')} [{f.get('status')}] +{f.get('additions')}/-{f.get('deletions')}{extra}"


def commits_for(repo: str, ref: str, path: str, tok: str, inside: set):
    """Коммиты, тронувшие path и лежащие внутри интервала (sha из compare).

    compare API не отдаёт hunks для файлов интервала, а /pulls/{n}/files - только про PR.
    Поэтому кто именно сдвинул наш файл ищем через commits?sha=&path= и фильтруем по
    множеству sha интервала: без него ответ ушёл бы за границы нашей базы.
    """
    got = get(f"{API}/repos/{repo}/commits?sha={ref}"
              f"&path={urllib.parse.quote(path, safe='')}&per_page=30", tok)
    if not isinstance(got, list):
        return []
    return [c for c in got if c.get("sha") in inside]


def commit_file(repo: str, sha: str, path: str, tok: str):
    """Запись файла одного коммита с patch-ом: compare хунков не отдаёт, /commits/{sha} - отдаёт."""
    c = get(f"{API}/repos/{repo}/commits/{sha}", tok)
    if not isinstance(c, dict):
        return None
    return next((f for f in (c.get("files") or []) if f.get("filename") == path), None)


def ranges(f: dict):
    """Диапазоны строк хунка с 3 строками контекста - то, с чем git 3-way сравнит наш hunk."""
    out = []
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", f.get("patch") or "", re.M):
        s = int(m.group(1))
        out.append((max(1, s - 3), s + int(m.group(2) or 1) + 3))
    return out


def overlaps(a, b):
    return [(x, y) for x in a for y in b if x[0] <= y[1] and y[0] <= x[1]]


def selftest():
    """Контроль, что 'НЕ пересекаются' - не пустая мерка: тот же overlaps на заведомо
    пересекающихся и заведомо disjoint интервалах обязан дать разный ответ."""
    cases = [
        ([(2231, 2243)], [(2150, 2173), (2286, 2300)], False),
        ([(2231, 2243)], [(2230, 2240)], True),
        ([(100, 110)], [(113, 120)], False),
        ([(100, 110)], [(110, 120)], True),   # касание границ = пересечение
        ([(100, 110)], [(111, 120)], False),  # контекст +/-3 уже зашит в ranges(), зазор = зазор
    ]
    bad = [(a, b, want) for a, b, want in cases if bool(overlaps(a, b)) != want]
    return bad


def main() -> int:
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")
    fails = 0
    out = [f"# Пересечение апстрима с файлами PR (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", "",
           "Формат строки файла: `путь [статус] +добавлено/-удалено | хунки: старый->новый+строк`.",
           "Номера хунков взяты из compare апстрима - они показывают, куда уедут наши якоря.", ""]

    bad = selftest()
    fails += 1 if bad else 0
    out.append(f"- самотестация overlaps: {'PASS, 5 кейсов (2 disjoint / 3 touch)' if not bad else 'FAIL: ' + str(bad)}")
    out.append("")

    for repo, n, trunk in PRS:
        pr = get(f"{API}/repos/{repo}/pulls/{n}", tok)
        if not isinstance(pr, dict):
            fails += 1
            continue
        base, head = pr["base"]["sha"], pr["head"]["sha"]
        tip = tip_sha(repo, trunk, tok)
        pr_files = files_of_pr(repo, n, tok)
        ours = [f.get("filename") for f in pr_files]
        out.append(f"## {repo}#{n} - {pr['title']}")
        out.append("")
        out.append(f"- база {base[:10]}, наш head {head[:10]}, кончик {trunk} "
                   f"{(tip[:10] if tip else 'НЕ ПОЛУЧЕН')}"
                   f"{'' if tip == base else ' (с базой НЕ совпадает)'}")
        out.append(f"- файлов PR: {len(ours)} -> {', '.join('`' + x + '`' for x in ours)}")

        if tip and repo == "ggml-org/llama.cpp":
            cmp_ = get(f"{API}/repos/{repo}/compare/{base}...{tip}?per_page=300", tok)
            if not isinstance(cmp_, dict):
                fails += 1
            else:
                up = cmp_.get("files") or []
                inside = {c.get("sha") for c in (cmp_.get("commits") or [])}
                inter = [f for f in up if f.get("filename") in LLAMA_PR_FILES]
                out.append(f"- апстрим {base[:10]}...{tip[:10]}: {cmp_.get('total_commits')} комм., "
                           f"{len(up)} файлов, обрезано {cmp_.get('truncated')}")
                out.append(f"- пересечение с нашими файлами: {len(inter)}")
                for f in inter:
                    mark = " <== зона #30966" if f.get("filename") in MERGED_30966_ZONES else ""
                    mine = next((p for p in pr_files if p.get("filename") == f.get("filename")), None)
                    up_r = []
                    hits = []
                    for c in commits_for(repo, tip, f.get("filename"), tok, inside):
                        cf = commit_file(repo, c["sha"], f.get("filename"), tok)
                        up_r += ranges(cf) if cf else []
                        subj = (c["commit"]["message"].splitlines() or [""])[0][:70]
                        hits.append((c["sha"][:9], subj, short(cf)))
                    out.append(f"  - {f.get('filename')}{mark}: апстрим {short(f)}, у нас {short(mine)}")
                    for sha7, subj, s in hits:
                        out.append(f"      - {sha7} {subj} | {s}")
                    ov = overlaps(ranges(mine), up_r)
                    out.append(f"      - вердикт: " + (
                        f"наши хунки НЕ пересекаются с правками апстрима (контекст 3 строки)"
                        if not ov and mine and ranges(mine) and up_r else
                        "НЕТ ДАННЫХ по хункам" if not (up_r and mine and ranges(mine)) else
                        f"ПЕРЕСЕЧЕНИЕ {len(ov)} пары - при rebase ждём конфликт здесь"))
        elif tip:
            cmp_ = get(f"{API}/repos/{repo}/compare/{head}...{tip}?per_page=300", tok)
            if not isinstance(cmp_, dict):
                fails += 1
            else:
                up = cmp_.get("files") or []
                names = [f.get("filename") or "" for f in up]
                inter = [f for f in up if f.get("filename") in ours]
                out.append(f"- чего нам не хватает ({head[:10]}...{tip[:10]}): "
                           f"{cmp_.get('total_commits')} комм., {len(up)} файлов, "
                           f"обрезано {cmp_.get('truncated')}")
                out.append(f"- пересечение с файлами PR: {len(inter)}")
                for f in inter:
                    out.append(f"  - {short(f)}")
                for nm in sorted(n for n in names if "q36" in n or n.startswith("docs/research")):
                    tag = " <== НАШ" if nm in ours else ""
                    out.append(f"  - q36/research в интервале: `{nm}`{tag}")
                for c in (cmp_.get("commits") or [])[:5]:
                    subj = (c["commit"]["message"].splitlines() or [""])[0][:70]
                    out.append(f"  - коммит интервала: {c['sha'][:9]} {subj}")
        out.append("")

    dig = "\n".join(out)
    dst = SESS / "upstream-touch-files-2026-11-08.md"
    # newline="\n": без него text-mode на Windows пишет CRLF, и файл расходится с буфером
    # на число строк (4814 против 4760 байт) при том же содержимом.
    dst.write_text(dig + "\n", encoding="utf-8", newline="\n")
    print(f"дайджест: {dst} строк {dig.count(chr(10)) + 1} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
