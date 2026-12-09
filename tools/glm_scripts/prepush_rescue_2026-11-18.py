"""Кусок 1 плана jagged-cove-robin: восстановимость до пуша обеих веток.

    python prepush_rescue_2026-11-18.py --dry-run   # только мерки, ни тегов, ни файлов
    python prepush_rescue_2026-11-18.py             # полный прогон

Ничего не пушит и не переписывает истории: создаёт снимки refs, теги-страховки, патчи
удаляемых коммитов, бандлы и отчёт. Коды выхода: 0 — все носители сняты, 1 — есть провал
по одному из шагов (отчёт называет шаг), 2 — проверка не состоялась (нет доступа на запись).
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import shutil
import subprocess
import sys
import tempfile

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
STAMP = "2026-11-18"
PRIMARY = STAND / "artifacts" / f"pre-push-{STAMP}"
FALLBACK = GLM / f"{STAMP}_session" / "pre-push-2026-11-18"
BUNDLE_LIMIT = 5 * 1024**3

REPOS = {
    "engine": {"dir": STAND / "engine", "branch": "main", "remote": "origin/main",
               "tags": ("backup/main-remote-2026-11-18", "backup/main-local-2026-11-18")},
    "llama.cpp": {"dir": STAND / "llama.cpp", "branch": "master", "remote": "origin/master",
                  "tags": ("backup/master-remote-2026-11-18", "backup/master-local-2026-11-18")},
}

REPORT: list[str] = []
FAILS: list[str] = []


def say(line: str) -> None:
    REPORT.append(line)
    print(line, flush=True)


def git(repo: pathlib.Path, *args: str) -> tuple[int, str, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def pick_outdir() -> pathlib.Path:
    for cand in (PRIMARY, FALLBACK):
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            back = probe.read_text(encoding="utf-8")
            probe.unlink()
            if back == "ok":
                say(f"каталог носителей: {cand}")
                return cand
            say(f"каталог {cand}: чтение после записи не совпало")
        except OSError as exc:
            say(f"ОТКАЗ записи в {cand}: {exc.__class__.__name__}: {exc.strerror or exc}")
    return pathlib.Path("")


def snapshot_refs(name: str, repo: pathlib.Path, out: pathlib.Path) -> None:
    for kind, args in (("for-each-ref", ("for-each-ref", "--format=%(refname) %(objectname)")),
                       ("show-ref", ("show-ref",)),
                       ("fsck", ("fsck", "--no-reflogs"))):
        rc, o, e = git(repo, *args)
        body = o if kind != "fsck" else (o + e)
        if kind == "fsck" and rc != 0:
            # Различаем причины: rc=16 из-за производного кэша commit-graph — это не порча
            # объектов. Повтор с выключенным кэшем отвечает на вопрос, что именно сломано.
            rc2, o2, e2 = git(repo, "-c", "core.commitGraph=false", "fsck", "--no-reflogs")
            body += ("\n# повтор без кэша commit-graph: rc=%d\n" % rc2) + o2 + e2
            if rc2 == 0:
                say(f"{name}: fsck rc={rc} — дефект кэша commit-graph, объекты целы "
                    f"(повтор с core.commitGraph=false дал rc=0)")
            else:
                FAILS.append(f"{name}: fsck rc={rc}, и без кэша rc={rc2}")
                say(f"{name}: fsck rc={rc}, без кэша rc={rc2} — находки по объектам")
        path = out / f"{kind}-before-{name}.txt" if kind != "fsck" else out / f"fsck-before-{name}.txt"
        path.write_text(body, encoding="utf-8")
        say(f"{name}: {kind} rc={rc} строк={len(body.splitlines())} -> {path.name}")


def head_state(name: str, repo: pathlib.Path, cfg: dict) -> tuple[str, str]:
    rc, local, _ = git(repo, "rev-parse", "HEAD")
    rc2, remote, _ = git(repo, "rev-parse", cfg["remote"])
    rc3, counts, _ = git(repo, "rev-list", "--left-right", "--count", f"HEAD...{cfg['remote']}")
    ahead, _, behind = (counts.strip().partition("\t"))
    say(f"{name}: HEAD={local.strip()} ({rc}) {cfg['remote']}={remote.strip()} ({rc2}) "
        f"ahead={ahead.strip()} behind={behind.strip()} (rc={rc3})")
    if rc or rc2 or rc3:
        FAILS.append(f"{name}: не сняты головы или ahead/behind")
    return local.strip(), remote.strip()


def make_tag(name: str, repo: pathlib.Path, tag: str, sha: str) -> None:
    if not sha:
        FAILS.append(f"{name}: тег {tag} не создан — нет цели")
        return
    rc, cur, _ = git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    if rc == 0:
        if cur.strip() == sha:
            say(f"{name}: тег {tag} уже есть на {sha[:9]} — оставлен как есть")
            return
        FAILS.append(f"{name}: тег {tag} уже есть на {cur.strip()[:9]} != {sha[:9]} — перезапись не делаю")
        return
    rc, _, err = git(repo, "tag", tag, sha)
    if rc:
        FAILS.append(f"{name}: git tag {tag} rc={rc}: {err.strip()[:120]}")
        say(f"{name}: ОТКАЗ тега {tag}: {err.strip()[:120]}")
    else:
        say(f"{name}: тег-страховка {tag} -> {sha[:9]}")


def patches(name: str, repo: pathlib.Path, out: pathlib.Path, cfg: dict) -> None:
    dest = out / f"{name}-dropped"
    dest.mkdir(parents=True, exist_ok=True)
    rc, out_txt, _ = git(repo, "rev-list", "--no-merges", f"HEAD..{cfg['remote']}")
    nonmerge = [s for s in out_txt.split() if s]
    rc, m_txt, _ = git(repo, "rev-list", "--merges", f"HEAD..{cfg['remote']}")
    merges = [s for s in m_txt.split() if s]
    (out / f"{name}-merge-commits.txt").write_text("\n".join(merges) + "\n", encoding="utf-8")
    say(f"{name}: удаляемых not_merge-коммитов={len(nonmerge)} merge={len(merges)} "
        f"(merge-патчи не снимаются, восстановимы тегами и бандлом)")
    made = 0
    for sha in nonmerge:
        rc, o, e = git(repo, "format-patch", "-1", "--start-number", "1", "-o", str(dest), sha)
        if rc:
            FAILS.append(f"{name}: format-patch {sha[:9]} rc={rc}: {e.strip()[:120]}")
            continue
        made += 1
    files = sorted(p.name for p in dest.glob("*.patch"))
    say(f"{name}: format-patch создал файлов={made} *.patch в каталоге={len(files)}")
    if made != len(nonmerge) or len(files) != len(nonmerge):
        FAILS.append(f"{name}: сверка патчей не сошлась: коммитов {len(nonmerge)}, "
                     f"создано {made}, файлов {len(files)}")
    (out / f"{name}-dropped-commits.txt").write_text("\n".join(nonmerge) + "\n", encoding="utf-8")


def bundle(name: str, repo: pathlib.Path, out: pathlib.Path, cfg: dict) -> None:
    probe = pathlib.Path(tempfile.gettempdir()) / f"prepush-{name}.probe.bundle"
    if probe.exists():
        probe.unlink()
    rc, _, err = git(repo, "bundle", "create", str(probe), "--all")
    size = probe.stat().st_size if probe.exists() else 0
    say(f"{name}: пробный бандл --all rc={rc} байт={size}")
    if rc or size == 0:
        FAILS.append(f"{name}: бандл --all не собран (rc={rc}): {err.strip()[:120]}")
        return
    if size > BUNDLE_LIMIT:
        tag_remote, tag_local = cfg["tags"]
        target = out / f"{name}-two-refs.bundle"
        rc2, _, err2 = git(repo, "bundle", "create", str(target), tag_remote, tag_local)
        say(f"{name}: больше {BUNDLE_LIMIT} Б -> бандл двух refs rc={rc2} "
            f"байт={target.stat().st_size if target.exists() else 0}")
        if rc2:
            FAILS.append(f"{name}: бандл двух refs rc={rc2}: {err2.strip()[:120]}")
            return
    else:
        target = out / f"{name}-all.bundle"
        shutil.move(str(probe), str(target))
    rc3, o3, e3 = git(repo, "bundle", "verify", str(target))
    say(f"{name}: bundle verify rc={rc3} {(o3 + e3).strip().splitlines()[-1] if (o3 + e3).strip() else ''}")
    if rc3:
        FAILS.append(f"{name}: bundle verify rc={rc3}")
    if probe.exists():
        probe.unlink()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="только мерки, без тегов и файлов")
    a = ap.parse_args()
    say(f"префлайт {dt.datetime.now().isoformat(timespec='seconds')} dry_run={a.dry_run}")

    if a.dry_run:
        for name, cfg in REPOS.items():
            if not (cfg["dir"] / ".git").exists():
                FAILS.append(f"{name}: нет {cfg['dir']}/.git")
                say(f"{name}: НЕТ РЕПОЗИТОРИЯ")
                continue
            head_state(name, cfg["dir"], cfg)
        say("ИТОГ dry-run: провалов=" + str(len(FAILS)))
        for f in FAILS:
            say("  ПРОВАЛ: " + f)
        return 1 if FAILS else 0

    out = pick_outdir()
    if not out:
        say("ИТОГ: носители писать некуда — проверка не состоялась")
        return 2

    for name, cfg in REPOS.items():
        repo = cfg["dir"]
        if not (repo / ".git").exists():
            FAILS.append(f"{name}: нет {repo}/.git")
            say(f"{name}: НЕТ РЕПОЗИТОРИЯ")
            continue
        say(f"--- {name} ---")
        snapshot_refs(name, repo, out)
        local, remote = head_state(name, repo, cfg)
        tag_remote, tag_local = cfg["tags"]
        make_tag(name, repo, tag_remote, remote)
        make_tag(name, repo, tag_local, local)
        patches(name, repo, out, cfg)
        bundle(name, repo, out, cfg)

    say("--- итог по каталогу ---")
    total = 0
    for p in sorted(out.rglob("*")):
        if p.is_file():
            total += p.stat().st_size
            say(f"{p.relative_to(out)} {p.stat().st_size} Б")
    say(f"файлов={sum(1 for p in out.rglob('*') if p.is_file())} всего_байт={total}")
    say("ИТОГ: провалов=" + str(len(FAILS)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    (out / "report.txt").write_text("\n".join(REPORT) + "\n", encoding="utf-8")
    print(f"отчёт: {out / 'report.txt'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
