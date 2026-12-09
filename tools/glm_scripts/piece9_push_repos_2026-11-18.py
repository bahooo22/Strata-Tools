"""Кусок 2 до конца: пуш engine (fast-forward) и llama.cpp (force-with-lease) с гейтом покрытия.

Слово пользователя 18.11: «если с репозиториями всё готово, то делай пуш». Поэтому:
- сначала --measure: что реально разошлось, есть ли страховки куска 1, достаточен ли FF;
- force-with-lease для llama.cpp только если гейт покрытия зелёный: каждый добавляемый в
  origin/master текст, которого нет в HEAD, ловится и останавливает пуш (память: перезапись
  без доказанного покрытия - это потеря строк);;
- ожидаемое значение lease берётся из свежего ls-remote в том же прогоне, а не из памяти;
- --verify: приёмка после пуша - ls-remote против локальных голов и побайтовая сверка
  blob <-> raw.githubusercontent (публичные форки, токен не используется и не печатается).

Коды выхода: 0 - режим выполнен; 2 - расхождение с ожиданием плана; 3 - гейт покрытия не пройден;
4 - пуш не состоялся (rc git != 0); 5 - приёмка не сошлась.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import urllib.request

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
REPOS = {
    "engine": (STAND / "engine", "main", "bahooo22/Strata"),
    "llama": (STAND / "llama.cpp", "master", "bahooo22/llama.cpp"),
}
PREPUSH = STAND / "artifacts" / "pre-push-2026-11-18"
# Страховки куска 1: без них перезапись истории не обратима, и пуш не разрешён.
BACKUP_TAGS = {
    "engine": ["backup/main-remote-2026-11-18", "backup/main-local-2026-11-18"],
    "llama": ["backup/master-remote-2026-11-18", "backup/master-local-2026-11-18"],
}


def git(repo: pathlib.Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def ls_remote_head(repo: pathlib.Path, branch: str) -> str | None:
    rc, out = git(repo, "ls-remote", "origin", f"refs/heads/{branch}")
    if rc or not out.strip():
        return None
    return out.split()[0]


def counts(repo: pathlib.Path, branch: str) -> tuple[int, int]:
    rc, out = git(repo, "rev-list", "--left-right", "--count", f"HEAD...origin/{branch}")
    if rc:
        return (-1, -1)
    a, b = out.split()
    return int(a), int(b)


def blob_sha(content: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def raw_fetch(slug: str, branch: str, path: str) -> bytes | None:
    url = f"https://raw.githubusercontent.com/{slug}/{branch}/{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "strata-push-acceptance"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except Exception as exc:  # noqa: BLE001  (приёмка обязана назвать причину, а не молчать)
        print(f"    raw fetch {path}: {type(exc).__name__} {exc}")
        return None


def dropped_content(repo: pathlib.Path, branch: str) -> tuple[int, int, int]:
    """Что реально потеряет перезапись: строки, которые есть в origin/<branch> и отсутствуют в HEAD.

    Это и есть главный гейт force-with-lease, а не patch-id: потеря измеряется diff'ом HEAD ->
    origin/<branch>, где первая колонка numstat - добавленные СТОРОНА origin строки. Нуль означает,
    что перезапись не убирает ни одной строки чужой работы.
    """
    rc, out = git(repo, "diff", "--numstat", "HEAD", f"origin/{branch}")
    if rc:
        return (-1, -1, 0)
    adds = dels = paths = 0
    for line in out.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        paths += 1
        if cols[0] != "-":
            adds += int(cols[0])
        if cols[1] != "-":
            dels += int(cols[1])
    return (adds, dels, paths)


def coverage_gate(repo: pathlib.Path, branch: str) -> tuple[int, int, list[str]]:
    """Каждый «+»-коммит origin/<branch>, отсутствующий в HEAD по patch-id: добавлены ли его строки в HEAD.

    Возвращает (число проверенных коммитов, число пропусков, список пропущенных строк-образцов).
    """
    rc, out = git(repo, "cherry", "-v", "HEAD", f"origin/{branch}")
    if rc:
        return (-1, -1, [f"git cherry rc={rc}: {out[:200]}"])
    plus = [line.split()[-1] for line in out.splitlines() if line.startswith("+ ")]
    checked = 0
    misses = []
    for sha in plus:
        rc2, parents = git(repo, "rev-parse", f"{sha}^@")
        if rc2:
            continue
        if len(parents.split()) > 1:
            continue  # мержи: патч у них пустой, покрытие доказывают их родители
        rc3, diff = git(repo, "show", "-U0", "--format=", sha)
        if rc3:
            misses.append(f"{sha}: show rc={rc3}")
            continue
        cur_file = None
        for line in diff.splitlines():
            if line.startswith("+++ b/"):
                cur_file = line[6:].strip()
                if cur_file == "/dev/null":
                    cur_file = None
                continue
            if not line.startswith("+") or cur_file is None:
                continue
            text = line[1:]
            if len(text) <= 25:
                continue
            checked += 1
            rc4, _ = git(repo, "grep", "-q", "-F", text, "HEAD", "--", cur_file)
            if rc4 != 0:
                misses.append(f"{sha[:9]} {cur_file}: {text[:70]}")
    return (checked, len(misses), misses[:20])


def measure() -> int:
    rc_all = 0
    print("== состояние репозиториев (свежий ls-remote, не память) ==")
    print(f"  носитель куска 1: {PREPUSH} существует={PREPUSH.is_dir()}")
    if PREPUSH.is_dir():
        files = [p for p in PREPUSH.rglob("*") if p.is_file()]
        print(f"    файлов {len(files)}, байтов {sum(p.stat().st_size for p in files)}")
    for name, (repo, branch, slug) in REPOS.items():
        print(f"\n  [{name}] {repo}")
        rc, head = git(repo, "log", "-1", "--format=%h %p %s")
        print(f"    HEAD: {head}")
        ahead, behind = counts(repo, branch)
        remote = ls_remote_head(repo, branch)
        local = git(repo, "rev-parse", "HEAD")[1]
        print(f"    ahead={ahead} behind={behind}; локальная голова {local[:10]}, "
              f"origin/{branch} = {(remote or 'НЕТ')[:10]}")
        rc2, sb = git(repo, "status", "-sb")
        print(f"    status: {(sb.splitlines() or ['(пусто)'])[0]}")
        dirty = [x for x in sb.splitlines()[1:] if x.strip()]
        print(f"    грязных записей: {len(dirty)}")
        if dirty:
            rc_all = 2
        tags = []
        for t in BACKUP_TAGS[name]:
            ok = git(repo, "rev-parse", "-q", "--verify", f"refs/tags/{t}")[0] == 0
            tags.append(f"{t}={'есть' if ok else 'НЕТ'}")
            if not ok:
                rc_all = 2
        print(f"    страховки: {' '.join(tags)}")
        if behind:
            checked, misses, samples = coverage_gate(repo, branch)
            lost, changed, lpaths = dropped_content(repo, branch)
            print(f"    гейт покрытия (patch-id по строкам): проверено строк {checked}, "
                  f"пропусков {misses}")
            for s in samples:
                print(f"      {s}")
            print(f"    потеря при перезаписи: строк {lost} (удалено {changed}) по {lpaths} путям")
            if misses:
                rc_all = 3
            # Пустая проверка - не зелёная: 0 проверенных строк при nonzero behind = «не состоялось».
            if checked == 0:
                print("    ПРОВАЛ МЕРЫ: ни одна строка не проверена - зелёный вердикт не выносится")
                rc_all = 3
            if lost:
                print(f"    ОТКАЗ: force-with-lease убрал бы {lost} строк чужой работы - "
                      f"сначала синк-мерж origin/{branch}, затем обычный FF-пуш")
                rc_all = 3
        rc3, diffstat = git(repo, "diff", "--numstat", f"origin/{branch}..HEAD")
        paths = [l.split("\t")[-1] for l in diffstat.splitlines() if l.strip()]
        dels = sum(int(l.split("\t")[1]) for l in diffstat.splitlines() if l.strip())
        adds = sum(int(l.split("\t")[0]) for l in diffstat.splitlines()
                   if l.strip() and l.split("\t")[0] != "-")
        print(f"    diff origin/{branch}..HEAD: путей {len(paths)}, +{adds}/-{dels}")
        print(f"    slug для приёмки: {slug}")
    print("\nИТОГ мерки: " + ("готово к пушу" if rc_all == 0 else f"rc={rc_all}"))
    return rc_all


def do_push(repos: list[str]) -> int:
    rc = measure()
    if rc == 3:
        print("\nгейт не пройден по крайней мере одному репозиторию; пушается только то, "
              "у чего потеря при перезаписи равна нулю")
    if rc == 2:
        print("\nПРОВАЛ: состояние не соответствует плану (грязное дерево или нет страховок) - пуш не выполняется")
        return 2
    for name, (repo, branch, _slug) in REPOS.items():
        if name not in repos:
            print(f"\n  [{name}] пропущен по --repos")
            continue
        ahead, behind = counts(repo, branch)
        lost, _changed, _p = dropped_content(repo, branch)
        if behind and lost:
            print(f"\n  [{name}] ПРОВАЛ ГЕЙТА: behind={behind} и потеря {lost} строк - "
                  f"force-with-lease не выполняется")
            rc = 3
            continue
        remote_now = ls_remote_head(repo, branch)
        local = git(repo, "rev-parse", "HEAD")[1]
        if remote_now == local:
            print(f"\n  [{name}] уже на месте ({local[:10]}) - пуша не было (no-op)")
            continue
        args = ["push", "origin", f"{branch}:{branch}"]
        if behind:
            if not remote_now:
                print(f"\n  [{name}] ПРОВАЛ: ls-remote не ответил - lease взять нечем")
                return 2
            args = ["push", f"--force-with-lease=refs/heads/{branch}:{remote_now}",
                    "origin", f"{branch}:{branch}"]
        print(f"\n  [{name}] ahead={ahead} behind={behind} потеря={lost} lease={(remote_now or '')[:10]}")
        print("    команда: git " + " ".join(args))
        rc2, out2 = git(repo, *args)
        print(f"    rc={rc2}")
        for line in out2.splitlines()[-12:]:
            print("      " + line)
        if rc2:
            return 4
    return rc


def verify() -> int:
    print("== приёмка после пуша ==")
    rc_all = 0
    for name, (repo, branch, slug) in REPOS.items():
        remote = ls_remote_head(repo, branch)
        local = git(repo, "rev-parse", "HEAD")[1]
        same = remote == local
        print(f"\n  [{name}] origin/{branch}={remote} локально={local} - {'совпало' if same else 'РАСХОЖДЕНИЕ'}")
        if not same:
            rc_all = 5
        rc, diffstat = git(repo, "diff", "--numstat", f"origin/{branch}..HEAD")
        paths = [l.split("\t")[-1] for l in diffstat.splitlines() if l.strip()]
        # Сверяем побайтово те пути, которыми головы различаются; если различий нет - первые 4 пути HEAD.
        if not paths:
            rc2, listing = git(repo, "show", "--name-only", "--format=", "HEAD")
            paths = [p for p in listing.splitlines() if p.strip()][:4]
        for path in paths[:12]:
            rc3, blob = git(repo, "rev-parse", f"HEAD:{path}")
            content = raw_fetch(slug, branch, path)
            if content is None:
                rc_all = 5 if rc_all == 0 else rc_all
                continue
            got = blob_sha(content)
            ok = blob and got == blob
            print(f"    {'OK ' if ok else 'РАСХОЖДЕНИЕ'} {path} blob={blob[:10]} raw={got[:10]} "
                  f"{len(content)} Б")
            if not ok:
                rc_all = 5
    print("\nИТОГ приёмки: " + ("сошлось" if rc_all == 0 else f"rc={rc_all}"))
    return rc_all


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--repos", default="engine,llama", help="список через запятую: engine, llama")
    a = ap.parse_args()
    repos = [x.strip() for x in a.repos.split(",") if x.strip()]
    bad = [x for x in repos if x not in REPOS]
    if bad:
        print(f"неизвестные репозитории в --repos: {bad}")
        return 2
    if a.push:
        return do_push(repos)
    if a.verify:
        return verify()
    return measure()


if __name__ == "__main__":
    sys.exit(main())
