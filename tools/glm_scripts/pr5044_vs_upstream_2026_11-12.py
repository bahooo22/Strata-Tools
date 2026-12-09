"""Сверка PR Strata #5044 с апстрим-коммитом b3c63386 по коду (только git, ничего не пишет на GitHub).

    python pr5044_vs_upstream_2026_11-12.py

Зачем: в артефакте 12.11 строка про #5044 опиралась на неверный head-объект (взяли `e74ccf1e70…`
из REST, а это вершина PR #5466). Здесь меряем настоящим head PR #5044 (`0c4ba485…`, ref
`upstream-patches`) против апстрим-коммита `b3c63386`:

  1) numstat полного диффа PR (база...head, три точки = merge-base);
  2) numstat апстрим-коммита;
  3) пофайловый patch-id --stable для пересечения файлов — это и есть «их коммит = наш дифф?»;
  4)Coverage по маркерам: каждая +/- строка PR ищется дословно в дереве апстрима
     (`git grep -F -c` по ref апстрима), чтобы назвать число реально влитых строк.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
PR_HEAD = "0c4ba485cf1ce13c4bce6c3e905958836bafe0b1"
PR_BASE = "ffa80d73"
UP_COMMIT = "b3c63386"
UP_MAIN = "upstream/main"


def git(*args: str) -> tuple[int, str]:
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def numstat2(spec: str) -> dict[str, tuple[int, int]]:
    rc, out = git("diff", "--numstat", spec)
    if rc != 0:
        print(f"numstat({spec}) rc={rc}: {out.strip()[:200]}")
        return {}
    res: dict[str, tuple[int, int]] = {}
    for line in out.splitlines():
        f = line.split("\t")
        if len(f) != 3:
            continue
        add, dele, path = f
        res[path] = (0 if add == "-" else int(add), 0 if dele == "-" else int(dele))
    return res


def patch_ids(spec: str) -> dict[str, str]:
    """patch-id пофайлово: для каждого файла диффа считаем стабильный patch-id его хунка."""
    rc, out = git("diff", spec)
    if rc != 0:
        return {}
    res: dict[str, str] = {}
    cur_path = None
    buf: list[str] = []
    for line in out.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if cur_path and buf:
                res[cur_path] = pid("".join(buf))
            parts = line.split(" b/")
            cur_path = parts[-1].strip() if len(parts) > 1 else None
            buf = []
        if cur_path is not None:
            buf.append(line)
    if cur_path and buf:
        res[cur_path] = pid("".join(buf))
    return res


def pid(diff_text: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), "patch-id", "--stable"],
                       input=diff_text, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    return (r.stdout or "").split()[0] if r.stdout.strip() else ""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"PR #5044: head={PR_HEAD[:10]} base={PR_BASE} | апстрим-коммит={UP_COMMIT}")
    rc, out = git("log", "-1", "--format=%h %an %ad %s", "--date=short", PR_HEAD)
    print(f"head коммит: {out.strip()}")
    rc, out = git("log", "-1", "--format=%h %an %ad %s", "--date=short", UP_COMMIT)
    print(f"их коммит:   {out.strip()}")

    pr = numstat2(f"{PR_BASE}...{PR_HEAD}")
    up = numstat2(f"{UP_COMMIT}^..{UP_COMMIT}")
    print(f"\n1) numstat диффа PR ({len(pr)} файлов): " +
          ", ".join(f"{k} +{v[0]}/-{v[1]}" for k, v in sorted(pr.items())))
    print(f"   сумма +{sum(v[0] for v in pr.values())} / -{sum(v[1] for v in pr.values())}")
    print(f"2) numstat их коммита ({len(up)} файлов): " +
          ", ".join(f"{k} +{v[0]}/-{v[1]}" for k, v in sorted(up.items())))
    print(f"   сумма +{sum(v[0] for v in up.values())} / -{sum(v[1] for v in up.values())}")

    common = sorted(set(pr) & set(up))
    print(f"\n3) общие файлы ({len(common)}): {common}")
    prp, upp = patch_ids(f"{PR_BASE}...{PR_HEAD}"), patch_ids(f"{UP_COMMIT}^..{UP_COMMIT}")
    for f in common:
        a, b = prp.get(f, ""), upp.get(f, "")
        print(f"   {f}: pr={a[:10] or '-'} up={b[:10] or '-'} -> "
              f"{'ИДЕНТИЧНО' if a and a == b else 'разный дифф'}")

    print("\n4) покрытие: сколько +/- строк PR дословно живут в дереве апстрима")
    rc, out = git("diff", "--unified=0", f"{PR_BASE}...{PR_HEAD}")
    added = [ln[1:].strip() for ln in out.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    added = [x for x in added if len(x) > 12]
    rc, out = git("diff", "--unified=0", f"{UP_COMMIT}^..{UP_COMMIT}")
    up_added = [ln[1:].strip() for ln in out.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    up_added = [x for x in up_added if len(x) > 12]
    in_up_commit = sum(1 for x in added if x in up_added)
    hit_tree = []
    for x in added:
        needle = x.replace('"', '\\"')[:110]
        rc, out = git("grep", "-c", "-F", x[:110], UP_MAIN)
        hit_tree.append((rc == 0 and bool(out.strip()), x[:70]))
    n_tree = sum(1 for ok, _ in hit_tree if ok)
    print(f"   строк +/- в PR (длиннее 12 симв.): {len(added)}")
    print(f"   дословно есть в их коммите {UP_COMMIT}: {in_up_commit}")
    print(f"   дословно есть в дереве {UP_MAIN}: {n_tree}")
    for ok, s in hit_tree:
        print(f"     {'Есть' if ok else 'нет'}: {s}")
    print("\n5) тело их коммита (упоминание номера):")
    rc, out = git("log", "-1", "--format=%B", UP_COMMIT)
    print("   " + out.strip().replace("\n", "\n   ")[:900])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
