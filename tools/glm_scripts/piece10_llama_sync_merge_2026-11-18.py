"""Кусок 2 для llama.cpp: синк-мерж origin/master plumbing'ом и FF-пуш без касания рабочего дерева.

Замер 18.11: локальная голова 49a5e3c3d (ahead 3), origin/master уехал на 393a233fa (behind 7),
и force-with-lease убрал бы 2 031 чужую строку. Поэтому перезапись запрещена собственной меркой,
а правильный путь - мерж: origin/master становится родителем, пуш делается fast-forward'ом.

Рабочее дерево не сдвигается: коммит собирается commit-tree'ом и пушится новым хешем
(`git push origin <sha>:master`), а refs/heads/master остаётся на 49a5e3c3d до окна сборки -
в этом же дереве соседний диалог собирает llama-ногу, и переезд файлов под ней меняет вход сборки.

Гейт покрытия (главное, что проверяется до записи): дерево мержа обязано сохранять обе стороны
побайтово -
  diff HEAD..tree  == diff HEAD...origin/master  (мерж приносит ровно входящее, ничего своего не теряет)
  diff origin/master..tree == diff origin/master...HEAD (мерж сохраняет ровно моё)
Пустой результат меры ("0 проверено") не считается зелёным (память 03.11: зелёный снимок при
пустом утверждении).

Режимы: --check (по умолчанию), --push (нужен --msg с готовым телом), --verify (приёмка после пуша).

Коды выхода: 0 - мера зелёная (и запись состоялась в --push); 2 - расхождение покрытия;
3 - мерж не чисто; 4 - пуш не состоялся; 5 - приёмка не сошлась.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import urllib.request

REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama.cpp")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
ART = GLM / "2026-11-18_session"
TREE_FILE = ART / "piece10-llama-merge-tree.txt"
SLUG = "bahooo22/llama.cpp"
MY_FILES = ("LOCAL.ru.md", "LOCAL.en.md")


def git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def numstat(*args: str) -> tuple[int, int, int, list[str]]:
    rc, out = git("diff", "--numstat", *args)
    if rc:
        return (-1, -1, 0, [f"git diff rc={rc}: {out[:160]}"])
    adds = dels = 0
    paths = []
    for line in out.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        paths.append(cols[-1])
        if cols[0] != "-":
            adds += int(cols[0])
        if cols[1] != "-":
            dels += int(cols[1])
    return (adds, dels, len(paths), paths)


def merge_tree() -> str | None:
    rc, out = git("merge-tree", "--write-tree", "HEAD", "origin/master")
    if rc:
        print(f"  мерж НЕ линяется: rc={rc}")
        for line in out.splitlines()[:20]:
            print("    " + line)
        return None
    return out.splitlines()[0].strip()


def blob_of(ref: str, path: str) -> str | None:
    rc, out = git("rev-parse", f"{ref}:{path}")
    return out if rc == 0 else None


def check() -> int:
    print("== синк-мерж llama.cpp: покрытие обеих сторон (побайтово по путям) ==")
    _rc, head = git("rev-parse", "HEAD")
    _rc, remote = git("rev-parse", "origin/master")
    rc_base, base = git("merge-base", "HEAD", "origin/master")
    rc_in, cnt_in = git("rev-list", "--count", "HEAD..origin/master")
    rc_mine, cnt_mine = git("rev-list", "--count", "origin/master..HEAD")
    print(f"  HEAD={head[:10]} origin/master={remote[:10]} merge-base={base[:10]} (rc {rc_base})")
    print(f"  входящих коммитов: {cnt_in}, моих: {cnt_mine} (rc {rc_in}/{rc_mine})")
    tree = merge_tree()
    if not tree:
        return 3
    print(f"  дерево мержа: {tree}")
    TREE_FILE.write_text(tree + "\n", encoding="utf-8")
    if not base:
        print("  ПРОВАЛ МЕРЫ: merge-base не вычислен - стороны сравнить нечем")
        return 2
    rc_m, out_m = git("diff", "--name-only", base, "HEAD")
    rc_i, out_i = git("diff", "--name-only", base, "origin/master")
    my_paths = [p for p in out_m.splitlines() if p.strip()]
    in_paths = [p for p in out_i.splitlines() if p.strip()]
    if rc_m or rc_i or not my_paths or not in_paths:
        print(f"  ПРОВАЛ МЕРЫ: путей сторон {len(my_paths)}/{len(in_paths)} (rc {rc_m}/{rc_i}) - "
              f"покрытие не доказано, вердикт не выносится")
        return 2
    in_set = set(in_paths)
    overlap = [p for p in my_paths if p in in_set]
    print(f"  путей с моей стороны: {len(my_paths)}, входящих: {len(in_paths)}, "
          f"пересечение: {len(overlap)} {overlap[:6]}")
    rc = 0
    lost_mine = [p for p in my_paths if p not in in_set
                 and blob_of(tree, p) != blob_of("HEAD", p)]
    lost_in = [p for p in in_paths if p not in set(my_paths)
               and blob_of(tree, p) != blob_of("origin/master", p)]
    n_mine = len(my_paths) - len(overlap)
    n_in = len(in_paths) - len(overlap)
    print(f"  моих путей сохранено побайтово: {n_mine - len(lost_mine)} из {n_mine}, "
          f"потеряно {len(lost_mine)} {lost_mine[:6]}")
    print(f"  входящих путей сохранено побайтово: {n_in - len(lost_in)} из {n_in}, "
          f"потеряно {len(lost_in)} {lost_in[:6]}")
    if lost_mine or lost_in:
        rc = 2
    for p in overlap:
        b_tree, b_head, b_rem = blob_of(tree, p), blob_of("HEAD", p), blob_of("origin/master", p)
        same = " | ".join(str(x)[:10] if x else "НЕТ" for x in (b_tree, b_head, b_rem))
        if b_head == b_rem:
            print(f"  пересечение {p}: стороны одинаковы ({same})")
        else:
            print(f"  пересечение {p}: мерж {same} - авто-мерж разной стороны, требует чтения глазам")
    a_add, a_del, a_n, _ = numstat("HEAD", tree)
    e_add, e_del, e_n, _ = numstat("origin/master", tree)
    print(f"  дерево против HEAD: +{a_add}/-{a_del} по {a_n} путям - это входящее")
    print(f"  дерево против origin/master: +{e_add}/-{e_del} по {e_n} путям - это моё")
    for name in MY_FILES:
        h, t = blob_of("HEAD", name), blob_of(tree, name)
        ok = h is not None and h == t
        print(f"  мой файл {name}: blob HEAD={str(h)[:10]} дерева={str(t)[:10]} - "
              f"{'сохранён побайтово' if ok else 'ТЕРЯЕТСЯ'}")
        if not ok:
            rc = 2
    print("  ИТОГ гейта: " + ("покрытие полное, мерж легален" if rc == 0 else f"rc={rc}"))
    json.dump({"head": head, "remote": remote, "merge_base": base, "tree": tree,
               "incoming_commits": cnt_in, "my_commits": cnt_mine,
               "my_paths": len(my_paths), "incoming_paths": len(in_paths),
               "overlap": overlap, "lost_mine": lost_mine, "lost_incoming": lost_in,
               "tree_vs_head": [a_add, a_del, a_n], "tree_vs_remote": [e_add, e_del, e_n],
               "verdict": rc},
              (ART / "piece10-llama-merge-gate.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return rc


def blob_sha(content: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def raw_fetch(path: str, ref: str) -> bytes | None:
    url = f"https://raw.githubusercontent.com/{SLUG}/{ref}/{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "strata-sync-merge-acceptance"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.read()
    except Exception as exc:  # noqa: BLE001
        print(f"    raw fetch {path}: {type(exc).__name__} {exc}")
        return None


def do_push(msg_path: pathlib.Path) -> int:
    rc = check()
    if rc:
        print("\nПРОВАЛ: гейт покрытия не пройден - записи и пуша не было")
        return rc
    tree = TREE_FILE.read_text(encoding="utf-8").strip()
    _rc, head = git("rev-parse", "HEAD")
    _rc, remote = git("rev-parse", "origin/master")
    fresh = git("ls-remote", "origin", "refs/heads/master")[1].split()[0]
    if fresh != remote:
        print(f"\nПРОВАЛ: origin/master сдвинулся ({remote[:10]} -> {fresh[:10]}) - переснять мерж")
        return 2
    (ART / "piece10-refs-before.txt").write_text(
        git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads",
            "refs/remotes/origin")[1] + "\n", encoding="utf-8")
    new = git("commit-tree", tree, "-p", head, "-p", remote, "-F", str(msg_path))[1].strip()
    if len(new) != 40:
        print(f"\nПРОВАЛ: commit-tree не дал хеш: {new[:120]}")
        return 4
    print(f"\n  коммит мержа собран: {new} (родители {head[:9]} + {remote[:9]})")
    rc3, out3 = git("push", "origin", f"{new}:refs/heads/master")
    print(f"  push rc={rc3}")
    for line in out3.splitlines()[-10:]:
        print("    " + line)
    if rc3:
        return 4
    rc4, out4 = git("fetch", "origin", "master:refs/remotes/origin/master")
    print(f"  fetch refs/remotes/origin/master rc={rc4}: {out4.splitlines()[-1] if out4 else ''}")
    _rc5, still = git("rev-parse", "--abbrev-ref", "HEAD")
    _rc6, head_after = git("rev-parse", "HEAD")
    print(f"  рабочее дерево не сдвинуто: HEAD по-прежнему {head_after[:10]} ({still})")
    (ART / "piece10-llama-merge-commit.txt").write_text(
        f"commit {new}\ntree {tree}\nparent1 {head}\nparent2 {remote}\n", encoding="utf-8")
    return 0


def parents_of(new: str) -> tuple[str, str]:
    rc, out = git("rev-list", "--parents", "-1", new)
    if rc:
        print(f"  ПРОВАЛ: git rev-list --parents rc={rc}: {out[:160]}")
        return "", ""
    cols = out.split()
    if len(cols) < 3:
        print(f"  ПРОВАЛ: у {new[:10]} нет двух родителей: {out[:160]}")
        return "", ""
    return cols[1], cols[2]


def sample_paths(p1: str, p2: str) -> tuple[list[str], list[str]]:
    """Пути обеих сторон от базы мержа, списком (без трёхточечных диапазонов).

    Трёхточечная запись здесь недопустима: numstat() разбирает вывод по колонкам, а git трактует
    лишнюю "..." как pathspec и печатает ошибку - приёмка бы молча сверяла текст ошибки вместо путей.
    """
    rc_b, base = git("merge-base", p1, p2)
    if rc_b or not base.strip():
        print(f"  ПРОВАЛ: merge-base родителей {p1[:10]} {p2[:10]} не вычислен (rc={rc_b})")
        return [], []
    mine, theirs = [], []
    for ref, acc in ((p1, mine), (p2, theirs)):
        rc, out = git("diff", "--name-only", base, ref)
        if rc:
            print(f"  ПРОВАЛ: git diff --name-only {base[:10]} {ref[:10]} rc={rc}: {out[:160]}")
            return [], []
        acc.extend(p for p in out.splitlines() if p.strip())
    print(f"  база мержа {base[:10]}: путей со стороны {p1[:10]} - {len(mine)}, "
          f"со стороны {p2[:10]} - {len(theirs)}")
    return mine, theirs


def verify(carrier: pathlib.Path | None = None) -> int:
    print("== приёмка после пуша ==")
    new = ""
    rec = {}
    f = carrier or (ART / "piece10-llama-merge-commit.txt")
    if f.is_file():
        for line in f.read_text(encoding="utf-8").splitlines():
            if len(line.split()) == 2:
                rec[line.split()[0]] = line.split()[1]
        new = rec.get("commit", "")
    if not new:
        print(f"  ПРОВАЛ: носителя коммита мержа нет ({f}) - сверять нечем")
        return 5
    out = git("ls-remote", "origin", "refs/heads/master")[1]
    remote_now = out.split()[0] if out else ""
    print(f"  origin/master = {remote_now or 'НЕТ ОТВЕТА'}")
    print(f"  ожидаемый коммит мержа = {new}")
    rc = 0
    if remote_now != new:
        print("  ПРОВАЛ: голова origin/master не равна коммиту мержа")
        rc = 5
    _rc, head = git("rev-parse", "HEAD")
    is_child = git("merge-base", "--is-ancestor", head, remote_now)[0]
    print(f"  моя голова {head[:10]} является предком новой: {is_child == 0} (пуш был FF)")
    if is_child:
        rc = 5
    _rc, tree_now = git("rev-parse", f"{new}^{{tree}}")
    print(f"  дерево записанного коммита: {tree_now[:10]} - "
          f"{'совпало с деревом мержа' if tree_now == rec.get('tree') else 'РАСХОЖДЕНИЕ с носителем'}")
    if tree_now != rec.get("tree"):
        rc = 5
    mine, theirs = sample_paths(*parents_of(new))
    if not mine or not theirs:
        print("  ПРОВАЛ: пути сторон не сняты - приёмка не состоялась")
        return 5
    paths = list(dict.fromkeys(mine + theirs))
    n_mine = 0
    n_theirs = 0
    for p in paths:
        content = raw_fetch(p, new)
        side = "моё" if p in set(mine) else "входящее"
        n_mine += 1 if p in set(mine) else 0
        n_theirs += 0 if p in set(mine) else 1
        if content is None:
            print(f"  ПРОВАЛ: {p} по {side}-стороне не получен с raw - приёмка не состоялась")
            rc = 5
            continue
        want = blob_of(new, p)
        got = blob_sha(content)
        ok = want == got
        print(f"  {'OK ' if ok else 'РАСХОЖДЕНИЕ'} {p} [{side}] blob={str(want)[:10]} "
              f"raw={got[:10]} {len(content)} Б")
        if not ok:
            rc = 5
    print(f"  сверено путей побайтово: {len(paths)} (моих {n_mine}, входящих {n_theirs})")
    print("  ИТОГ приёмки: " + ("сошлось" if rc == 0 else f"rc={rc}"))
    return rc


def sabotage_verify() -> int:
    """Саботаж-контроль приёмки: тот же код против заведомо неверного хеша обязан дать rc=5.

    Без этого «сошлось» могло бы означать «сравнивать было нечего»: проверка сверяет голову,
    поэтому подмена ожиданием (parent2 вместо коммита мержа) - минимальный красный вход.
    """
    real = ART / "piece10-llama-merge-commit.txt"
    if not real.is_file():
        print(f"ПРОВАЛ КОНТРОЛЯ: нет настоящего носителя {real} - подменять нечего")
        return 1
    rec = {}
    for line in real.read_text(encoding="utf-8").splitlines():
        if len(line.split()) == 2:
            rec[line.split()[0]] = line.split()[1]
    if "commit" not in rec or "parent2" not in rec:
        print("ПРОВАЛ КОНТРОЛЯ: в носителе нет строк commit/parent2")
        return 1
    fake = ART / "piece10-llama-merge-commit.SABOTAGE.txt"
    fake.write_text(f"commit {rec['parent2']}\ntree {rec.get('tree', '')}\n"
                    f"parent1 {rec.get('parent1', '')}\nparent2 {rec['parent2']}\n", encoding="utf-8")
    print(f"== саботаж приёмки: ожидаемый коммит подменён на {rec['parent2'][:10]} (это parent2) ==")
    rc = verify(fake)
    fake.unlink()
    if rc == 5:
        print("  контроль пройден: неверное ожидание приёмка ловит (rc=5)")
        return 0
    print(f"  ПРОВАЛ КОНТРОЛЯ: приёмка выдала rc={rc} на заведомо неверном хеше - доверять «сошлось» нельзя")
    return 1


def selftest() -> int:
    """Саботаж-контроль гейта: на дереве «только моя сторона» потеря входящих путей обязана быть найдена.

    Иначе «покрытие полное» могло бы означать просто «мера ничего не сравнила» (память 03.11).
    """
    _rc, base = git("merge-base", "HEAD", "origin/master")
    _rc, fake_tree = git("rev-parse", "HEAD^{tree}")
    my_paths = [p for p in git("diff", "--name-only", base, "HEAD")[1].splitlines() if p.strip()]
    in_paths = [p for p in git("diff", "--name-only", base, "origin/master")[1].splitlines()
                if p.strip()]
    in_set, my_set = set(in_paths), set(my_paths)
    lost_in = [p for p in in_paths if p not in my_set and blob_of(fake_tree, p)
               != blob_of("origin/master", p)]
    lost_mine = [p for p in my_paths if p not in in_set and blob_of(fake_tree, p)
                 != blob_of("HEAD", p)]
    print(f"== саботаж-контроль гейта: подставное дерево {fake_tree[:10]} (это дерево HEAD) ==")
    print(f"  входящих путей {len(in_paths)}, потеряно найдено: {len(lost_in)}; "
          f"моих потеряно: {len(lost_mine)}")
    print(f"  пример потерянного: {lost_in[0] if lost_in else 'НЕТ'}")
    if len(lost_in) >= 1 and len(lost_mine) == 0:
        print("  контроль пройден: потеря входящей стороны ловится, моя сторона на своём дереве чиста")
        return 0
    print("  ПРОВАЛ КОНТРОЛЯ: гейт не различает потерянное и не потерянное - доверять вердикту нельзя")
    return 1


def groups() -> int:
    """Числа для тела мерж-коммита: по коммитам входящей стороны и по верхним каталогам дельты.

    Тело коммита обязано цитировать цифры из git, а не из памяти (правило ритуала), поэтому
    группировка живёт в этой же мере, а не пересчитывается руками.
    """
    _rc, base = git("merge-base", "HEAD", "origin/master")
    _rc, remote = git("rev-parse", "origin/master")
    print(f"== числа входящей стороны (база {base[:10]} -> {remote[:10]}) ==")
    rc, out = git("log", "--format=%h %s", "--no-merges", f"{base}..{remote}")
    if rc:
        print(f"  git log rc={rc}: {out[:160]}")
        return 2
    for line in out.splitlines():
        sha = line.split()[0]
        rc2, num = git("show", "--numstat", "--format=", sha)
        paths = [l for l in num.splitlines() if l.strip()]
        adds = sum(int(l.split("\t")[0]) for l in paths if l.split("\t")[0] != "-")
        dels = sum(int(l.split("\t")[1]) for l in paths if l.split("\t")[1] != "-")
        print(f"  {sha}: путей {len(paths)}, +{adds}/-{dels} | {line.split(' ', 1)[1]}")
    print("\n  по верхним каталогам всей входящей дельты:")
    rc3, num = git("diff", "--numstat", base, remote)
    by: dict[str, list[int]] = {}
    for line in num.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        top = cols[-1].split("/")[0]
        rec = by.setdefault(top, [0, 0, 0])
        rec[0] += 0 if cols[0] == "-" else int(cols[0])
        rec[1] += 0 if cols[1] == "-" else int(cols[1])
        rec[2] += 1
    for top in sorted(by, key=lambda k: -by[k][0]):
        a, d, n = by[top]
        print(f"    {top}: путей {n}, +{a}/-{d}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--groups", action="store_true", help="числа для тела мерж-коммита")
    ap.add_argument("--selftest", action="store_true", help="саботаж-контроль гейта покрытия")
    ap.add_argument("--sabotage", action="store_true", help="саботаж-контроль приёмки (ожидаемый хеш подменён)")
    ap.add_argument("--msg", help="файл с телом коммита мержа (обязателен для --push)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.sabotage:
        return sabotage_verify()
    if a.groups:
        return groups()
    if a.push:
        if not a.msg or not pathlib.Path(a.msg).is_file():
            print("для --push нужен --msg с существующим файлом тела")
            return 2
        return do_push(pathlib.Path(a.msg))
    if a.verify:
        return verify()
    return check()


if __name__ == "__main__":
    sys.exit(main())
